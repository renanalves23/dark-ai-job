from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
import threading
from typing import Any

from src.cancellation import JobCancelledError

_MODEL_CACHE: dict[tuple[str, str, str], Any] = {}
_MODEL_LOCK = threading.Lock()


def get_whisper_model(
    model_path: str,
    device: str = "cpu",
    compute_type: str = "int8",
) -> Any:
    key = (model_path, device, compute_type)
    with _MODEL_LOCK:
        cached = _MODEL_CACHE.get(key)
        if cached is not None:
            return cached
        from faster_whisper import WhisperModel

        model = WhisperModel(model_path, device=device, compute_type=compute_type)
        _MODEL_CACHE[key] = model
        return model


def format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def segments_to_srt(segments: list[dict[str, Any]]) -> str:
    blocks: list[str] = []
    for seg in segments:
        start_ts = format_srt_timestamp(float(seg["start"]))
        end_ts = format_srt_timestamp(float(seg["end"]))
        text = str(seg["text"]).strip()
        if not text:
            continue
        cue_idx = len(blocks) + 1
        blocks.append(f"{cue_idx}\n{start_ts} --> {end_ts}\n{text}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def transcribe_audio(
    audio_path: Path,
    output_dir: Path,
    model_path: str = "./models/medium",
    device: str = "cpu",
    compute_type: str = "int8",
    beam_size: int = 5,
    force: bool = False,
    on_progress: Callable[[float, str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[Path, Path, list[dict[str, Any]]]:
    if should_cancel and should_cancel():
        raise JobCancelledError("Job cancelled before transcription")

    transcript_path = output_dir / "transcript.json"
    srt_path = output_dir / "subtitles.srt"

    if not force and transcript_path.exists() and srt_path.exists():
        cached = json.loads(transcript_path.read_text(encoding="utf-8"))
        segments = cached["segments"]
        if on_progress:
            on_progress(100.0, f"Loaded cached transcript ({len(segments)} segments)")
        return transcript_path, srt_path, segments

    if on_progress:
        on_progress(2.0, f"Loading Whisper model ({model_path})...")

    model = get_whisper_model(model_path=model_path, device=device, compute_type=compute_type)
    raw_segments, info = model.transcribe(
        str(audio_path),
        vad_filter=True,
        beam_size=beam_size,
        word_timestamps=True,
    )

    total_duration = float(getattr(info, "duration", 0.0))
    segments: list[dict[str, Any]] = []
    for idx, seg in enumerate(raw_segments, start=1):
        if should_cancel and should_cancel():
            raise JobCancelledError("Job cancelled during transcription")

        words = [
            {
                "start": round(float(w.start), 2),
                "end": round(float(w.end), 2),
                "word": w.word,
            }
            for w in (seg.words or [])
        ]
        end_sec = round(float(seg.end), 2)
        segments.append(
            {
                "start": round(float(seg.start), 2),
                "end": end_sec,
                "text": seg.text.strip(),
                "words": words,
            }
        )
        if total_duration > 0:
            pct = round(min(99.0, (end_sec / total_duration) * 100.0), 1)
            if on_progress and (idx == 1 or idx % 5 == 0):
                on_progress(pct, f"Transcribed {end_sec:.0f}s / {total_duration:.0f}s ({pct:.1f}%)")
            if idx % 10 == 0:
                print(
                    f"  [Transcribe] {pct:5.1f}% ({end_sec:.0f}s / {total_duration:.0f}s)",
                    flush=True,
                )

    payload = {
        "audio": str(audio_path),
        "language": getattr(info, "language", None),
        "duration": round(total_duration, 2),
        "segments": segments,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    transcript_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    srt_path.write_text(segments_to_srt(segments), encoding="utf-8")

    if on_progress:
        on_progress(100.0, f"Transcription complete ({len(segments)} segments)")

    return transcript_path, srt_path, segments
