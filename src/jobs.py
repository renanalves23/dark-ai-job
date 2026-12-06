from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import threading
import time
from typing import Any, Literal
from urllib.parse import quote
import uuid

from src.analyze import build_curated_cuts_template
from src.cancellation import CancellationToken, JobCancelledError
from src.engine import (
    STAGES,
    JobConfig,
    PipelineEngine,
    WorkspacePaths,
    find_matching_video,
)
from src.ingest import detect_media_type

JobStatus = Literal[
    "queued",
    "running",
    "awaiting_review",
    "completed",
    "cancelled",
    "error",
]

TERMINAL_OR_PAUSED_STATUSES: frozenset[str] = frozenset(
    {"awaiting_review", "completed", "cancelled", "error"}
)


def _compute_overall_progress(current_stage: int, stage_progress: dict[str, float]) -> float:
    weight = 100.0 / len(STAGES)
    stage_name = STAGES[min(max(current_stage, 0), len(STAGES) - 1)]
    pct = float(stage_progress.get(stage_name, 0.0))
    return round(min(100.0, current_stage * weight + (pct / 100.0) * weight), 1)


@dataclass
class JobRecord:
    job_id: str
    source_name: str
    source_category: Literal["audio", "video"]
    paired_video_name: str | None
    media_type: Literal["audio", "video"]
    status: JobStatus
    current_stage: int = 0
    stage_progress: dict[str, float] = field(
        default_factory=lambda: {"ingest": 0.0, "transcribe": 0.0, "analyze": 0.0, "cut": 0.0}
    )
    overall_progress: float = 0.0
    config: dict[str, Any] = field(default_factory=dict)
    stats: dict[str, Any] = field(
        default_factory=lambda: {
            "duration": 0.0,
            "segments": 0,
            "cuts_found": 0,
            "clips_created": 0,
            "processing_ms": 0,
        }
    )
    logs: list[dict[str, Any]] = field(default_factory=list)
    candidate_cuts: list[dict[str, Any]] = field(default_factory=list)
    curated_cuts: list[dict[str, Any]] = field(default_factory=list)
    rendered_clips: list[dict[str, Any]] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    error: str | None = None

    def to_storage_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_api_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.paired_video_name:
            data["source_stream_url"] = f"/api/media/video/{quote(self.paired_video_name)}"
        else:
            data["source_stream_url"] = f"/api/media/{self.source_category}/{quote(self.source_name)}"

        enriched_clips = []
        for clip in self.rendered_clips:
            clip_name = str(clip["name"])
            encoded_name = quote(clip_name)
            enriched_clips.append(
                {
                    **clip,
                    "stream_url": f"/api/jobs/{self.job_id}/clips/{encoded_name}",
                    "download_url": f"/api/jobs/{self.job_id}/clips/{encoded_name}?download=1",
                }
            )
        data["rendered_clips"] = enriched_clips
        return data


