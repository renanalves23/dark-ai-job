from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import json
import mimetypes
from pathlib import Path
import secrets
import threading
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx

from src.publishing.models import PrivacyStatus
from src.publishing.store import (
    QUOTA_CAPTION_INSERT,
    QUOTA_THUMBNAIL_SET,
    QUOTA_VIDEO_UPLOAD,
)

YOUTUBE_OAUTH_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
YOUTUBE_OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
YOUTUBE_CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"
YOUTUBE_VIDEOS_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
YOUTUBE_THUMBNAILS_SET_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
YOUTUBE_CAPTIONS_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/captions"

YOUTUBE_SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
)

UPLOAD_CHUNK_SIZE = 4 * 1024 * 1024  # 4 MiB


class UploadCancelledError(Exception):
    """Raised when an upload is cooperatively cancelled."""


class ProviderError(Exception):
    """Structured error raised by a publishing provider."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        reason: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.reason = reason


@dataclass
class OAuthExchangeResult:
    channel_id: str
    channel_title: str
    channel_handle: str | None
    thumbnail_url: str | None
    access_token: str
    refresh_token: str
    expires_in: int


@dataclass
class TokenRefreshResult:
    access_token: str
    expires_in: int
    refresh_token: str | None = None


@dataclass
class ProviderUploadRequest:
    video_path: Path
    title: str
    description: str
    tags: list[str] = field(default_factory=list)
    category_id: str = "22"
    privacy_status: PrivacyStatus = "private"
    publish_at: str | None = None
    made_for_kids: bool = False
    default_language: str = "pt-BR"
    thumbnail_path: Path | None = None
    captions_path: Path | None = None


@dataclass
class ProviderUploadResult:
    video_id: str
    video_url: str
    studio_url: str
    quota_cost: int
    warning: str | None = None


class PublishProvider(Protocol):
    def build_auth_url(self, client_id: str, redirect_uri: str, state: str) -> str:
        ...

    def exchange_code(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        code: str,
    ) -> OAuthExchangeResult:
        ...

    def refresh_access_token(
        self,
        client_id: str,
        client_secret: str,
        refresh_token: str,
    ) -> TokenRefreshResult:
        ...

    def upload_video(
        self,
        access_token: str,
        req: ProviderUploadRequest,
        on_progress: Callable[[int, int], None],
        cancel_event: threading.Event,
    ) -> ProviderUploadResult:
        ...


def parse_google_error(resp: httpx.Response) -> ProviderError:
    status = resp.status_code
    reason: str | None = None
    message = f"Google API returned HTTP {status}"

    try:
        data = resp.json()
    except Exception:
        text = resp.text.strip()
        if text:
            message = f"{message}: {text[:240]}"
        return ProviderError(message, status_code=status)

    if isinstance(data, dict):
        # OAuth token errors: {"error": "invalid_grant", "error_description": "..."}
        if isinstance(data.get("error"), str):
            reason = data["error"]
            desc = str(data.get("error_description") or "").strip()
            if reason == "invalid_grant":
                message = "OAuth token expired or revoked (invalid_grant). Please reconnect your YouTube account."
            else:
                message = f"Google OAuth error ({reason}): {desc}" if desc else f"Google OAuth error ({reason})"
            return ProviderError(message, status_code=status, reason=reason)

        # Data API errors: {"error": {"code": 403, "message": "...", "errors": [{"reason": "..."}]}}
        err_obj = data.get("error")
        if isinstance(err_obj, dict):
            raw_msg = str(err_obj.get("message") or "").strip()
            errors_list = err_obj.get("errors")
            if isinstance(errors_list, list) and errors_list:
                first = errors_list[0]
                if isinstance(first, dict) and first.get("reason"):
                    reason = str(first["reason"])

            if reason == "quotaExceeded":
                message = "YouTube API daily quota exceeded (quotaExceeded). Wait for daily UTC reset."
            elif reason == "uploadLimitExceeded":
                message = "YouTube channel upload limit exceeded (uploadLimitExceeded)."
            elif reason == "unauthorized":
                message = "YouTube authorization failed (unauthorized). Reconnect the channel."
            elif raw_msg and reason:
                message = f"YouTube API error ({reason}): {raw_msg}"
            elif raw_msg:
                message = f"YouTube API error: {raw_msg}"

    return ProviderError(message, status_code=status, reason=reason)


class YouTubeProvider:
    """YouTube Data API v3 OAuth & Resumable Upload provider via httpx."""

    def __init__(
        self,
        chunk_size: int = UPLOAD_CHUNK_SIZE,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.chunk_size = chunk_size
        self.timeout = timeout
        self.transport = transport

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=self.timeout, transport=self.transport)

    def build_auth_url(self, client_id: str, redirect_uri: str, state: str) -> str:
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(YOUTUBE_SCOPES),
            "access_type": "offline",
            "prompt": "consent select_account",
            "include_granted_scopes": "true",
            "state": state,
        }
        return f"{YOUTUBE_OAUTH_AUTH_URL}?{urlencode(params)}"

    def exchange_code(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        code: str,
    ) -> OAuthExchangeResult:
        with self._client() as client:
            try:
                token_resp = client.post(
                    YOUTUBE_OAUTH_TOKEN_URL,
                    data={
                        "code": code,
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "redirect_uri": redirect_uri,
                        "grant_type": "authorization_code",
                    },
                )
            except httpx.HTTPError as exc:
                raise ProviderError(f"OAuth token exchange failed: {exc}") from exc
            if token_resp.status_code >= 400:
                raise parse_google_error(token_resp)
            token_data = token_resp.json()
            access_token = str(token_data.get("access_token", ""))
            refresh_token = str(token_data.get("refresh_token", ""))
            expires_in = int(token_data.get("expires_in", 3600))
            if not access_token:
                raise ProviderError("Google token endpoint did not return an access_token")

            try:
                chan_resp = client.get(
                    YOUTUBE_CHANNELS_URL,
                    params={"part": "snippet", "mine": "true"},
                    headers={"Authorization": f"Bearer {access_token}"},
                )
            except httpx.HTTPError as exc:
                raise ProviderError(f"YouTube channel lookup failed: {exc}") from exc
            if chan_resp.status_code >= 400:
                raise parse_google_error(chan_resp)
            chan_data = chan_resp.json()
            items = chan_data.get("items") or []
            if not items:
                raise ProviderError(
                    "No YouTube channel found for this Google account. Create a channel before connecting."
                )

            item = items[0]
            channel_id = str(item.get("id", ""))
            snippet: dict[str, Any] = item.get("snippet") or {}
            channel_title = str(snippet.get("title") or "YouTube Channel")
            channel_handle = snippet.get("customUrl")
            thumbs = snippet.get("thumbnails") or {}
            thumbnail_url: str | None = None
            for size_key in ("high", "medium", "default"):
                thumb_entry = thumbs.get(size_key)
                if isinstance(thumb_entry, dict) and thumb_entry.get("url"):
                    thumbnail_url = str(thumb_entry["url"])
                    break

            return OAuthExchangeResult(
                channel_id=channel_id,
                channel_title=channel_title,
                channel_handle=str(channel_handle) if channel_handle else None,
                thumbnail_url=thumbnail_url,
                access_token=access_token,
                refresh_token=refresh_token,
                expires_in=expires_in,
            )

    def refresh_access_token(
        self,
        client_id: str,
        client_secret: str,
        refresh_token: str,
    ) -> TokenRefreshResult:
        with self._client() as client:
            try:
                resp = client.post(
                    YOUTUBE_OAUTH_TOKEN_URL,
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token",
                    },
                )
            except httpx.HTTPError as exc:
                raise ProviderError(f"OAuth token refresh failed: {exc}") from exc
            if resp.status_code >= 400:
                raise parse_google_error(resp)
            data = resp.json()
            access_token = str(data.get("access_token", ""))
            if not access_token:
                raise ProviderError("Google refresh endpoint did not return an access_token")
            new_refresh = data.get("refresh_token")
            return TokenRefreshResult(
                access_token=access_token,
                expires_in=int(data.get("expires_in", 3600)),
                refresh_token=str(new_refresh) if new_refresh else None,
            )

    def upload_video(
        self,
        access_token: str,
        req: ProviderUploadRequest,
        on_progress: Callable[[int, int], None],
        cancel_event: threading.Event,
    ) -> ProviderUploadResult:
        if cancel_event.is_set():
            raise UploadCancelledError("Upload cancelled before start")

        total_bytes = req.video_path.stat().st_size
        if total_bytes <= 0:
            raise ProviderError("Cannot upload an empty video file")

        mime_type, _ = mimetypes.guess_type(req.video_path.name)
        content_type = mime_type or "video/mp4"

        effective_privacy: PrivacyStatus = "private" if req.publish_at else req.privacy_status
        status_payload: dict[str, Any] = {
            "privacyStatus": effective_privacy,
            "selfDeclaredMadeForKids": req.made_for_kids,
        }
        if req.publish_at:
            status_payload["publishAt"] = req.publish_at

        metadata_body = {
            "snippet": {
                "title": req.title[:100],
                "description": req.description[:5000],
                "tags": req.tags,
                "categoryId": req.category_id,
                "defaultLanguage": req.default_language,
            },
            "status": status_payload,
        }

        with self._client() as client:
            init_resp = client.post(
                YOUTUBE_VIDEOS_UPLOAD_URL,
                params={"uploadType": "resumable", "part": "snippet,status"},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json; charset=UTF-8",
                    "X-Upload-Content-Length": str(total_bytes),
                    "X-Upload-Content-Type": content_type,
                },
                json=metadata_body,
            )
            if init_resp.status_code >= 400:
                raise parse_google_error(init_resp)

            upload_url = init_resp.headers.get("Location") or init_resp.headers.get("location")
            if not upload_url:
                raise ProviderError("YouTube resumable upload did not return a Location header")

            video_id = self._stream_resumable_chunks(
                client=client,
                upload_url=upload_url,
                video_path=req.video_path,
                total_bytes=total_bytes,
                on_progress=on_progress,
                cancel_event=cancel_event,
            )

            quota_cost = QUOTA_VIDEO_UPLOAD
            warnings: list[str] = []

            if req.thumbnail_path and req.thumbnail_path.is_file() and not cancel_event.is_set():
                try:
                    self._upload_thumbnail(client, access_token, video_id, req.thumbnail_path)
                    quota_cost += QUOTA_THUMBNAIL_SET
                except (ProviderError, httpx.HTTPError) as exc:
                    warnings.append(f"Thumbnail upload failed: {exc}")

            if req.captions_path and req.captions_path.is_file() and not cancel_event.is_set():
                try:
                    self._upload_captions(
                        client, access_token, video_id, req.captions_path, req.default_language
                    )
                    quota_cost += QUOTA_CAPTION_INSERT
                except (ProviderError, httpx.HTTPError) as exc:
                    warnings.append(f"Captions upload failed: {exc}")

        return ProviderUploadResult(
            video_id=video_id,
            video_url=f"https://www.youtube.com/watch?v={video_id}",
            studio_url=f"https://studio.youtube.com/video/{video_id}/edit",
            quota_cost=quota_cost,
            warning="; ".join(warnings) if warnings else None,
        )

    def _stream_resumable_chunks(
        self,
        *,
        client: httpx.Client,
        upload_url: str,
        video_path: Path,
        total_bytes: int,
        on_progress: Callable[[int, int], None],
        cancel_event: threading.Event,
    ) -> str:
        offset = 0
        video_id: str | None = None
        with video_path.open("rb") as fh:
            while offset < total_bytes:
                if cancel_event.is_set():
                    raise UploadCancelledError("Upload cancelled by user")

                chunk = fh.read(self.chunk_size)
                if not chunk:
                    break
                end_byte = offset + len(chunk) - 1
                resp = client.put(
                    upload_url,
                    headers={
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {offset}-{end_byte}/{total_bytes}",
                        "Content-Type": "application/octet-stream",
                    },
                    content=chunk,
                )
                if resp.status_code in (200, 201):
                    data = resp.json()
                    video_id = str(data.get("id", ""))
                    offset += len(chunk)
                    on_progress(offset, total_bytes)
                    break
                if resp.status_code == 308:
                    offset += len(chunk)
                    on_progress(offset, total_bytes)
                    continue
                raise parse_google_error(resp)

        if not video_id:
            raise ProviderError("YouTube upload finished without returning a video ID")
        return video_id

    def _upload_thumbnail(
        self,
        client: httpx.Client,
        access_token: str,
        video_id: str,
        thumbnail_path: Path,
    ) -> None:
        thumb_mime, _ = mimetypes.guess_type(thumbnail_path.name)
        resp = client.post(
            YOUTUBE_THUMBNAILS_SET_URL,
            params={"videoId": video_id, "uploadType": "media"},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": thumb_mime or "image/jpeg",
            },
            content=thumbnail_path.read_bytes(),
        )
        if resp.status_code >= 400:
            raise parse_google_error(resp)

    def _upload_captions(
        self,
        client: httpx.Client,
        access_token: str,
        video_id: str,
        captions_path: Path,
        language: str,
    ) -> None:
        snippet_meta = json.dumps(
            {
                "snippet": {
                    "videoId": video_id,
                    "language": language,
                    "name": "Subtitles",
                }
            }
        ).encode("utf-8")
        caption_bytes = captions_path.read_bytes()
        boundary = f"cuts_maker_{secrets.token_hex(12)}"
        body = (
            f"--{boundary}\r\n"
            f"Content-Type: application/json; charset=UTF-8\r\n\r\n"
        ).encode("utf-8") + snippet_meta + (
            f"\r\n--{boundary}\r\n"
            f"Content-Type: application/x-subrip\r\n\r\n"
        ).encode("utf-8") + caption_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

        resp = client.post(
            YOUTUBE_CAPTIONS_UPLOAD_URL,
            params={"part": "snippet", "uploadType": "multipart"},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": f"multipart/related; boundary={boundary}",
            },
            content=body,
        )
        if resp.status_code >= 400:
            raise parse_google_error(resp)
