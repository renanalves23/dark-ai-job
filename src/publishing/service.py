from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import secrets
import threading
import time
from typing import Any, Literal
import uuid

from src.publishing.models import (
    ChannelDefaults,
    ConnectedAccountPublic,
    OAuthAppConfigPublic,
    PrivacyStatus,
    PublishJobPublic,
    QuotaSummary,
)
from src.publishing.provider import (
    ProviderUploadRequest,
    PublishProvider,
    UploadCancelledError,
    YouTubeProvider,
)
from src.publishing.store import PublishingStore

OAUTH_STATE_TTL_SECONDS = 600.0
TOKEN_REFRESH_BUFFER_SECONDS = 120.0


def _merge_tags(
    explicit_tags: list[str] | None,
    default_tags: list[str],
    *,
    auto_shorts_tag: bool,
    duration_seconds: float | None,
    cut_format: str | None = None,
) -> list[str]:
    merged: list[str] = []
    seen_lower: set[str] = set()

    for raw in [*(explicit_tags or []), *default_tags]:
        cleaned = raw.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen_lower:
            seen_lower.add(key)
            merged.append(cleaned)

    is_short = (
        cut_format == "short"
        or (cut_format is None and duration_seconds is not None and duration_seconds <= 179.0)
    )
    if auto_shorts_tag and is_short:
        if "#shorts" not in seen_lower and "shorts" not in seen_lower:
            merged.append("#shorts")

    return merged


def _apply_description_footer(description: str, footer: str) -> str:
    base = description.strip()
    clean_footer = footer.strip()
    if not clean_footer:
        return base
    if not base:
        return clean_footer
    if clean_footer in base:
        return base
    return f"{base}\n\n{clean_footer}"


