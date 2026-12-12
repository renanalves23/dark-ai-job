from __future__ import annotations

import asyncio
from collections.abc import Callable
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
    PipelineResult,
    WorkspacePaths,
    build_rendered_clip_entry,
)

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


def _now_ms() -> float:
    return time.time() * 1000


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
        default_factory=lambda: {"ingest": 0.0, "preprocess": 0.0, "transcribe": 0.0, "analyze": 0.0, "cut": 0.0}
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
    # Wall-clock start of the currently running work segment (None while idle/paused)
    run_started_at: float | None = None
    error: str | None = None
    parent_job_id: str | None = None
    parent_clip_name: str | None = None

    @property
    def stem(self) -> str:
        return Path(self.source_name).stem

    def add_log(self, level: str, message: str) -> None:
        self.logs.append({"level": level, "message": message, "timestamp": _now_ms()})
        self.logs = self.logs[-500:]

    def to_api_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.paired_video_name:
            data["source_stream_url"] = f"/api/media/video/{quote(self.paired_video_name)}"
        else:
            data["source_stream_url"] = f"/api/media/{self.source_category}/{quote(self.source_name)}"

        data["rendered_clips"] = [
            {
                **clip,
                "stream_url": f"/api/jobs/{self.job_id}/clips/{quote(str(clip['name']))}",
                "download_url": f"/api/jobs/{self.job_id}/clips/{quote(str(clip['name']))}?download=1",
            }
            for clip in self.rendered_clips
        ]
        return data