class JobStore:
    """Disk-backed sequential job queue and real-time event broadcaster."""

    def __init__(self, workspace: WorkspacePaths, engine: PipelineEngine) -> None:
        self.workspace = workspace
        self.engine = engine
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cuts-job")
        self._jobs: dict[str, JobRecord] = {}
        self._cancel_tokens: dict[str, CancellationToken] = {}
        self._subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]]] = {}
        self._hydrate_from_disk()

    def shutdown(self) -> None:
        with self._lock:
            for token in self._cancel_tokens.values():
                token.cancel()
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _job_dir_for_stem(self, stem: str) -> Path:
        return self.workspace.audios_out / stem

    def _persist_job(self, record: JobRecord) -> None:
        stem = Path(record.source_name).stem
        job_dir = self._job_dir_for_stem(stem)
        job_dir.mkdir(parents=True, exist_ok=True)
        job_file = job_dir / "job.json"
        job_file.write_text(
            json.dumps(record.to_storage_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _hydrate_from_disk(self) -> None:
        if not self.workspace.audios_out.exists():
            return

        for job_dir in sorted(self.workspace.audios_out.iterdir()):
            if not job_dir.is_dir():
                continue

            job_json_path = job_dir / "job.json"
            if job_json_path.exists():
                try:
                    raw = json.loads(job_json_path.read_text(encoding="utf-8"))
                    if raw.get("status") in ("queued", "running"):
                        raw["status"] = "error"
                        raw["error"] = "Interrupted by server restart"
                    record = JobRecord(**raw)
                    self._jobs[record.job_id] = record
                    continue
                except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                    pass

            # Hydrate CLI-created job artifacts if present
            transcript_path = job_dir / "transcript.json"
            cuts_path = job_dir / "cuts.json"
            if not transcript_path.exists() and not cuts_path.exists():
                continue

            stem = job_dir.name
            source_name = f"{stem}.mp3"
            source_category: Literal["audio", "video"] = "audio"
            for candidate in self.workspace.videos_in.glob(f"{stem}.*"):
                if candidate.is_file():
                    source_name = candidate.name
                    source_category = "video"
                    break
            for candidate in self.workspace.audios_in.glob(f"{stem}.*"):
                if candidate.is_file():
                    source_name = candidate.name
                    source_category = "audio"
                    break

            paired_video = (
                find_matching_video(Path(source_name), self.workspace.videos_in)
                if source_category == "audio"
                else Path(source_name)
            )
            media_type: Literal["audio", "video"] = (
                "video" if (source_category == "video" or paired_video is not None) else "audio"
            )

            duration = 0.0
            segments_count = 0
            if transcript_path.exists():
                try:
                    t_data = json.loads(transcript_path.read_text(encoding="utf-8"))
                    duration = float(t_data.get("duration", 0.0))
                    segments_count = len(t_data.get("segments", []))
                except (ValueError, json.JSONDecodeError):
                    pass

            candidate_cuts: list[dict[str, Any]] = []
            if cuts_path.exists():
                try:
                    candidate_cuts = json.loads(cuts_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    candidate_cuts = []

            feedback_path = job_dir / "feedback.json"
            curated_cuts = build_curated_cuts_template(candidate_cuts)
            if feedback_path.exists():
                try:
                    curated_cuts = build_curated_cuts_template(
                        json.loads(feedback_path.read_text(encoding="utf-8"))
                    )
                except json.JSONDecodeError:
                    pass

            clips_dir = (
                self.workspace.videos_out / stem
                if media_type == "video"
                else job_dir / "clips"
            )
            rendered_clips: list[dict[str, Any]] = []
            if clips_dir.exists():
                for idx, meta_file in enumerate(sorted(clips_dir.glob("*.json")), start=1):
                    try:
                        meta = json.loads(meta_file.read_text(encoding="utf-8"))
                        clip_file = clips_dir / meta["clip_file"]
                        if clip_file.exists():
                            rendered_clips.append(
                                {
                                    "id": idx,
                                    "name": clip_file.name,
                                    "media_type": media_type,
                                    "start": meta["start"],
                                    "end": meta["end"],
                                    "duration": meta["duration"],
                                    "label": meta["label"],
                                    "score": meta["score"],
                                    "title": meta["title"],
                                    "reason": meta["reason"],
                                }
                            )
                    except (KeyError, json.JSONDecodeError):
                        continue

            status: JobStatus = "completed" if rendered_clips else "awaiting_review"
            job_id = f"cli-{stem}"
            record = JobRecord(
                job_id=job_id,
                source_name=source_name,
                source_category=source_category,
                paired_video_name=paired_video.name if (paired_video and source_category == "audio") else None,
                media_type=media_type,
                status=status,
                current_stage=3 if rendered_clips else 2,
                stage_progress={
                    "ingest": 100.0,
                    "transcribe": 100.0 if transcript_path.exists() else 0.0,
                    "analyze": 100.0 if cuts_path.exists() else 0.0,
                    "cut": 100.0 if rendered_clips else 0.0,
                },
                overall_progress=100.0 if rendered_clips else 75.0,
                config=asdict(JobConfig()),
                stats={
                    "duration": duration,
                    "segments": segments_count,
                    "cuts_found": len(candidate_cuts),
                    "clips_created": len(rendered_clips),
                    "processing_ms": 0,
                },
                candidate_cuts=candidate_cuts,
                curated_cuts=curated_cuts,
                rendered_clips=rendered_clips,
                created_at=job_dir.stat().st_mtime,
                updated_at=job_dir.stat().st_mtime,
            )
            self._jobs[job_id] = record

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            ordered = sorted(
                self._jobs.values(),
                key=lambda r: r.updated_at,
                reverse=True,
            )
            return [r.to_api_dict() for r in ordered]

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            return rec.to_api_dict() if rec else None

    def resolve_clip_path(self, job_id: str, clip_name: str) -> Path | None:
        safe_name = Path(clip_name).name
        if safe_name != clip_name:
            return None
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec:
                return None
            stem = Path(rec.paired_video_name or rec.source_name).stem
            if rec.media_type == "video":
                candidate = (self.workspace.videos_out / stem / safe_name).resolve()
                base = self.workspace.videos_out.resolve()
            else:
                candidate = (self.workspace.audios_out / Path(rec.source_name).stem / "clips" / safe_name).resolve()
                base = self.workspace.audios_out.resolve()

            if not candidate.is_relative_to(base) or not candidate.is_file():
                return None
            return candidate

    def active_summary(self) -> dict[str, Any]:
        with self._lock:
            running = next((r.job_id for r in self._jobs.values() if r.status == "running"), None)
            queued = sum(1 for r in self._jobs.values() if r.status == "queued")
            return {"active_job_id": running, "queued_count": queued}

    def subscribe(
        self, job_id: str, loop: asyncio.AbstractEventLoop
    ) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        with self._lock:
            self._subscribers.setdefault(job_id, []).append((loop, q))
        return q

    def unsubscribe(
        self, job_id: str, q: asyncio.Queue[dict[str, Any]]
    ) -> None:
        with self._lock:
            subs = self._subscribers.get(job_id, [])
            self._subscribers[job_id] = [(lp, sq) for (lp, sq) in subs if sq is not q]

    def _broadcast(self, job_id: str, event: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subscribers.get(job_id, []))
        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(q.put_nowait, event)
            except RuntimeError:
                pass

    def _resolve_source_path(self, source_name: str, source_category: Literal["audio", "video"]) -> Path:
        safe_name = Path(source_name).name
        if safe_name != source_name:
            raise ValueError(f"Invalid media filename: {source_name}")
        folder = self.workspace.audios_in if source_category == "audio" else self.workspace.videos_in
        source_path = (folder / safe_name).resolve()
        if not source_path.is_relative_to(folder.resolve()) or not source_path.is_file():
            raise FileNotFoundError(f"Source media not found: {source_category}/{safe_name}")
        return source_path

    def enqueue_job(
        self,
        source_name: str,
        source_category: Literal["audio", "video"],
        config: JobConfig,
    ) -> dict[str, Any]:
        source_path = self._resolve_source_path(source_name, source_category)
        detected = detect_media_type(source_path)
        if detected != source_category:
            raise ValueError(f"File '{source_name}' is '{detected}', not '{source_category}'.")

        paired_video = (
            find_matching_video(source_path, self.workspace.videos_in)
            if source_category == "audio"
            else None
        )
        effective_media_type: Literal["audio", "video"] = (
            "video" if (source_category == "video" or paired_video is not None) else "audio"
        )

        job_id = uuid.uuid4().hex[:10]
        now = time.time()
        record = JobRecord(
            job_id=job_id,
            source_name=source_path.name,
            source_category=source_category,
            paired_video_name=paired_video.name if paired_video else None,
            media_type=effective_media_type,
            status="queued",
            current_stage=STAGES.index(config.from_stage),
            config=asdict(config),
            logs=[
                {
                    "level": "info",
                    "message": f"Job queued for {source_path.name} ({config.execution_mode})",
                    "timestamp": now * 1000,
                }
            ],
            created_at=now,
            updated_at=now,
        )
        token = CancellationToken()

        with self._lock:
            self._jobs[job_id] = record
            self._cancel_tokens[job_id] = token
            self._persist_job(record)

        self._executor.submit(self._run_worker, job_id, source_path, config, token)
        return record.to_api_dict()

    def submit_review(
        self,
        job_id: str,
        curated_cuts: list[dict[str, Any]],
        burn_subtitles: bool | None = None,
        pad_seconds: float | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec:
                raise KeyError(f"Job not found: {job_id}")
            if rec.status in ("queued", "running"):
                raise ValueError(f"Cannot submit review while job is {rec.status}")

            source_path = self._resolve_source_path(rec.source_name, rec.source_category)
            cfg_dict = dict(rec.config)
            if burn_subtitles is not None:
                cfg_dict["burn_subtitles"] = burn_subtitles
            if pad_seconds is not None:
                cfg_dict["pad_seconds"] = pad_seconds
            cfg = JobConfig(**cfg_dict)

            rec.config = asdict(cfg)
            rec.curated_cuts = build_curated_cuts_template(curated_cuts)
            rec.rendered_clips = []
            rec.stats["clips_created"] = 0
            rec.status = "queued"
            rec.current_stage = 3
            rec.stage_progress["cut"] = 0.0
            rec.overall_progress = 75.0
            rec.error = None
            rec.updated_at = time.time()
            rec.logs.append(
                {
                    "level": "info",
                    "message": "Curated cuts submitted; queuing clip rendering...",
                    "timestamp": time.time() * 1000,
                }
            )
            token = CancellationToken()
            self._cancel_tokens[job_id] = token
            self._persist_job(rec)
            api_dict = rec.to_api_dict()

        self._broadcast(job_id, {"type": "snapshot", "job": api_dict})
        self._executor.submit(
            self._run_review_cut_worker,
            job_id,
            source_path,
            rec.curated_cuts,
            cfg,
            token,
        )
        return api_dict

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec:
                raise KeyError(f"Job not found: {job_id}")
            token = self._cancel_tokens.get(job_id)
            if token:
                token.cancel()
            if rec.status in ("queued", "running"):
                rec.status = "cancelled"
                rec.updated_at = time.time()
                rec.logs.append(
                    {
                        "level": "warning",
                        "message": "Job cancelled by user",
                        "timestamp": time.time() * 1000,
                    }
                )
                self._persist_job(rec)
            api_dict = rec.to_api_dict()

        self._broadcast(job_id, {"type": "snapshot", "job": api_dict})
        return api_dict

    def _apply_engine_event(self, job_id: str, event: dict[str, Any]) -> None:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec:
                return
            ev_type = event.get("type")
            now = time.time()
            rec.updated_at = now

            if ev_type == "stage_started":
                rec.current_stage = int(event["stage_index"])
                rec.overall_progress = _compute_overall_progress(rec.current_stage, rec.stage_progress)
            elif ev_type == "stage_progress":
                stage = str(event["stage"])
                rec.stage_progress[stage] = round(float(event["progress"]), 1)
                rec.overall_progress = _compute_overall_progress(rec.current_stage, rec.stage_progress)
            elif ev_type == "log":
                rec.logs.append(
                    {
                        "level": event.get("level", "info"),
                        "message": event.get("message", ""),
                        "timestamp": now * 1000,
                    }
                )
                rec.logs = rec.logs[-500:]
            elif ev_type == "stats":
                for k in ("duration", "segments", "cuts_found", "clips_created", "processing_ms"):
                    if k in event:
                        rec.stats[k] = event[k]
            elif ev_type == "cuts":
                rec.candidate_cuts = event.get("candidate_cuts", rec.candidate_cuts)
                rec.curated_cuts = event.get("curated_cuts", rec.curated_cuts)
            elif ev_type == "clip_created":
                rec.rendered_clips.append(event["clip"])
                rec.stats["clips_created"] = len(rec.rendered_clips)

            snapshot = rec.to_api_dict()

        self._broadcast(job_id, {"type": "snapshot", "job": snapshot})

    def _run_worker(
        self,
        job_id: str,
        source_path: Path,
        config: JobConfig,
        token: CancellationToken,
    ) -> None:
        if token.is_cancelled:
            return

        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec or rec.status == "cancelled":
                return
            rec.status = "running"
            rec.updated_at = time.time()
            self._persist_job(rec)
            self._broadcast(job_id, {"type": "snapshot", "job": rec.to_api_dict()})

        try:
            result = self.engine.run_job(
                source_path,
                config=config,
                on_event=lambda ev: self._apply_engine_event(job_id, ev),
                cancel_token=token,
            )
            with self._lock:
                rec = self._jobs[job_id]
                rec.status = result.status
                rec.media_type = "video" if result.media_type == "video" else "audio"
                rec.paired_video_name = (
                    result.matched_video_path.name
                    if (result.matched_video_path and rec.source_category == "audio")
                    else None
                )
                rec.candidate_cuts = result.candidate_cuts
                rec.curated_cuts = result.curated_cuts
                rec.rendered_clips = result.rendered_clips
                rec.stats.update(
                    {
                        "duration": result.duration,
                        "segments": result.segments_count,
                        "cuts_found": len(result.candidate_cuts),
                        "clips_created": len(result.rendered_clips),
                        "processing_ms": result.processing_ms,
                    }
                )
                rec.overall_progress = 100.0 if result.status == "completed" else 75.0
                rec.updated_at = time.time()
                self._persist_job(rec)
                snapshot = rec.to_api_dict()
            self._broadcast(job_id, {"type": "snapshot", "job": snapshot})
        except JobCancelledError:
            with self._lock:
                rec = self._jobs[job_id]
                rec.status = "cancelled"
                rec.updated_at = time.time()
                self._persist_job(rec)
                snapshot = rec.to_api_dict()
            self._broadcast(job_id, {"type": "snapshot", "job": snapshot})
        except Exception as exc:
            with self._lock:
                rec = self._jobs[job_id]
                rec.status = "error"
                rec.error = str(exc)
                rec.logs.append(
                    {
                        "level": "error",
                        "message": f"Job failed: {exc}",
                        "timestamp": time.time() * 1000,
                    }
                )
                rec.updated_at = time.time()
                self._persist_job(rec)
                snapshot = rec.to_api_dict()
            self._broadcast(job_id, {"type": "snapshot", "job": snapshot})

    def _run_review_cut_worker(
        self,
        job_id: str,
        source_path: Path,
        curated_cuts: list[dict[str, Any]],
        config: JobConfig,
        token: CancellationToken,
    ) -> None:
        if token.is_cancelled:
            return

        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec or rec.status == "cancelled":
                return
            rec.status = "running"
            rec.updated_at = time.time()
            self._persist_job(rec)
            self._broadcast(job_id, {"type": "snapshot", "job": rec.to_api_dict()})

        try:
            result = self.engine.render_curated_cuts(
                source_path,
                curated_cuts=curated_cuts,
                config=config,
                on_event=lambda ev: self._apply_engine_event(job_id, ev),
                cancel_token=token,
            )
            with self._lock:
                rec = self._jobs[job_id]
                rec.status = "completed"
                rec.curated_cuts = result.curated_cuts
                rec.rendered_clips = result.rendered_clips
                rec.stats["clips_created"] = len(result.rendered_clips)
                rec.stats["processing_ms"] = rec.stats.get("processing_ms", 0) + result.processing_ms
                rec.stage_progress["cut"] = 100.0
                rec.overall_progress = 100.0
                rec.updated_at = time.time()
                self._persist_job(rec)
                snapshot = rec.to_api_dict()
            self._broadcast(job_id, {"type": "snapshot", "job": snapshot})
        except JobCancelledError:
            with self._lock:
                rec = self._jobs[job_id]
                rec.status = "cancelled"
                rec.updated_at = time.time()
                self._persist_job(rec)
                snapshot = rec.to_api_dict()
            self._broadcast(job_id, {"type": "snapshot", "job": snapshot})
        except Exception as exc:
            with self._lock:
                rec = self._jobs[job_id]
                rec.status = "error"
                rec.error = str(exc)
                rec.logs.append(
                    {
                        "level": "error",
                        "message": f"Clip rendering failed: {exc}",
                        "timestamp": time.time() * 1000,
                    }
                )
                rec.updated_at = time.time()
                self._persist_job(rec)
                snapshot = rec.to_api_dict()
            self._broadcast(job_id, {"type": "snapshot", "job": snapshot})