class PublishingService:
    """Orchestrates multi-account OAuth, metadata defaults, upload queue, and SSE updates."""

    def __init__(
        self,
        store: PublishingStore,
        youtube_provider: PublishProvider | None = None,
    ) -> None:
        self.store = store
        self.youtube_provider: PublishProvider = youtube_provider or YouTubeProvider()
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="publish-upload")
        self._oauth_states: dict[str, float] = {}
        self._cancel_events: dict[str, threading.Event] = {}
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = []

    def shutdown(self) -> None:
        with self._lock:
            for ev in self._cancel_events.values():
                ev.set()
        self._executor.shutdown(wait=False, cancel_futures=True)

    # ---- Status & Config ----

    def get_status(self) -> dict[str, Any]:
        uploads = self.store.list_uploads()
        active_uploads = sum(1 for u in uploads if u.status in ("uploading", "processing"))
        queued_uploads = sum(1 for u in uploads if u.status == "queued")
        return {
            "accounts_count": len(self.store.list_accounts()),
            "active_uploads": active_uploads,
            "queued_uploads": queued_uploads,
            "quota": self.store.get_quota_summary().model_dump(),
            "youtube_config": self.store.get_youtube_config_public().model_dump(),
        }

    def get_youtube_config(self) -> OAuthAppConfigPublic:
        return self.store.get_youtube_config_public()

    def save_youtube_config(
        self,
        *,
        client_id: str,
        client_secret: str | None = None,
        redirect_uri: str | None = None,
    ) -> OAuthAppConfigPublic:
        return self.store.save_youtube_config(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
        )

    def import_youtube_client_secret_json(
        self, raw_json: str | dict[str, Any]
    ) -> OAuthAppConfigPublic:
        return self.store.import_youtube_client_secret_json(raw_json)

    # ---- OAuth ----

    def _prune_expired_states(self, now: float) -> None:
        expired = [state for state, exp in self._oauth_states.items() if exp <= now]
        for state in expired:
            self._oauth_states.pop(state, None)

    def start_youtube_oauth(self) -> dict[str, str]:
        client_id, client_secret, redirect_uri, _source = self.store.get_youtube_oauth_secrets()
        if not client_id or not client_secret:
            raise ValueError(
                "YouTube OAuth Client ID and Client Secret must be configured first."
            )
        state = secrets.token_urlsafe(24)
        now = time.time()
        with self._lock:
            self._prune_expired_states(now)
            self._oauth_states[state] = now + OAUTH_STATE_TTL_SECONDS

        auth_url = self.youtube_provider.build_auth_url(client_id, redirect_uri, state)
        return {"auth_url": auth_url, "state": state}

    def complete_youtube_oauth(self, code: str, state: str) -> ConnectedAccountPublic:
        now = time.time()
        with self._lock:
            self._prune_expired_states(now)
            expires_at = self._oauth_states.pop(state, None)

        if expires_at is None or expires_at < now:
            raise ValueError("Invalid, expired, or already used OAuth state token")

        client_id, client_secret, redirect_uri, _source = self.store.get_youtube_oauth_secrets()
        if not client_id or not client_secret:
            raise ValueError("YouTube OAuth credentials are not configured")

        exchanged = self.youtube_provider.exchange_code(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
            code=code,
        )
        return self.store.upsert_account(
            platform="youtube",
            channel_id=exchanged.channel_id,
            channel_title=exchanged.channel_title,
            channel_handle=exchanged.channel_handle,
            thumbnail_url=exchanged.thumbnail_url,
            access_token=exchanged.access_token,
            refresh_token=exchanged.refresh_token,
            token_expires_at=time.time() + max(0, exchanged.expires_in),
        )

    # ---- Accounts ----

    def list_accounts(self) -> list[ConnectedAccountPublic]:
        return self.store.list_accounts()

    def update_account(
        self,
        account_id: str,
        *,
        is_default: bool | None = None,
        defaults: ChannelDefaults | None = None,
    ) -> ConnectedAccountPublic:
        return self.store.update_account(
            account_id,
            is_default=is_default,
            defaults=defaults,
        )

    def delete_account(self, account_id: str) -> bool:
        return self.store.delete_account(account_id)

    # ---- Uploads ----

    def list_uploads(self) -> list[PublishJobPublic]:
        return self.store.list_uploads()

    def get_upload(self, publish_id: str) -> PublishJobPublic | None:
        return self.store.get_upload(publish_id)

    def get_quota_summary(self) -> QuotaSummary:
        return self.store.get_quota_summary()

    def enqueue_clip_upload(
        self,
        *,
        source_job_id: str,
        clip_name: str,
        video_path: Path,
        account_id: str | None = None,
        title: str | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
        category_id: str | None = None,
        privacy_status: PrivacyStatus | None = None,
        publish_at: str | None = None,
        made_for_kids: bool | None = None,
        default_language: str | None = None,
        include_subtitles: bool = False,
        captions_path: Path | None = None,
        duration_seconds: float | None = None,
        cut_format: str | None = None,
    ) -> PublishJobPublic:
        return self._enqueue_upload(
            source_type="clip",
            source_job_id=source_job_id,
            clip_name=clip_name,
            video_path=video_path,
            account_id=account_id,
            title=title or video_path.stem,
            description=description or "",
            tags=tags,
            category_id=category_id,
            privacy_status=privacy_status,
            publish_at=publish_at,
            made_for_kids=made_for_kids,
            default_language=default_language,
            include_subtitles=include_subtitles,
            captions_path=captions_path,
            thumbnail_path=None,
            duration_seconds=duration_seconds,
            cut_format=cut_format,
        )

    def enqueue_local_upload(
        self,
        *,
        video_path: Path,
        original_filename: str,
        account_id: str | None = None,
        title: str | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
        category_id: str | None = None,
        privacy_status: PrivacyStatus | None = None,
        publish_at: str | None = None,
        made_for_kids: bool | None = None,
        default_language: str | None = None,
        thumbnail_path: Path | None = None,
        thumbnail_filename: str | None = None,
        duration_seconds: float | None = None,
    ) -> PublishJobPublic:
        return self._enqueue_upload(
            source_type="local_file",
            source_job_id=None,
            clip_name=None,
            video_path=video_path,
            display_filename=original_filename,
            account_id=account_id,
            title=title or Path(original_filename).stem,
            description=description or "",
            tags=tags,
            category_id=category_id,
            privacy_status=privacy_status,
            publish_at=publish_at,
            made_for_kids=made_for_kids,
            default_language=default_language,
            include_subtitles=False,
            captions_path=None,
            thumbnail_path=thumbnail_path,
            thumbnail_filename=thumbnail_filename,
            duration_seconds=duration_seconds,
        )

    def _enqueue_upload(
        self,
        *,
        source_type: Literal["clip", "local_file"],
        source_job_id: str | None,
        clip_name: str | None,
        video_path: Path,
        display_filename: str | None = None,
        account_id: str | None,
        title: str,
        description: str,
        tags: list[str] | None,
        category_id: str | None,
        privacy_status: PrivacyStatus | None,
        publish_at: str | None,
        made_for_kids: bool | None,
        default_language: str | None,
        include_subtitles: bool,
        captions_path: Path | None,
        thumbnail_path: Path | None,
        thumbnail_filename: str | None = None,
        duration_seconds: float | None,
        cut_format: str | None = None,
    ) -> PublishJobPublic:
        if not video_path.is_file():
            raise FileNotFoundError(f"Video file not found: {video_path}")

        account = (
            self.store.get_account_with_tokens(account_id)
            if account_id
            else self.store.get_default_account("youtube")
        )
        if account is None:
            raise ValueError("No connected YouTube account available for publishing")

        defaults = account.defaults
        clean_publish_at = publish_at.strip() if publish_at and publish_at.strip() else None
        effective_privacy: PrivacyStatus = (
            "private"
            if clean_publish_at
            else (privacy_status or defaults.privacy_status)
        )
        effective_tags = _merge_tags(
            tags,
            defaults.default_tags,
            auto_shorts_tag=defaults.auto_shorts_tag,
            duration_seconds=duration_seconds,
            cut_format=cut_format,
        )
        effective_description = _apply_description_footer(
            description, defaults.description_footer
        )

        now = time.time()
        publish_id = uuid.uuid4().hex[:12]
        file_size = video_path.stat().st_size
        job = PublishJobPublic(
            publish_id=publish_id,
            platform=account.platform,
            account_id=account.account_id,
            channel_title=account.channel_title,
            source_type=source_type,
            source_job_id=source_job_id,
            clip_name=clip_name,
            filename=display_filename or video_path.name,
            file_size_bytes=file_size,
            title=title.strip() or video_path.stem,
            description=effective_description,
            tags=effective_tags,
            category_id=category_id or defaults.category_id,
            privacy_status=effective_privacy,
            publish_at=clean_publish_at,
            made_for_kids=(
                defaults.made_for_kids if made_for_kids is None else made_for_kids
            ),
            default_language=default_language or defaults.default_language,
            include_subtitles=bool(include_subtitles and captions_path and captions_path.is_file()),
            thumbnail_filename=thumbnail_filename or (thumbnail_path.name if thumbnail_path else None),
            status="queued",
            bytes_uploaded=0,
            progress_percent=0.0,
            created_at=now,
            updated_at=now,
        )
        cancel_event = threading.Event()
        with self._lock:
            self._cancel_events[publish_id] = cancel_event
            self.store.upsert_upload(job)

        self._broadcast_upload(job)
        self._executor.submit(
            self._run_upload_worker,
            publish_id,
            video_path,
            thumbnail_path,
            captions_path if job.include_subtitles else None,
            cancel_event,
        )
        return job

    def cancel_upload(self, publish_id: str) -> PublishJobPublic:
        with self._lock:
            job = self.store.get_upload(publish_id)
            if job is None:
                raise KeyError(f"Upload job '{publish_id}' not found")
            ev = self._cancel_events.get(publish_id)
            if ev is not None:
                ev.set()
            if job.status == "queued":
                job = job.model_copy(
                    update={
                        "status": "cancelled",
                        "error": "Cancelled by user",
                        "updated_at": time.time(),
                    }
                )
                self.store.upsert_upload(job)
                self._broadcast_upload(job)
            return job

    def _run_upload_worker(
        self,
        publish_id: str,
        video_path: Path,
        thumbnail_path: Path | None,
        captions_path: Path | None,
        cancel_event: threading.Event,
    ) -> None:
        try:
            with self._lock:
                job = self.store.get_upload(publish_id)
                if job is None or job.status == "cancelled":
                    return
                if cancel_event.is_set():
                    self._mark_cancelled(publish_id)
                    return

                job = job.model_copy(update={"status": "uploading", "updated_at": time.time()})
                self.store.upsert_upload(job)
                self._broadcast_upload(job)

            account = self.store.get_account_with_tokens(job.account_id)
            if account is None:
                raise ValueError(f"Account '{job.account_id}' no longer exists")

            access_token = account.access_token
            if account.token_expires_at <= time.time() + TOKEN_REFRESH_BUFFER_SECONDS:
                if not account.refresh_token:
                    raise ValueError(
                        "YouTube access token expired and no refresh token is available. Reconnect the account."
                    )
                client_id, client_secret, _redirect_uri, _src = (
                    self.store.get_youtube_oauth_secrets()
                )
                if not client_id or not client_secret:
                    raise ValueError("YouTube OAuth credentials missing for token refresh")

                refreshed = self.youtube_provider.refresh_access_token(
                    client_id=client_id,
                    client_secret=client_secret,
                    refresh_token=account.refresh_token,
                )
                access_token = refreshed.access_token
                self.store.update_account(
                    account.account_id,
                    access_token=refreshed.access_token,
                    refresh_token=refreshed.refresh_token,
                    token_expires_at=time.time() + max(0, refreshed.expires_in),
                )

            def on_progress(bytes_uploaded: int, total_bytes: int) -> None:
                pct = (
                    round(min(100.0, (bytes_uploaded / total_bytes) * 100.0), 1)
                    if total_bytes > 0
                    else 0.0
                )
                current = self.store.get_upload(publish_id)
                if current is None or current.status == "cancelled":
                    return
                updated = current.model_copy(
                    update={
                        "bytes_uploaded": bytes_uploaded,
                        "progress_percent": pct,
                        "updated_at": time.time(),
                    }
                )
                self.store.upsert_upload(updated)
                self._broadcast_upload(updated)

            req = ProviderUploadRequest(
                video_path=video_path,
                title=job.title,
                description=job.description,
                tags=job.tags,
                category_id=job.category_id,
                privacy_status=job.privacy_status,
                publish_at=job.publish_at,
                made_for_kids=job.made_for_kids,
                default_language=job.default_language,
                thumbnail_path=thumbnail_path,
                captions_path=captions_path,
            )
            result = self.youtube_provider.upload_video(
                access_token=access_token,
                req=req,
                on_progress=on_progress,
                cancel_event=cancel_event,
            )

            self.store.record_quota(result.quota_cost)
            current = self.store.get_upload(publish_id) or job
            done_job = current.model_copy(
                update={
                    "status": "completed",
                    "bytes_uploaded": current.file_size_bytes,
                    "progress_percent": 100.0,
                    "video_id": result.video_id,
                    "video_url": result.video_url,
                    "studio_url": result.studio_url,
                    "quota_cost": result.quota_cost,
                    "error": result.warning,
                    "updated_at": time.time(),
                }
            )
            self.store.upsert_upload(done_job)
            self._broadcast_upload(done_job)
        except UploadCancelledError:
            self._mark_cancelled(publish_id)
        except Exception as exc:
            current = self.store.get_upload(publish_id)
            if current is not None:
                err_job = current.model_copy(
                    update={
                        "status": "error",
                        "error": str(exc),
                        "updated_at": time.time(),
                    }
                )
                self.store.upsert_upload(err_job)
                self._broadcast_upload(err_job)
        finally:
            self._cleanup_staged_file(video_path)
            if thumbnail_path is not None:
                self._cleanup_staged_file(thumbnail_path)
            with self._lock:
                self._cancel_events.pop(publish_id, None)

    def _mark_cancelled(self, publish_id: str) -> None:
        current = self.store.get_upload(publish_id)
        if current is not None:
            cancelled = current.model_copy(
                update={
                    "status": "cancelled",
                    "error": "Cancelled by user",
                    "updated_at": time.time(),
                }
            )
            self.store.upsert_upload(cancelled)
            self._broadcast_upload(cancelled)

    def _cleanup_staged_file(self, path: Path) -> None:
        try:
            resolved = path.resolve()
            staging_root = self.store.staging_dir.resolve()
            if resolved.is_relative_to(staging_root) and resolved.is_file():
                resolved.unlink(missing_ok=True)
        except OSError:
            pass

    # ---- SSE Pub/Sub ----

    def subscribe(self, loop: asyncio.AbstractEventLoop) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        with self._lock:
            self._subscribers.append((loop, queue))
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers = [
                (lp, q) for (lp, q) in self._subscribers if q is not queue
            ]

    def _broadcast_upload(self, job: PublishJobPublic) -> None:
        event = {
            "type": "upload_update",
            "upload": job.model_dump(),
            "quota": self.store.get_quota_summary().model_dump(),
        }
        with self._lock:
            subs = list(self._subscribers)
        for loop, queue in subs:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, event)
            except RuntimeError:
                pass
