from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import json
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import os

from src.analyze import (
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_HOST,
    DEFAULT_SHORT_MAX_DURATION,
    DEFAULT_SHORT_MIN_DURATION,
    DEFAULT_VIDEO_CUT_MAX_DURATION,
    DEFAULT_VIDEO_CUT_MIN_DURATION,
    FramingMode,
    OutputMode,
)
from src.engine import (
    ExecutionMode,
    JobConfig,
    PipelineEngine,
    StageName,
    WorkspacePaths,
    find_input_audios,
    find_input_videos,
    find_matching_video,
)
from src.ingest import detect_media_type
from src.jobs import TERMINAL_OR_PAUSED_STATUSES, JobStore
from src.llm_provider import (
    LLMProviderName,
    RECOMMENDED_GEMINI_MODELS,
    RECOMMENDED_OLLAMA_MODELS,
    RECOMMENDED_OPENROUTER_MODELS,
    list_ollama_models,
)
from src.profiles import DEFAULT_PROFILE_SLUG, list_editorial_profiles
from src.publishing import PublishingService, PublishingStore
from src.publishing.routes import create_publishing_router

UPLOAD_CHUNK_BYTES = 1024 * 1024  # 1 MiB


class JobConfigPayload(BaseModel):
    whisper_model: str = "./models/medium"
    model: str = DEFAULT_MODEL
    ollama_host: str = DEFAULT_OLLAMA_HOST
    min_duration: float = Field(default=15.0, ge=3.0, le=1800.0)
    max_duration: float = Field(default=90.0, ge=10.0, le=2400.0)
    min_score: int = Field(default=6, ge=1, le=10)
    pad_seconds: float = Field(default=0.5, ge=0.0, le=10.0)
    burn_subtitles: bool = False
    force: bool = False
    from_stage: StageName = "ingest"
    execution_mode: ExecutionMode = "auto_cut"
    output_mode: OutputMode = "short"
    video_cut_min_duration: float = Field(default=DEFAULT_VIDEO_CUT_MIN_DURATION, ge=60.0, le=1800.0)
    video_cut_max_duration: float = Field(default=DEFAULT_VIDEO_CUT_MAX_DURATION, ge=120.0, le=2400.0)
    short_min_duration: float = Field(default=DEFAULT_SHORT_MIN_DURATION, ge=10.0, le=179.0)
    short_max_duration: float = Field(default=DEFAULT_SHORT_MAX_DURATION, ge=15.0, le=179.0)
    framing_mode: FramingMode = "center_crop"
    llm_provider: LLMProviderName = "ollama"
    editorial_profile: str = DEFAULT_PROFILE_SLUG


class DeriveShortsRequest(BaseModel):
    framing_mode: FramingMode = "center_crop"
    short_min_duration: float = Field(default=DEFAULT_SHORT_MIN_DURATION, ge=10.0, le=179.0)
    short_max_duration: float = Field(default=DEFAULT_SHORT_MAX_DURATION, ge=15.0, le=179.0)
    min_score: int | None = Field(default=None, ge=1, le=10)
    execution_mode: ExecutionMode = "review"
    llm_provider: LLMProviderName | None = None
    model: str | None = None
    editorial_profile: str | None = None
    burn_subtitles: bool | None = None


class CreateJobRequest(BaseModel):
    source_name: str
    source_category: Literal["audio", "video"]
    config: JobConfigPayload = Field(default_factory=JobConfigPayload)


class CuratedCutPayload(BaseModel):
    id: int | None = None
    start: float
    end: float
    adjusted_start: float | None = None
    adjusted_end: float | None = None
    duration: float | None = None
    label: str = "highlight"
    score: int = Field(default=7, ge=1, le=10)
    title: str = "Untitled clip"
    youtube_title: str | None = None
    hook: str | None = None
    description: str | None = None
    reason: str = ""
    cut_format: Literal["video_cut", "short"] = "short"
    framing_mode: FramingMode | None = None
    approved: bool = True
    notes: str = ""


class SubmitReviewRequest(BaseModel):
    curated_cuts: list[CuratedCutPayload]
    burn_subtitles: bool | None = None
    pad_seconds: float | None = Field(default=None, ge=0.0, le=10.0)


