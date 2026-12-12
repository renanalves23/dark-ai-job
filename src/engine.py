from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import json
from pathlib import Path
import time
from typing import Any, Literal
import unicodedata

from src.analyze import (
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_HOST,
    DEFAULT_SHORT_MAX_DURATION,
    DEFAULT_SHORT_MIN_DURATION,
    DEFAULT_VIDEO_CUT_MAX_DURATION,
    DEFAULT_VIDEO_CUT_MIN_DURATION,
    FramingMode,
    OutputMode,
    analyze_transcript,
    build_curated_cuts_template,
    slice_transcript_segments,
)
from src.cancellation import CancellationToken, JobCancelledError
from src.cut import cut_clips
from src.ingest import (
    AUDIO_EXTENSIONS,
    VIDEO_EXTENSIONS,
    IngestResult,
    detect_media_type,
    ingest_media,
    preprocess_audio,
)
from src.llm_provider import LLMProviderName
from src.profiles import DEFAULT_PROFILE_SLUG
from src.transcribe import transcribe_audio

STAGES: tuple[str, ...] = ("ingest", "preprocess", "transcribe", "analyze", "cut")
ExecutionMode = Literal["auto_cut", "review"]
StageName = Literal["ingest", "preprocess", "transcribe", "analyze", "cut"]


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def find_source_audios(audios_in_dir: Path) -> list[Path]:
    if not audios_in_dir.exists():
        return []
    return sorted(
        p
        for p in audios_in_dir.iterdir()
        if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
    )


def find_source_videos(videos_in_dir: Path) -> list[Path]:
    if not videos_in_dir.exists():
        return []
    return sorted(
        p
        for p in videos_in_dir.iterdir()
        if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
    )


def find_matching_video(
    audio_path: Path,
    videos_in_dir: Path,
    *,
    allow_single_fallback: bool = True,
) -> Path | None:
    videos = find_source_videos(videos_in_dir)
    if not videos:
        return None

    target_stem = _norm(audio_path.stem)
    for video in videos:
        if _norm(video.stem) == target_stem:
            return video

    if allow_single_fallback and len(videos) == 1:
        return videos[0]

    return None


# Backwards-compatible aliases for CLI callers/tests
find_input_audios = find_source_audios
find_input_videos = find_source_videos


def build_rendered_clip_entry(
    idx: int,
    clip_name: str,
    media_type: Literal["audio", "video"],
    meta: dict[str, Any],
) -> dict[str, Any]:
    title = str(meta.get("title", "")).strip()
    cut_format = "video_cut" if meta.get("cut_format") == "video_cut" else (
        "short" if meta.get("cut_format") == "short" else "video_cut"
    )
    entry: dict[str, Any] = {
        "id": idx,
        "name": clip_name,
        "media_type": media_type,
        "start": meta["start"],
        "end": meta["end"],
        "duration": meta["duration"],
        "label": meta["label"],
        "score": meta["score"],
        "title": title,
        "youtube_title": str(meta.get("youtube_title") or title).strip(),
        "hook": str(meta.get("hook", "")).strip(),
        "description": str(meta.get("description", "")).strip(),
        "reason": meta.get("reason", ""),
        "cut_format": cut_format,
    }
    if meta.get("framing_mode"):
        entry["framing_mode"] = str(meta["framing_mode"])
    if meta.get("parent_job_id"):
        entry["parent_job_id"] = str(meta["parent_job_id"])
    if meta.get("parent_clip_name"):
        entry["parent_clip_name"] = str(meta["parent_clip_name"])
    return entry


