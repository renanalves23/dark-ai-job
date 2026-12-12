from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import html
import json
from pathlib import Path
import secrets
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from src.jobs import JobStore
from src.publishing.models import ChannelDefaults, PrivacyStatus
from src.publishing.provider import ProviderError
from src.publishing.service import PublishingService

UPLOAD_CHUNK_BYTES = 1024 * 1024  # 1 MiB

GOOGLE_SETUP_LINKS = {
    "console_home": "https://console.cloud.google.com/projectcreate",
    "youtube_api": "https://console.cloud.google.com/apis/library/youtube.googleapis.com",
    "oauth_consent": "https://console.cloud.google.com/apis/credentials/consent",
    "credentials": "https://console.cloud.google.com/apis/credentials",
}


class SaveYouTubeConfigRequest(BaseModel):
    client_id: str
    client_secret: str | None = None
    redirect_uri: str | None = None


class UpdateAccountRequest(BaseModel):
    is_default: bool | None = None
    defaults: ChannelDefaults | None = None


class UploadFromClipRequest(BaseModel):
    job_id: str
    clip_name: str
    account_id: str | None = None
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    category_id: str | None = None
    privacy_status: PrivacyStatus | None = None
    publish_at: str | None = None
    made_for_kids: bool | None = None
    default_language: str | None = None
    include_subtitles: bool = False


class LocalUploadMetadata(BaseModel):
    account_id: str | None = None
    title: str | None = None
    description: str | None = None
    tags: list[str] = Field(default_factory=list)
    category_id: str | None = None
    privacy_status: PrivacyStatus | None = None
    publish_at: str | None = None
    made_for_kids: bool | None = None
    default_language: str | None = None
    duration_seconds: float | None = None


