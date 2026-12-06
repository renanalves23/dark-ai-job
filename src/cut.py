from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
import re
import subprocess
import time
from typing import Any

from src.cancellation import JobCancelledError
from src.transcribe import format_srt_timestamp

_SRT_TIMING_RE = re.compile(
    r"^\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)


def slugify(text: str, max_length: int = 40) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return (slug[:max_length].rstrip("_")) or "clip"


def _parse_hms_ms(hours: str, minutes: str, seconds: str, ms: str) -> float:
    return (
        int(hours) * 3600.0
        + int(minutes) * 60.0
        + int(seconds)
        + int(ms) / 1000.0
    )


def shift_srt_for_window(
    srt_content: str,
    window_start: float,
    window_end: float,
) -> str:
    """Slice an episode SRT to [window_start, window_end] and shift timestamps by -window_start."""
    clip_duration = max(0.0, window_end - window_start)
    if clip_duration <= 0 or not srt_content.strip():
        return ""

    raw_blocks = re.split(r"\r?\n\s*\r?\n", srt_content.strip())
    shifted_blocks: list[str] = []

    for block in raw_blocks:
        lines = [ln.rstrip("\r") for ln in block.strip().splitlines()]
        if len(lines) < 2:
            continue

        timing_idx = 0 if "-->" in lines[0] else 1
        if timing_idx >= len(lines):
            continue

        match = _SRT_TIMING_RE.match(lines[timing_idx])
        if not match:
            continue

        cue_start = _parse_hms_ms(*match.groups()[:4])
        cue_end = _parse_hms_ms(*match.groups()[4:])
        text_lines = [ln for ln in lines[timing_idx + 1 :] if ln.strip()]
        if not text_lines:
            continue

        if cue_end <= window_start or cue_start >= window_end:
            continue

        rel_start = max(0.0, cue_start - window_start)
        rel_end = min(clip_duration, cue_end - window_start)
        if rel_end - rel_start < 0.05:
            continue

        cue_num = len(shifted_blocks) + 1
        shifted_blocks.append(
            f"{cue_num}\n"
            f"{format_srt_timestamp(rel_start)} --> {format_srt_timestamp(rel_end)}\n"
            + "\n".join(text_lines)
        )

    return "\n\n".join(shifted_blocks) + ("\n" if shifted_blocks else "")


def _escape_ffmpeg_subtitles_path(path: Path) -> str:
    raw = str(path.resolve())
    for ch in ("\\", ":", "'", "[", "]"):
        raw = raw.replace(ch, f"\\{ch}")
    return raw


def _run_cancellable_ffmpeg(
    cmd: list[str],
    should_cancel: Callable[[], bool] | None = None,
) -> None:
    if should_cancel and should_cancel():
        raise JobCancelledError("Job cancelled before cutting clip")

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        while True:
            ret = proc.poll()
            if ret is not None:
                if ret != 0:
                    stderr_text = (proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else "").strip()
                    raise subprocess.CalledProcessError(ret, cmd, stderr=stderr_text)
                return
            if should_cancel and should_cancel():
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise JobCancelledError("Job cancelled while encoding clip")
            time.sleep(0.15)
    finally:
        if proc.stderr:
            proc.stderr.close()


def cut_clips(
    source_path: Path,
    media_type: str,
    cuts: list[dict[str, Any]],
    output_dir: Path,
    pad_seconds: float = 0.5,
    burn_subtitles: bool = False,
    srt_path: Path | None = None,
    on_progress: Callable[[float, str], None] | None = None,
    on_clip_created: Callable[[int, int, Path, dict[str, Any]], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    ext = ".mp4" if media_type == "video" else ".mp3"
    written: list[Path] = []
    srt_raw = (
        srt_path.read_text(encoding="utf-8")
        if (burn_subtitles and media_type == "video" and srt_path and srt_path.exists())
        else ""
    )

    total = len(cuts)
    for idx, cut in enumerate(cuts, start=1):
        if should_cancel and should_cancel():
            raise JobCancelledError("Job cancelled before clip cut")

        start = max(0.0, float(cut["start"]) - pad_seconds)
        end = float(cut["end"]) + pad_seconds
        duration = max(0.1, end - start)

        label = slugify(str(cut.get("label", "highlight")), max_length=16)
        title = slugify(str(cut.get("title", "clip")))
        base_name = f"{idx:02d}_{label}_{title}"
        clip_path = output_dir / f"{base_name}{ext}"

        if on_progress and total > 0:
            pct = round(((idx - 1) / total) * 100.0, 1)
            on_progress(pct, f"Encoding clip {idx}/{total}: {cut.get('title', base_name)}")

        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{start:.2f}",
            "-i",
            str(source_path),
            "-t",
            f"{duration:.2f}",
        ]

        if media_type == "video":
            if srt_raw:
                shifted_srt = shift_srt_for_window(srt_raw, window_start=start, window_end=end)
                if shifted_srt:
                    clip_srt_path = output_dir / f"{base_name}.srt"
                    clip_srt_path.write_text(shifted_srt, encoding="utf-8")
                    escaped_srt = _escape_ffmpeg_subtitles_path(clip_srt_path)
                    cmd += ["-vf", f"subtitles='{escaped_srt}'"]
            cmd += [
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
            ]
        else:
            cmd += ["-c:a", "libmp3lame", "-q:a", "2"]

        cmd.append(str(clip_path))
        _run_cancellable_ffmpeg(cmd, should_cancel=should_cancel)

        meta_payload = {
            "clip_file": clip_path.name,
            "source_file": source_path.name,
            "start": round(float(cut["start"]), 2),
            "end": round(float(cut["end"]), 2),
            "duration": round(float(cut.get("duration", float(cut["end"]) - float(cut["start"]))), 2),
            "label": cut.get("label", "highlight"),
            "score": cut.get("score", 0),
            "title": cut.get("title", ""),
            "reason": cut.get("reason", ""),
        }
        meta_path = output_dir / f"{base_name}.json"
        meta_path.write_text(
            json.dumps(meta_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        written.append(clip_path)

        if on_clip_created:
            on_clip_created(idx, total, clip_path, meta_payload)
        if on_progress and total > 0:
            pct = round((idx / total) * 100.0, 1)
            on_progress(pct, f"Created clip {idx}/{total}: {clip_path.name}")

    return written