@dataclass(frozen=True)
class WorkspacePaths:
    audios_in: Path = Path("audios/in")
    audios_out: Path = Path("audios/out")
    videos_in: Path = Path("videos/in")
    videos_out: Path = Path("videos/out")

    @classmethod
    def from_root(cls, root: Path) -> WorkspacePaths:
        return cls(
            audios_in=root / "audios" / "in",
            audios_out=root / "audios" / "out",
            videos_in=root / "videos" / "in",
            videos_out=root / "videos" / "out",
        )

    def ensure_dirs(self) -> None:
        for directory in (self.audios_in, self.audios_out, self.videos_in, self.videos_out):
            directory.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class ResolvedMediaTarget:
    source_path: Path
    source_category: Literal["audio", "video"]
    cut_source_path: Path
    paired_video_path: Path | None
    media_type: Literal["audio", "video"]
    audio_out_dir: Path
    clips_out_dir: Path


@dataclass
class JobConfig:
    whisper_model: str = "./models/medium"
    model: str = DEFAULT_MODEL
    ollama_host: str = DEFAULT_OLLAMA_HOST
    min_duration: float = 15.0
    max_duration: float = 90.0
    min_score: int = 6
    pad_seconds: float = 0.5
    burn_subtitles: bool = False
    force: bool = False
    from_stage: StageName = "ingest"
    execution_mode: ExecutionMode = "auto_cut"
    output_mode: OutputMode = "short"
    video_cut_min_duration: float = DEFAULT_VIDEO_CUT_MIN_DURATION
    video_cut_max_duration: float = DEFAULT_VIDEO_CUT_MAX_DURATION
    short_min_duration: float = DEFAULT_SHORT_MIN_DURATION
    short_max_duration: float = DEFAULT_SHORT_MAX_DURATION
    framing_mode: FramingMode = "center_crop"
    llm_provider: LLMProviderName = "ollama"
    editorial_profile: str = DEFAULT_PROFILE_SLUG
    window_start: float | None = None
    window_end: float | None = None
    parent_job_id: str | None = None
    parent_clip_name: str | None = None


@dataclass
class PipelineResult:
    status: Literal["completed", "awaiting_review"]
    source_path: Path
    matched_video_path: Path | None
    media_type: Literal["audio", "video"]
    audio_out_dir: Path
    clips_out_dir: Path
    duration: float
    segments_count: int
    candidate_cuts: list[dict[str, Any]] = field(default_factory=list)
    curated_cuts: list[dict[str, Any]] = field(default_factory=list)
    rendered_clips: list[dict[str, Any]] = field(default_factory=list)
    processing_ms: int = 0