class JobStore:
    """Disk-backed sequential Job queue and real-time event broadcaster.

    Each Job is persisted at ``audios/out/<stem>/jobs/<job_id>.json`` so multiple
    Jobs over the same Source Media never overwrite each other.
    """

    def __init__(self, workspace: WorkspacePaths, engine: PipelineEngine) -> None:
        self.workspace = workspace
        self.engine = engine
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cuts-job")
        self._jobs: dict[str, JobRecord] = {}
        self._cancel_tokens: dict[str, CancellationToken] = {}
        self._subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]]] = {}
        self._hydrate_from_disk(startup=True)

    def shutdown(self) -> None:
        with self._lock:
            for token in self._cancel_tokens.values():
                token.cancel()
        self._executor.shutdown(wait=False, cancel_futures=True)

    # ------------------------------------------------------------------ persistence

    def _persist_job(self, record: JobRecord) -> None:
        jobs_dir = self.workspace.audios_out / record.stem / "jobs"
        jobs_dir.mkdir(parents=True, exist_ok=True)
        (jobs_dir / f"{record.job_id}.json").write_text(
            json.dumps(asdict(record), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _load_record_file(self, path: Path, startup: bool) -> JobRecord | None:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            record = JobRecord(**raw)
        except (TypeError, ValueError, KeyError, json.JSONDecodeError):
            return None
        if startup and record.status in ("queued", "running"):
            record.status = "error"
            record.error = "Interrupted by server restart"
            record.run_started_at = None
        return record

    def _record_from_cli_artifacts(self, job_dir: Path) -> JobRecord | None:
        transcript_path = job_dir / "transcript.json"
        cuts_path = job_dir / "cuts.json"
        if not transcript_path.exists() and not cuts_path.exists():
            return None

        stem = job_dir.name
        source_path: Path | None = None
        for folder in (self.workspace.audios_in, self.workspace.videos_in):
            match = next((p for p in folder.glob(f"{stem}.*") if p.is_file()), None)
            if match is not None:
                source_path = match
                break
        if source_path is None:
            source_path = self.workspace.audios_in / f"{stem}.mp3"

        try:
            target = self.engine.resolve_media_target(source_path)
        except ValueError:
            return None

        duration, segments_count = 0.0, 0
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
                pass

        curated_cuts = build_curated_cuts_template(candidate_cuts)
        feedback_path = job_dir / "feedback.json"
        if feedback_path.exists():
            try:
                curated_cuts = build_curated_cuts_template(
                    json.loads(feedback_path.read_text(encoding="utf-8"))
                )
            except json.JSONDecodeError:
                pass

        rendered_clips: list[dict[str, Any]] = []
        if target.clips_out_dir.exists():
            for idx, meta_file in enumerate(sorted(target.clips_out_dir.glob("*.json")), start=1):
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    if (target.clips_out_dir / meta["clip_file"]).exists():
                        rendered_clips.append(
                            build_rendered_clip_entry(idx, meta["clip_file"], target.media_type, meta)
                        )
                except (KeyError, json.JSONDecodeError):
                    continue

        mtime = job_dir.stat().st_mtime
        return JobRecord(
            job_id=f"cli-{stem}",
            source_name=source_path.name,
            source_category=target.source_category,
            paired_video_name=(
                target.paired_video_path.name
                if (target.paired_video_path and target.source_category == "audio")
                else None
            ),
            media_type=target.media_type,
            status="completed" if rendered_clips else "awaiting_review",
            current_stage=3 if rendered_clips else 2,
            stage_progress={
                "ingest": 100.0,
                "preprocess": 100.0 if (job_dir / "audio.wav").exists() else 0.0,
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
            created_at=mtime,
            updated_at=mtime,
        )

    def _hydrate_from_disk(self, startup: bool = False) -> None:
        """Load persisted Jobs and CLI-produced artifacts. Safe to call on every query."""
        if not self.workspace.audios_out.exists():
            return

        with self._lock:
            for job_dir in sorted(self.workspace.audios_out.iterdir()):
                if not job_dir.is_dir():
                    continue

                record_files = sorted((job_dir / "jobs").glob("*.json")) if (job_dir / "jobs").is_dir() else []
                if record_files:
                    for path in record_files:
                        if path.stem in self._jobs:
                            continue
                        record = self._load_record_file(path, startup)
                        if record:
                            self._jobs[record.job_id] = record
                    continue

                cli_job_id = f"cli-{job_dir.name}"
                if cli_job_id in self._jobs:
                    continue
                record = self._record_from_cli_artifacts(job_dir)
                if record:
                    self._jobs[record.job_id] = record

    # ------------------------------------------------------------------ queries

    def list_jobs(self) -> list[dict[str, Any]]:
        self._hydrate_from_disk()
        with self._lock:
            ordered = sorted(self._jobs.values(), key=lambda r: r.updated_at, reverse=True)
            return [r.to_api_dict() for r in ordered]

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
        if rec is None:
            self._hydrate_from_disk()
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
            source_name = rec.source_name
            category = rec.source_category
        folder = self.workspace.audios_in if category == "audio" else self.workspace.videos_in
        try:
            target = self.engine.resolve_media_target(folder / source_name)
        except ValueError:
            return None
        base = target.clips_out_dir.resolve()
        candidate = (base / safe_name).resolve()
        if not candidate.is_relative_to(base) or not candidate.is_file():
            return None
        return candidate

    def active_summary(self) -> dict[str, Any]:
        with self._lock:
            running = next((r.job_id for r in self._jobs.values() if r.status == "running"), None)
            queued = sum(1 for r in self._jobs.values() if r.status == "queued")
            return {"active_job_id": running, "queued_count": queued}

    # ------------------------------------------------------------------ SSE fan-out

    def subscribe(self, job_id: str, loop: asyncio.AbstractEventLoop) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        with self._lock:
            self._subscribers.setdefault(job_id, []).append((loop, q))
        return q

    def unsubscribe(self, job_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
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

    def _commit(self, rec: JobRecord, event: dict[str, Any] | None = None) -> None:
        """Persist the record and broadcast an optional incremental event followed by a snapshot."""
        rec.updated_at = time.time()
        self._persist_job(rec)
        snapshot = rec.to_api_dict()
        if event is not None:
            self._broadcast(rec.job_id, {"type": event["type"], "payload": event})
        self._broadcast(rec.job_id, {"type": "snapshot", "job": snapshot})

    # ------------------------------------------------------------------ commands

    def _resolve_source_path(self, source_name: str, source_category: Literal["audio", "video"]) -> Path:
        safe_name = Path(source_name).name
        if safe_name != source_name:
            raise ValueError(f"Invalid media filename: {source_name}")
        folder = self.workspace.audios_in if source_category == "audio" else self.workspace.videos_in
        source_path = (folder / safe_name).resolve()
        if not source_path.is_relative_to(folder.resolve()) or not source_path.is_file():
            raise FileNotFoundError(f"Source media not found: {source_category}/{safe_name}")
        return source_path

    def _find_existing_completed_job(
        self,
        source_stem: str,
        output_mode: str,
    ) -> JobRecord | None:
        """Find a completed top-level job for the same source stem and output mode."""
        with self._lock:
            for rec in self._jobs.values():
                if (
                    rec.stem == source_stem
                    and rec.status == "completed"
                    and rec.parent_job_id is None
                    and rec.config.get("output_mode", "short") == output_mode
                ):
                    return rec
        return None

    def enqueue_job(
        self,
        source_name: str,
        source_category: Literal["audio", "video"],
        config: JobConfig,
    ) -> dict[str, Any]:
        source_path = self._resolve_source_path(source_name, source_category)
        target = self.engine.resolve_media_target(source_path)
        if target.source_category != source_category:
            raise ValueError(f"File '{source_name}' is '{target.source_category}', not '{source_category}'.")

        # Only deduplicate when not forced, not a child job, and same output_mode
        if not config.force and config.parent_job_id is None:
            existing_completed = self._find_existing_completed_job(source_path.stem, config.output_mode)
            if existing_completed:
                existing_completed.add_log(
                    "info",
                    f"Duplicate request for {source_path.name} ({config.output_mode}) - returning existing completed job",
                )
                return existing_completed.to_api_dict()

        record = JobRecord(
            job_id=uuid.uuid4().hex[:10],
            source_name=source_path.name,
            source_category=source_category,
            paired_video_name=(
                target.paired_video_path.name
                if (target.paired_video_path and source_category == "audio")
                else None
            ),
            media_type=target.media_type,
            status="queued",
            current_stage=STAGES.index(config.from_stage),
            config=asdict(config),
            parent_job_id=config.parent_job_id,
            parent_clip_name=config.parent_clip_name,
        )
        record.add_log("info", f"Job queued for {source_path.name} ({config.execution_mode}, {config.output_mode})")
        token = CancellationToken()

        with self._lock:
            self._jobs[record.job_id] = record
            self._cancel_tokens[record.job_id] = token
            self._persist_job(record)

        self._executor.submit(
            self._run_tracked,
            record.job_id,
            token,
            lambda on_event: self.engine.run_job(
                source_path, config=config, on_event=on_event, cancel_token=token
            ),
        )
        return record.to_api_dict()

    def derive_shorts_job(
        self,
        parent_job_id: str,
        clip_name: str,
        *,
        framing_mode: str = "center_crop",
        short_min_duration: float = 30.0,
        short_max_duration: float = 179.0,
        min_score: int | None = None,
        execution_mode: Literal["auto_cut", "review"] = "review",
        llm_provider: str | None = None,
        model: str | None = None,
        editorial_profile: str | None = None,
        burn_subtitles: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            parent = self._jobs.get(parent_job_id)
            if not parent:
                raise KeyError(f"Parent job not found: {parent_job_id}")
            clip = next((c for c in parent.rendered_clips if c.get("name") == clip_name), None)
            if clip is None:
                raise FileNotFoundError(f"Clip '{clip_name}' not found in job '{parent_job_id}'")

            parent_cfg = dict(parent.config)
            child_cfg = JobConfig(
                whisper_model=str(parent_cfg.get("whisper_model", "./models/medium")),
                model=model or str(parent_cfg.get("model", "llama3.1:8b")),
                ollama_host=str(parent_cfg.get("ollama_host", "http://localhost:11434")),
                min_duration=short_min_duration,
                max_duration=short_max_duration,
                min_score=min_score if min_score is not None else int(parent_cfg.get("min_score", 6)),
                pad_seconds=float(parent_cfg.get("pad_seconds", 0.5)),
                burn_subtitles=(
                    burn_subtitles
                    if burn_subtitles is not None
                    else bool(parent_cfg.get("burn_subtitles", False))
                ),
                force=True,
                from_stage="analyze",
                execution_mode=execution_mode,
                output_mode="short",
                short_min_duration=short_min_duration,
                short_max_duration=short_max_duration,
                framing_mode=framing_mode,  # type: ignore[arg-type]
                llm_provider=(llm_provider or parent_cfg.get("llm_provider", "ollama")),  # type: ignore[arg-type]
                editorial_profile=editorial_profile or str(parent_cfg.get("editorial_profile", "podcast-comedia-br")),
                window_start=float(clip["start"]),
                window_end=float(clip["end"]),
                parent_job_id=parent.job_id,
                parent_clip_name=clip_name,
            )
            source_name = parent.source_name
            source_category = parent.source_category

        return self.enqueue_job(
            source_name=source_name,
            source_category=source_category,
            config=child_cfg,
        )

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
            rec.add_log("info", "Curated cuts submitted; queuing clip rendering...")
            token = CancellationToken()
            self._cancel_tokens[job_id] = token
            curated_snapshot = list(rec.curated_cuts)
            self._commit(rec)
            api_dict = rec.to_api_dict()

        self._executor.submit(
            self._run_tracked,
            job_id,
            token,
            lambda on_event: self.engine.render_curated_cuts(
                source_path,
                curated_cuts=curated_snapshot,
                config=cfg,
                on_event=on_event,
                cancel_token=token,
            ),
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
                rec.run_started_at = None
                rec.add_log("warning", "Job cancelled by user")
                self._commit(rec, {"type": "status", "status": "cancelled"})
            return rec.to_api_dict()

    # ------------------------------------------------------------------ worker

    def _apply_engine_event(self, job_id: str, event: dict[str, Any]) -> None:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec or rec.status == "cancelled":
                return
            ev_type = event.get("type")

            if ev_type == "stage_started":
                rec.current_stage = int(event["stage_index"])
            elif ev_type == "stage_progress":
                rec.stage_progress[str(event["stage"])] = round(float(event["progress"]), 1)
            elif ev_type == "log":
                rec.add_log(event.get("level", "info"), event.get("message", ""))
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

            rec.overall_progress = _compute_overall_progress(rec.current_stage, rec.stage_progress)
            self._commit(rec, event)

    def _run_tracked(
        self,
        job_id: str,
        token: CancellationToken,
        work: Callable[[Callable[[dict[str, Any]], None]], PipelineResult],
    ) -> None:
        """Shared lifecycle for every Job run: running -> (completed|awaiting_review|cancelled|error)."""
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec or rec.status == "cancelled" or token.is_cancelled:
                return
            rec.status = "running"
            rec.run_started_at = time.time()
            self._commit(rec, {"type": "status", "status": "running"})
            prior_ms = int(rec.stats.get("processing_ms", 0)) if rec.current_stage == 3 else 0

        try:
            result = work(lambda ev: self._apply_engine_event(job_id, ev))
        except JobCancelledError:
            self._finish(job_id, token, status="cancelled")
            return
        except Exception as exc:  # noqa: BLE001 - surface any engine failure to the UI
            self._finish(job_id, token, status="error", error=str(exc))
            return

        self._finish(job_id, token, status=result.status, result=result, prior_ms=prior_ms)

    def _finish(
        self,
        job_id: str,
        token: CancellationToken,
        *,
        status: JobStatus,
        result: PipelineResult | None = None,
        error: str | None = None,
        prior_ms: int = 0,
    ) -> None:
        with self._lock:
            rec = self._jobs[job_id]
            rec.run_started_at = None
            # A cancel that raced with completion always wins.
            if token.is_cancelled or rec.status == "cancelled":
                rec.status = "cancelled"
                self._commit(rec, {"type": "status", "status": "cancelled"})
                return

            rec.status = status
            if error:
                rec.error = error
                rec.add_log("error", f"Job failed: {error}")
                self._commit(rec, {"type": "error", "message": error})
                return

            if result is not None:
                rec.media_type = result.media_type
                rec.candidate_cuts = result.candidate_cuts
                rec.curated_cuts = result.curated_cuts
                rec.rendered_clips = result.rendered_clips
                rec.stats.update(
                    {
                        "duration": result.duration or rec.stats.get("duration", 0.0),
                        "segments": result.segments_count or rec.stats.get("segments", 0),
                        "cuts_found": len(result.candidate_cuts),
                        "clips_created": len(result.rendered_clips),
                        "processing_ms": prior_ms + result.processing_ms,
                    }
                )
                if result.status == "completed":
                    rec.stage_progress["cut"] = 100.0
                    rec.overall_progress = 100.0
                else:
                    rec.overall_progress = 75.0
            self._commit(rec, {"type": "complete" if status == "completed" else "status", "status": status})