def _media_item_dict(path: Path, category: Literal["audio", "video"], videos_in: Path) -> dict[str, Any]:
    stat = path.stat()
    paired_video = find_matching_video(path, videos_in) if category == "audio" else None
    return {
        "name": path.name,
        "category": category,
        "size_bytes": stat.st_size,
        "modified_at": stat.st_mtime * 1000,
        "paired_video_name": paired_video.name if paired_video else None,
        "stream_url": f"/api/media/{category}/{quote(path.name)}",
    }


def create_app(
    workspace: WorkspacePaths | None = None,
    engine: PipelineEngine | None = None,
    publishing_service: PublishingService | None = None,
) -> FastAPI:
    ws = workspace or WorkspacePaths()
    ws.ensure_dirs()
    pipe_engine = engine or PipelineEngine(workspace=ws)
    store = JobStore(workspace=ws, engine=pipe_engine)
    root_dir = Path(__file__).resolve().parent.parent
    if publishing_service is not None:
        publisher = publishing_service
    elif workspace is not None:
        ws_root = ws.audios_in.parent.parent
        publisher = PublishingService(PublishingStore(ws_root / ".data" / "publishing"))
    else:
        publisher = PublishingService(
            PublishingStore(root_dir / ".data" / "publishing", env_path=root_dir / ".env")
        )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            store.shutdown()
            publisher.shutdown()

    api = FastAPI(
        title="Cuts Maker AI API",
        version="2.0.0",
        lifespan=lifespan,
    )
    api.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api.include_router(create_publishing_router(publisher, store))

    @api.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", **store.active_summary()}

    @api.get("/api/profiles")
    async def get_editorial_profiles() -> dict[str, Any]:
        profiles = list_editorial_profiles()
        return {
            "default_profile": DEFAULT_PROFILE_SLUG,
            "profiles": [p.to_summary_dict() for p in profiles],
        }

    @api.get("/api/llm/options")
    async def get_llm_options() -> dict[str, Any]:
        installed_ollama = list_ollama_models(DEFAULT_OLLAMA_HOST)
        return {
            "providers": ["ollama", "gemini", "openrouter"],
            "gemini_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
            "openrouter_configured": bool(os.environ.get("OPENROUTER_API_KEY", "").strip()),
            "ollama_models": {
                "installed": installed_ollama,
                "recommended": list(RECOMMENDED_OLLAMA_MODELS),
            },
            "gemini_models": {
                "recommended": list(RECOMMENDED_GEMINI_MODELS),
            },
            "openrouter_models": {
                "recommended": list(RECOMMENDED_OPENROUTER_MODELS),
            },
        }

    @api.get("/api/media")
    async def list_media() -> dict[str, Any]:
        audios = [
            _media_item_dict(p, "audio", ws.videos_in)
            for p in find_input_audios(ws.audios_in)
        ]
        videos = [
            _media_item_dict(p, "video", ws.videos_in)
            for p in find_input_videos(ws.videos_in)
        ]
        return {"items": [*videos, *audios]}

    @api.post("/api/media/upload", status_code=201)
    async def upload_media(file: UploadFile = File(...)) -> dict[str, Any]:
        raw_name = Path(file.filename or "").name
        if not raw_name:
            raise HTTPException(status_code=400, detail="Missing filename")

        try:
            category = detect_media_type(Path(raw_name))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        target_dir = ws.audios_in if category == "audio" else ws.videos_in
        target_dir.mkdir(parents=True, exist_ok=True)
        dest_path = (target_dir / raw_name).resolve()
        if not dest_path.is_relative_to(target_dir.resolve()):
            raise HTTPException(status_code=400, detail="Invalid filename")

        with dest_path.open("wb") as out_fh:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                out_fh.write(chunk)

        return _media_item_dict(
            dest_path,
            "audio" if category == "audio" else "video",
            ws.videos_in,
        )

    @api.get("/api/media/{category}/{filename}")
    async def stream_source_media(
        category: Literal["audio", "video"],
        filename: str,
    ) -> FileResponse:
        safe_name = Path(filename).name
        if safe_name != filename:
            raise HTTPException(status_code=400, detail="Invalid filename")
        folder = ws.audios_in if category == "audio" else ws.videos_in
        file_path = (folder / safe_name).resolve()
        if not file_path.is_relative_to(folder.resolve()) or not file_path.is_file():
            raise HTTPException(status_code=404, detail="Media file not found")
        return FileResponse(file_path)

    @api.get("/api/jobs")
    async def list_jobs() -> dict[str, Any]:
        return {"jobs": store.list_jobs()}

    @api.post("/api/jobs", status_code=201)
    async def create_job(req: CreateJobRequest) -> dict[str, Any]:
        cfg = JobConfig(**req.config.model_dump())
        if cfg.max_duration < cfg.min_duration:
            raise HTTPException(
                status_code=400,
                detail="max_duration must be greater than or equal to min_duration",
            )
        try:
            return store.enqueue_job(
                source_name=req.source_name,
                source_category=req.source_category,
                config=cfg,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/jobs/{job_id}")
    async def get_job(job_id: str) -> dict[str, Any]:
        job = store.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
        return job

    @api.post("/api/jobs/{job_id}/review")
    async def submit_review(job_id: str, req: SubmitReviewRequest) -> dict[str, Any]:
        try:
            cuts_dicts = [c.model_dump(exclude_none=True) for c in req.curated_cuts]
            return store.submit_review(
                job_id=job_id,
                curated_cuts=cuts_dicts,
                burn_subtitles=req.burn_subtitles,
                pad_seconds=req.pad_seconds,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @api.post("/api/jobs/{job_id}/cancel")
    async def cancel_job(job_id: str) -> dict[str, Any]:
        try:
            return store.cancel_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @api.post("/api/jobs/{job_id}/clips/{clip_name}/derive-shorts", status_code=201)
    async def derive_shorts(
        job_id: str,
        clip_name: str,
        req: DeriveShortsRequest,
    ) -> dict[str, Any]:
        if req.short_max_duration < req.short_min_duration:
            raise HTTPException(
                status_code=400,
                detail="short_max_duration must be greater than or equal to short_min_duration",
            )
        try:
            return store.derive_shorts_job(
                parent_job_id=job_id,
                clip_name=clip_name,
                framing_mode=req.framing_mode,
                short_min_duration=req.short_min_duration,
                short_max_duration=req.short_max_duration,
                min_score=req.min_score,
                execution_mode=req.execution_mode,
                llm_provider=req.llm_provider,
                model=req.model,
                editorial_profile=req.editorial_profile,
                burn_subtitles=req.burn_subtitles,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/jobs/{job_id}/events")
    async def stream_job_events(job_id: str) -> StreamingResponse:
        initial = store.get_job(job_id)
        if not initial:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")

        loop = asyncio.get_running_loop()
        queue = store.subscribe(job_id, loop)

        async def event_generator() -> AsyncIterator[str]:
            try:
                current = store.get_job(job_id) or initial
                yield f"event: snapshot\ndata: {json.dumps(current)}\n\n"
                if current["status"] in TERMINAL_OR_PAUSED_STATUSES:
                    return

                while True:
                    try:
                        msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    except TimeoutError:
                        yield ": heartbeat\n\n"
                        continue

                    job_payload = msg.get("job")
                    if job_payload is not None:
                        yield f"event: snapshot\ndata: {json.dumps(job_payload)}\n\n"
                        if job_payload.get("status") in TERMINAL_OR_PAUSED_STATUSES:
                            return
            finally:
                store.unsubscribe(job_id, queue)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @api.get("/api/jobs/{job_id}/clips/{clip_name}")
    async def stream_or_download_clip(
        job_id: str,
        clip_name: str,
        download: bool = Query(default=False),
    ) -> FileResponse:
        clip_path = store.resolve_clip_path(job_id, clip_name)
        if not clip_path:
            raise HTTPException(status_code=404, detail="Rendered clip not found")
        if download:
            return FileResponse(
                clip_path,
                filename=clip_path.name,
                content_disposition_type="attachment",
            )
        return FileResponse(clip_path)

    # Serve built frontend SPA in production when frontend/dist exists
    dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        api.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    index_html = dist_dir / "index.html"
    if index_html.is_file():
        @api.get("/")
        async def serve_spa_index() -> FileResponse:
            return FileResponse(index_html)

        @api.get("/publishing")
        @api.get("/publishing/{rest:path}")
        async def serve_spa_publishing(rest: str = "") -> FileResponse:
            return FileResponse(index_html)

    return api