def _load_or_init_curated_cuts(
    audio_out_dir: Path,
    candidate_cuts: list[dict[str, Any]],
    force: bool = False,
) -> list[dict[str, Any]]:
    feedback_path = audio_out_dir / "feedback.json"
    if not force and feedback_path.exists():
        try:
            existing = json.loads(feedback_path.read_text(encoding="utf-8"))
            if isinstance(existing, list) and existing:
                return build_curated_cuts_template(existing)
        except json.JSONDecodeError:
            pass
    curated = build_curated_cuts_template(candidate_cuts)
    audio_out_dir.mkdir(parents=True, exist_ok=True)
    feedback_path.write_text(
        json.dumps(curated, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return curated


def _approved_cuts_for_rendering(curated_cuts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    approved: list[dict[str, Any]] = []
    for item in curated_cuts:
        is_approved = True if item.get("approved") is None else bool(item.get("approved"))
        if not is_approved:
            continue
        start = round(float(item.get("adjusted_start", item["start"])), 2)
        end = round(float(item.get("adjusted_end", item["end"])), 2)
        if end <= start:
            continue
        title = str(item.get("title", "Untitled clip")).strip() or "Untitled clip"
        cut_format = "video_cut" if item.get("cut_format") == "video_cut" else (
            "short" if item.get("cut_format") == "short" else "video_cut"
        )
        cut_dict: dict[str, Any] = {
            "start": start,
            "end": end,
            "duration": round(end - start, 2),
            "label": str(item.get("label", "highlight")),
            "score": int(item.get("score", 0)),
            "title": title,
            "youtube_title": str(item.get("youtube_title") or title).strip() or title,
            "hook": str(item.get("hook", "")).strip(),
            "description": str(item.get("description", "")).strip(),
            "reason": str(item.get("reason", "")).strip(),
            "notes": str(item.get("notes", "")).strip(),
            "cut_format": cut_format,
        }
        if item.get("framing_mode"):
            cut_dict["framing_mode"] = str(item["framing_mode"])
        approved.append(cut_dict)
    return approved


class PipelineEngine:
    """Deep module unifying CLI and Web execution over the canonical media workspace."""

    def __init__(
        self,
        workspace: WorkspacePaths | None = None,
        *,
        ingester: Callable[..., IngestResult] = ingest_media,
        preprocessor: Callable[..., Path] = preprocess_audio,
        transcriber: Callable[..., tuple[Path, Path, list[dict[str, Any]]]] = transcribe_audio,
        analyzer: Callable[..., tuple[Path, list[dict[str, Any]]]] = analyze_transcript,
        cutter: Callable[..., list[Path]] = cut_clips,
    ) -> None:
        self.workspace = workspace or WorkspacePaths()
        self._ingester = ingester
        self._preprocessor = preprocessor
        self._transcriber = transcriber
        self._analyzer = analyzer
        self._cutter = cutter

    def resolve_media_target(self, source_path: Path) -> ResolvedMediaTarget:
        detected = detect_media_type(source_path)
        source_category: Literal["audio", "video"] = "video" if detected == "video" else "audio"
        audio_out_dir = self.workspace.audios_out / source_path.stem

        if source_category == "video":
            return ResolvedMediaTarget(
                source_path=source_path,
                source_category="video",
                cut_source_path=source_path,
                paired_video_path=source_path,
                media_type="video",
                audio_out_dir=audio_out_dir,
                clips_out_dir=self.workspace.videos_out / source_path.stem,
            )

        matched_video = find_matching_video(source_path, self.workspace.videos_in)
        if matched_video is not None:
            return ResolvedMediaTarget(
                source_path=source_path,
                source_category="audio",
                cut_source_path=matched_video,
                paired_video_path=matched_video,
                media_type="video",
                audio_out_dir=audio_out_dir,
                clips_out_dir=self.workspace.videos_out / matched_video.stem,
            )

        return ResolvedMediaTarget(
            source_path=source_path,
            source_category="audio",
            cut_source_path=source_path,
            paired_video_path=None,
            media_type="audio",
            audio_out_dir=audio_out_dir,
            clips_out_dir=audio_out_dir / "clips",
        )

    def run_job(
        self,
        source_path: Path,
        config: JobConfig | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
        cancel_token: CancellationToken | None = None,
    ) -> PipelineResult:
        cfg = config or JobConfig()
        started_at = time.time()
        start_idx = STAGES.index(cfg.from_stage)
        should_cancel = (lambda: cancel_token.is_cancelled) if cancel_token else None

        def emit(payload: dict[str, Any]) -> None:
            if on_event:
                on_event(payload)

        def check_cancel() -> None:
            if cancel_token:
                cancel_token.check()

        check_cancel()
        emit({"type": "stage_started", "stage": "ingest", "stage_index": 0})
        emit({"type": "log", "level": "info", "message": f"[1/5 Ingest] Inspecting {source_path.name}..."})

        ingest_res = self._ingester(
            source_path,
            output_root=self.workspace.audios_out,
            force=cfg.force and start_idx <= 0,
        )
        audio_out_dir = ingest_res.output_dir
        emit({"type": "stage_progress", "stage": "ingest", "progress": 100.0, "detail": ingest_res.source_path.name})
        emit(
            {
                "type": "log",
                "level": "success",
                "message": f"[1/5 Ingest] {ingest_res.media_type.upper()} -> {ingest_res.source_path.name}",
            }
        )

        check_cancel()
        emit({"type": "stage_started", "stage": "preprocess", "stage_index": 1})
        if start_idx <= 1:
            emit({"type": "log", "level": "info", "message": f"[2/5 Preprocess] Converting {ingest_res.source_path.name} to 16kHz mono WAV..."})
            audio_path = self._preprocessor(
                ingest_res.source_path,
                output_dir=audio_out_dir,
                force=cfg.force,
            )
        else:
            candidate_wav = audio_out_dir / "audio.wav"
            audio_path = candidate_wav if candidate_wav.exists() else ingest_res.audio_path
        emit({"type": "stage_progress", "stage": "preprocess", "progress": 100.0, "detail": audio_path.name})
        emit(
            {
                "type": "log",
                "level": "success",
                "message": f"[2/5 Preprocess] 16kHz mono WAV -> {audio_path.name}",
            }
        )

        check_cancel()
        transcript_path = audio_out_dir / "transcript.json"
        srt_path = audio_out_dir / "subtitles.srt"

        emit({"type": "stage_started", "stage": "transcribe", "stage_index": 2})
        if start_idx <= 2:
            transcript_path, srt_path, segments = self._transcriber(
                audio_path=audio_path,
                output_dir=audio_out_dir,
                model_path=cfg.whisper_model,
                force=cfg.force,
                on_progress=lambda pct, msg: emit(
                    {"type": "stage_progress", "stage": "transcribe", "progress": pct, "detail": msg}
                ),
                should_cancel=should_cancel,
            )
        else:
            if not transcript_path.exists():
                raise FileNotFoundError(
                    f"Cannot start from '{cfg.from_stage}': {transcript_path} not found."
                )
            segments = json.loads(transcript_path.read_text(encoding="utf-8"))["segments"]

        duration = 0.0
        if transcript_path.exists():
            try:
                duration = float(json.loads(transcript_path.read_text(encoding="utf-8")).get("duration", 0.0))
            except (ValueError, KeyError, json.JSONDecodeError):
                duration = 0.0
        if duration <= 0.0 and segments:
            duration = round(max(float(s["end"]) for s in segments), 2)

        emit({"type": "stage_progress", "stage": "transcribe", "progress": 100.0, "detail": f"{len(segments)} segments"})
        emit({"type": "stats", "duration": duration, "segments": len(segments)})
        emit(
            {
                "type": "log",
                "level": "success",
                "message": f"[3/5 Transcribe] {len(segments)} segments -> {srt_path.name}",
            }
        )

        check_cancel()
        analyze_out_dir = (
            audio_out_dir / f"derived_{cfg.parent_job_id}"
            if cfg.parent_job_id
            else audio_out_dir
        )
        analyze_out_dir.mkdir(parents=True, exist_ok=True)
        cuts_path = analyze_out_dir / "cuts.json"
        emit({"type": "stage_started", "stage": "analyze", "stage_index": 3})

        analysis_segments = segments
        if cfg.window_start is not None and cfg.window_end is not None:
            analysis_segments = slice_transcript_segments(
                segments, cfg.window_start, cfg.window_end
            )

        if start_idx <= 3:
            cuts_path, candidate_cuts = self._analyzer(
                segments=analysis_segments,
                output_dir=analyze_out_dir,
                model=cfg.model,
                ollama_host=cfg.ollama_host,
                min_duration=cfg.min_duration,
                max_duration=cfg.max_duration,
                min_score=cfg.min_score,
                force=cfg.force or bool(cfg.parent_job_id),
                output_mode=cfg.output_mode,
                video_cut_min_duration=cfg.video_cut_min_duration,
                video_cut_max_duration=cfg.video_cut_max_duration,
                short_min_duration=cfg.short_min_duration,
                short_max_duration=cfg.short_max_duration,
                framing_mode=cfg.framing_mode,
                llm_provider_name=cfg.llm_provider,
                editorial_profile=cfg.editorial_profile,
                on_progress=lambda pct, msg: emit(
                    {"type": "stage_progress", "stage": "analyze", "progress": pct, "detail": msg}
                ),
                should_cancel=should_cancel,
            )
        else:
            if not cuts_path.exists():
                raise FileNotFoundError(
                    f"Cannot start from '{cfg.from_stage}': {cuts_path} not found."
                )
            candidate_cuts = json.loads(cuts_path.read_text(encoding="utf-8"))

        curated_cuts = _load_or_init_curated_cuts(
            analyze_out_dir, candidate_cuts, force=(cfg.force and start_idx <= 3) or bool(cfg.parent_job_id)
        )
        emit({"type": "stage_progress", "stage": "analyze", "progress": 100.0, "detail": f"{len(candidate_cuts)} cuts"})
        emit({"type": "stats", "cuts_found": len(candidate_cuts)})
        emit({"type": "cuts", "candidate_cuts": candidate_cuts, "curated_cuts": curated_cuts})
        emit(
            {
                "type": "log",
                "level": "success",
                "message": f"[4/5 Analyze] {len(candidate_cuts)} candidate cut(s) -> {cuts_path.name}",
            }
        )

        target = self.resolve_media_target(ingest_res.source_path)

        if cfg.execution_mode == "review" and start_idx <= 3:
            processing_ms = int((time.time() - started_at) * 1000)
            emit(
                {
                    "type": "log",
                    "level": "info",
                    "message": f"[Review Mode] Awaiting curation of {len(curated_cuts)} cut(s) before rendering.",
                }
            )
            emit({"type": "awaiting_review", "curated_cuts": curated_cuts})
            return PipelineResult(
                status="awaiting_review",
                source_path=ingest_res.source_path,
                matched_video_path=target.paired_video_path if target.source_category == "audio" else target.source_path,
                media_type=target.media_type,
                audio_out_dir=audio_out_dir,
                clips_out_dir=target.clips_out_dir,
                duration=duration,
                segments_count=len(segments),
                candidate_cuts=candidate_cuts,
                curated_cuts=curated_cuts,
                rendered_clips=[],
                processing_ms=processing_ms,
            )

        return self._execute_cut_stage(
            ingest_res=ingest_res,
            target=target,
            srt_path=srt_path,
            duration=duration,
            segments_count=len(segments),
            candidate_cuts=candidate_cuts,
            curated_cuts=curated_cuts,
            cfg=cfg,
            started_at=started_at,
            emit=emit,
            should_cancel=should_cancel,
        )

    def render_curated_cuts(
        self,
        source_path: Path,
        curated_cuts: list[dict[str, Any]],
        config: JobConfig | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
        cancel_token: CancellationToken | None = None,
    ) -> PipelineResult:
        cfg = config or JobConfig()
        started_at = time.time()
        should_cancel = (lambda: cancel_token.is_cancelled) if cancel_token else None

        def emit(payload: dict[str, Any]) -> None:
            if on_event:
                on_event(payload)

        if cancel_token:
            cancel_token.check()

        ingest_res = self._ingester(
            source_path,
            output_root=self.workspace.audios_out,
            force=False,
        )
        target = self.resolve_media_target(ingest_res.source_path)
        audio_out_dir = ingest_res.output_dir
        srt_path = audio_out_dir / "subtitles.srt"
        transcript_path = audio_out_dir / "transcript.json"
        cuts_path = audio_out_dir / "cuts.json"

        duration = 0.0
        segments_count = 0
        if transcript_path.exists():
            t_data = json.loads(transcript_path.read_text(encoding="utf-8"))
            segments_count = len(t_data.get("segments", []))
            duration = float(t_data.get("duration", 0.0))

        candidate_cuts = (
            json.loads(cuts_path.read_text(encoding="utf-8"))
            if cuts_path.exists()
            else []
        )

        normalized_curated = build_curated_cuts_template(curated_cuts)
        feedback_path = audio_out_dir / "feedback.json"
        feedback_path.write_text(
            json.dumps(normalized_curated, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        emit({"type": "cuts", "candidate_cuts": candidate_cuts, "curated_cuts": normalized_curated})

        return self._execute_cut_stage(
            ingest_res=ingest_res,
            target=target,
            srt_path=srt_path,
            duration=duration,
            segments_count=segments_count,
            candidate_cuts=candidate_cuts,
            curated_cuts=normalized_curated,
            cfg=cfg,
            started_at=started_at,
            emit=emit,
            should_cancel=should_cancel,
        )

    def _execute_cut_stage(
        self,
        *,
        ingest_res: IngestResult,
        target: ResolvedMediaTarget,
        srt_path: Path,
        duration: float,
        segments_count: int,
        candidate_cuts: list[dict[str, Any]],
        curated_cuts: list[dict[str, Any]],
        cfg: JobConfig,
        started_at: float,
        emit: Callable[[dict[str, Any]], None],
        should_cancel: Callable[[], bool] | None,
    ) -> PipelineResult:
        if should_cancel and should_cancel():
            raise JobCancelledError("Job cancelled before cut stage")

        approved_cuts = _approved_cuts_for_rendering(curated_cuts)

        emit({"type": "stage_started", "stage": "cut", "stage_index": 4})
        if target.paired_video_path is not None and target.source_category == "audio":
            emit(
                {
                    "type": "log",
                    "level": "info",
                    "message": f"[5/5 Cut] Paired audio with video -> {target.paired_video_path.name}",
                }
            )

        rendered_clips: list[dict[str, Any]] = []
        if not approved_cuts:
            emit(
                {
                    "type": "log",
                    "level": "warning",
                    "message": "[5/5 Cut] No approved cuts met criteria. Try lowering min_score or min_duration.",
                }
            )
            emit({"type": "stage_progress", "stage": "cut", "progress": 100.0, "detail": "No clips to render"})
        else:
            def handle_clip_created(idx: int, _total: int, clip_path: Path, meta: dict[str, Any]) -> None:
                clip_entry = build_rendered_clip_entry(idx, clip_path.name, target.media_type, meta)
                rendered_clips.append(clip_entry)
                emit({"type": "clip_created", "clip": clip_entry})
                emit({"type": "stats", "clips_created": len(rendered_clips)})

            written_paths = self._cutter(
                source_path=target.cut_source_path,
                media_type=target.media_type,
                cuts=approved_cuts,
                output_dir=target.clips_out_dir,
                pad_seconds=cfg.pad_seconds,
                burn_subtitles=cfg.burn_subtitles,
                srt_path=srt_path,
                default_framing_mode=cfg.framing_mode,
                parent_job_id=cfg.parent_job_id,
                parent_clip_name=cfg.parent_clip_name,
                on_progress=lambda pct, msg: emit(
                    {"type": "stage_progress", "stage": "cut", "progress": pct, "detail": msg}
                ),
                on_clip_created=handle_clip_created,
                should_cancel=should_cancel,
            )

            if not rendered_clips and written_paths:
                for idx, clip_path in enumerate(written_paths, start=1):
                    cut_meta = approved_cuts[idx - 1]
                    clip_entry = build_rendered_clip_entry(idx, clip_path.name, target.media_type, cut_meta)
                    rendered_clips.append(clip_entry)
                    emit({"type": "clip_created", "clip": clip_entry})

            emit({"type": "stage_progress", "stage": "cut", "progress": 100.0, "detail": f"{len(rendered_clips)} clips"})
            emit(
                {
                    "type": "log",
                    "level": "success",
                    "message": f"[5/5 Cut] Rendered {len(rendered_clips)} clip(s) in {target.clips_out_dir}",
                }
            )

        processing_ms = int((time.time() - started_at) * 1000)
        emit({"type": "stats", "clips_created": len(rendered_clips), "processing_ms": processing_ms})
        emit({"type": "completed", "clips": rendered_clips, "processing_ms": processing_ms})

        return PipelineResult(
            status="completed",
            source_path=ingest_res.source_path,
            matched_video_path=target.paired_video_path,
            media_type=target.media_type,
            audio_out_dir=ingest_res.output_dir,
            clips_out_dir=target.clips_out_dir,
            duration=duration,
            segments_count=segments_count,
            candidate_cuts=candidate_cuts,
            curated_cuts=curated_cuts,
            rendered_clips=rendered_clips,
            processing_ms=processing_ms,
        )