def _oauth_popup_html(*, ok: bool, message: str, payload: dict[str, Any]) -> str:
    safe_json = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    safe_title = "YouTube Conectado" if ok else "Falha na Conexão OAuth"
    safe_msg = html.escape(message)
    status_color = "#22c55e" if ok else "#ef4444"
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <title>{safe_title}</title>
  <style>
    body {{
      background: #020617;
      color: #f8fafc;
      font-family: ui-sans-serif, system-ui, sans-serif;
      display: flex;
      align-items: center;
      justify-content: center;
      min-height: 100vh;
      margin: 0;
    }}
    .card {{
      max-width: 440px;
      background: #0f172a;
      border: 1px solid #334155;
      border-radius: 16px;
      padding: 28px;
      text-align: center;
    }}
    .badge {{
      display: inline-block;
      padding: 4px 12px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      border: 1px solid {status_color};
      color: {status_color};
      margin-bottom: 12px;
    }}
    a.btn {{
      display: inline-block;
      margin-top: 16px;
      padding: 10px 18px;
      border-radius: 10px;
      background: rgba(34, 197, 94, 0.2);
      border: 1px solid rgba(34, 197, 94, 0.4);
      color: #4ade80;
      text-decoration: none;
      font-weight: 600;
      font-size: 14px;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="badge">{safe_title}</div>
    <p>{safe_msg}</p>
    <a class="btn" href="/publishing?tab=accounts&connected={'1' if ok else '0'}">Voltar para Publicação</a>
  </div>
  <script>
    (function () {{
      var data = {safe_json};
      if (window.opener) {{
        var targets = [
          window.location.origin,
          "http://localhost:3000",
          "http://127.0.0.1:3000",
          "http://localhost:8000",
          "http://127.0.0.1:8000"
        ];
        targets.forEach(function (origin) {{
          try {{ window.opener.postMessage(data, origin); }} catch (e) {{}}
        }});
        if (data.ok) {{
          setTimeout(function () {{ window.close(); }}, 700);
        }}
      }}
    }})();
  </script>
</body>
</html>"""


def _load_clip_metadata(
    job_store: JobStore, job_id: str, clip_name: str, clip_path: Path
) -> dict[str, Any]:
    meta_file = clip_path.with_suffix(".json")
    if meta_file.is_file():
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

    job = job_store.get_job(job_id)
    if job:
        for clip in job.get("rendered_clips", []):
            if isinstance(clip, dict) and clip.get("name") == clip_name:
                return clip
    return {}


async def _stream_upload_to_staging(upload: UploadFile, dest_path: Path) -> None:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with dest_path.open("wb") as out_fh:
        while True:
            chunk = await upload.read(UPLOAD_CHUNK_BYTES)
            if not chunk:
                break
            out_fh.write(chunk)


def create_publishing_router(service: PublishingService, job_store: JobStore) -> APIRouter:
    router = APIRouter(prefix="/api/publishing", tags=["publishing"])

    @router.get("/status")
    async def get_publishing_status() -> dict[str, Any]:
        return service.get_status()

    @router.get("/config/youtube")
    async def get_youtube_config() -> dict[str, Any]:
        cfg = service.get_youtube_config().model_dump()
        cfg["setup_links"] = GOOGLE_SETUP_LINKS
        return cfg

    @router.put("/config/youtube")
    async def save_youtube_config(req: SaveYouTubeConfigRequest) -> dict[str, Any]:
        try:
            cfg = service.save_youtube_config(
                client_id=req.client_id,
                client_secret=req.client_secret,
                redirect_uri=req.redirect_uri,
            )
            res = cfg.model_dump()
            res["setup_links"] = GOOGLE_SETUP_LINKS
            return res
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/config/youtube/import-json")
    async def import_youtube_json(request: Request) -> dict[str, Any]:
        content_type = request.headers.get("content-type", "").lower()
        raw_payload: str | dict[str, Any]

        if "multipart/form-data" in content_type:
            form = await request.form()
            uploaded = form.get("file")
            if uploaded is None or not hasattr(uploaded, "read"):
                raise HTTPException(status_code=400, detail="Missing client_secret JSON file")
            raw_bytes = await uploaded.read()
            raw_payload = raw_bytes.decode("utf-8", errors="replace")
        else:
            try:
                body = await request.json()
            except Exception as exc:
                raise HTTPException(status_code=400, detail="Invalid JSON request body") from exc
            if isinstance(body, dict) and isinstance(body.get("raw_json"), str):
                raw_payload = body["raw_json"]
            elif isinstance(body, dict):
                raw_payload = body
            else:
                raise HTTPException(status_code=400, detail="Expected JSON object or raw_json string")

        try:
            cfg = service.import_youtube_client_secret_json(raw_payload)
            res = cfg.model_dump()
            res["setup_links"] = GOOGLE_SETUP_LINKS
            return res
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/youtube/oauth/start")
    async def start_youtube_oauth() -> dict[str, str]:
        try:
            return service.start_youtube_oauth()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/youtube/oauth/callback", response_class=HTMLResponse)
    async def youtube_oauth_callback(
        code: str | None = None,
        state: str | None = None,
        error: str | None = None,
    ) -> HTMLResponse:
        if error:
            html_body = _oauth_popup_html(
                ok=False,
                message=f"Autorização negada pelo Google: {error}",
                payload={"type": "youtube_oauth_complete", "ok": False, "error": error},
            )
            return HTMLResponse(content=html_body, status_code=400)

        if not code or not state:
            msg = "Parâmetros 'code' e 'state' são obrigatórios no callback OAuth."
            html_body = _oauth_popup_html(
                ok=False,
                message=msg,
                payload={"type": "youtube_oauth_complete", "ok": False, "error": msg},
            )
            return HTMLResponse(content=html_body, status_code=400)

        try:
            account = await asyncio.to_thread(
                service.complete_youtube_oauth, code=code, state=state
            )
            html_body = _oauth_popup_html(
                ok=True,
                message=f"Canal '{account.channel_title}' conectado com sucesso! Você pode fechar esta janela.",
                payload={
                    "type": "youtube_oauth_complete",
                    "ok": True,
                    "account": account.model_dump(),
                },
            )
            return HTMLResponse(content=html_body, status_code=200)
        except (ValueError, ProviderError) as exc:
            msg = str(exc)
            html_body = _oauth_popup_html(
                ok=False,
                message=msg,
                payload={"type": "youtube_oauth_complete", "ok": False, "error": msg},
            )
            return HTMLResponse(content=html_body, status_code=400)

    @router.get("/accounts")
    async def list_accounts() -> dict[str, Any]:
        return {"accounts": [a.model_dump() for a in service.list_accounts()]}

    @router.patch("/accounts/{account_id}")
    async def update_account(account_id: str, req: UpdateAccountRequest) -> dict[str, Any]:
        try:
            updated = service.update_account(
                account_id,
                is_default=req.is_default,
                defaults=req.defaults,
            )
            return updated.model_dump()
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.delete("/accounts/{account_id}")
    async def delete_account(account_id: str) -> dict[str, Any]:
        deleted = service.delete_account(account_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Account '{account_id}' not found")
        return {"deleted": True, "account_id": account_id}

    @router.get("/uploads")
    async def list_uploads() -> dict[str, Any]:
        return {
            "uploads": [u.model_dump() for u in service.list_uploads()],
            "quota": service.get_quota_summary().model_dump(),
        }

    @router.get("/uploads/{publish_id}")
    async def get_upload(publish_id: str) -> dict[str, Any]:
        job = service.get_upload(publish_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Upload '{publish_id}' not found")
        return job.model_dump()

    @router.post("/uploads/from-clip", status_code=201)
    async def upload_from_clip(req: UploadFromClipRequest) -> dict[str, Any]:
        clip_path = job_store.resolve_clip_path(req.job_id, req.clip_name)
        if clip_path is None:
            raise HTTPException(status_code=404, detail="Rendered clip not found")

        meta = _load_clip_metadata(job_store, req.job_id, req.clip_name, clip_path)
        title = (
            req.title
            if req.title is not None
            else str(meta.get("youtube_title") or meta.get("title") or clip_path.stem)
        )
        description = (
            req.description
            if req.description is not None
            else str(meta.get("description") or meta.get("reason") or "")
        )
        duration_val = meta.get("duration")
        duration_seconds = float(duration_val) if isinstance(duration_val, (int, float)) else None
        cut_format = str(meta["cut_format"]) if meta.get("cut_format") else None

        srt_candidate = clip_path.with_suffix(".srt")
        captions_path = srt_candidate if (req.include_subtitles and srt_candidate.is_file()) else None

        try:
            job = service.enqueue_clip_upload(
                source_job_id=req.job_id,
                clip_name=req.clip_name,
                video_path=clip_path,
                account_id=req.account_id,
                title=title,
                description=description,
                tags=req.tags,
                category_id=req.category_id,
                privacy_status=req.privacy_status,
                publish_at=req.publish_at,
                made_for_kids=req.made_for_kids,
                default_language=req.default_language,
                include_subtitles=req.include_subtitles,
                captions_path=captions_path,
                duration_seconds=duration_seconds,
                cut_format=cut_format,
            )
            return job.model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/uploads/file", status_code=201)
    async def upload_local_file(
        file: UploadFile = File(...),
        thumbnail: UploadFile | None = File(default=None),
        metadata: str | None = Form(default=None),
        account_id: str | None = Form(default=None),
        title: str | None = Form(default=None),
        description: str | None = Form(default=None),
        tags: str | None = Form(default=None),
        category_id: str | None = Form(default=None),
        privacy_status: PrivacyStatus | None = Form(default=None),
        publish_at: str | None = Form(default=None),
        made_for_kids: bool | None = Form(default=None),
        default_language: str | None = Form(default=None),
    ) -> dict[str, Any]:
        raw_name = Path(file.filename or "").name
        if not raw_name:
            raise HTTPException(status_code=400, detail="Missing video filename")

        meta_obj = LocalUploadMetadata()
        if metadata:
            try:
                meta_obj = LocalUploadMetadata.model_validate_json(metadata)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Invalid metadata JSON: {exc}") from exc

        parsed_tags: list[str] = list(meta_obj.tags)
        if tags and not parsed_tags:
            parsed_tags = [t.strip() for t in tags.split(",") if t.strip()]

        target_account_id = meta_obj.account_id or account_id
        account_exists = (
            service.store.get_account_with_tokens(target_account_id)
            if target_account_id
            else service.store.get_default_account("youtube")
        )
        if account_exists is None:
            raise HTTPException(
                status_code=400,
                detail="No connected YouTube account available for publishing",
            )

        staging_dir = service.store.staging_dir
        token = secrets.token_hex(6)
        staged_video = (staging_dir / f"{token}_{raw_name}").resolve()
        if not staged_video.is_relative_to(staging_dir.resolve()):
            raise HTTPException(status_code=400, detail="Invalid filename")

        staged_thumb: Path | None = None
        thumb_name: str | None = None
        if thumbnail is not None and thumbnail.filename:
            thumb_name = Path(thumbnail.filename).name
            staged_thumb = (staging_dir / f"{token}_thumb_{thumb_name}").resolve()
            if not staged_thumb.is_relative_to(staging_dir.resolve()):
                raise HTTPException(status_code=400, detail="Invalid thumbnail filename")

        try:
            await _stream_upload_to_staging(file, staged_video)
            if staged_thumb is not None and thumbnail is not None:
                await _stream_upload_to_staging(thumbnail, staged_thumb)

            job = service.enqueue_local_upload(
                video_path=staged_video,
                original_filename=raw_name,
                account_id=meta_obj.account_id or account_id,
                title=meta_obj.title or title,
                description=meta_obj.description if meta_obj.description is not None else description,
                tags=parsed_tags or None,
                category_id=meta_obj.category_id or category_id,
                privacy_status=meta_obj.privacy_status or privacy_status,
                publish_at=meta_obj.publish_at or publish_at,
                made_for_kids=(
                    meta_obj.made_for_kids
                    if meta_obj.made_for_kids is not None
                    else made_for_kids
                ),
                default_language=meta_obj.default_language or default_language,
                thumbnail_path=staged_thumb,
                thumbnail_filename=thumb_name,
                duration_seconds=meta_obj.duration_seconds,
            )
            return job.model_dump()
        except Exception as exc:
            staged_video.unlink(missing_ok=True)
            if staged_thumb is not None:
                staged_thumb.unlink(missing_ok=True)
            if isinstance(exc, ValueError):
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            raise

    @router.post("/uploads/{publish_id}/cancel")
    async def cancel_upload(publish_id: str) -> dict[str, Any]:
        try:
            return service.cancel_upload(publish_id).model_dump()
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/events")
    async def stream_publishing_events() -> StreamingResponse:
        loop = asyncio.get_running_loop()
        queue = service.subscribe(loop)

        async def event_generator() -> AsyncIterator[str]:
            try:
                snapshot = {
                    "uploads": [u.model_dump() for u in service.list_uploads()],
                    "quota": service.get_quota_summary().model_dump(),
                }
                yield f"event: snapshot\ndata: {json.dumps(snapshot)}\n\n"

                while True:
                    try:
                        msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    except TimeoutError:
                        yield ": heartbeat\n\n"
                        continue
                    event_name = str(msg.get("type") or "upload_update")
                    yield f"event: {event_name}\ndata: {json.dumps(msg)}\n\n"
            finally:
                service.unsubscribe(queue)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return router
