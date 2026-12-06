from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def segments_to_srt(segments: list[dict[str, Any]]) -> str:
    blocks: list[str] = []
    for idx, seg in enumerate(segments, start=1):
        start_ts = format_srt_timestamp(float(seg["start"]))
        end_ts = format_srt_timestamp(float(seg["end"]))
        text = str(seg["text"]).strip()
        if not text:
            continue
        blocks.append(f"{idx}\n{start_ts} --> {end_ts}\n{text}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def transcribe_audio(
    audio_path: Path,
    output_dir: Path,
    model_path: str = "./models/medium",
    device: str = "cpu",
    compute_type: str = "int8",
    beam_size: int = 5,
    force: bool = False,
) -> tuple[Path, Path, list[dict[str, Any]]]:
    transcript_path = output_dir / "transcript.json"
    srt_path = output_dir / "subtitles.srt"

    if not force and transcript_path.exists() and srt_path.exists():
        cached = json.loads(transcript_path.read_text(encoding="utf-8"))
        return transcript_path, srt_path, cached["segments"]

    from faster_whisper import WhisperModel

    model = WhisperModel(model_path, device=device, compute_type=compute_type)
    raw_segments, info = model.transcribe(
        str(audio_path),
        vad_filter=True,
        beam_size=beam_size,
        word_timestamps=True,
    )

    total_duration = float(getattr(info, "duration", 0.0))
    segments: list[dict[str, Any]] = []
    for idx, seg in enumerate(raw_segments, start=1):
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
        if total_duration > 0 and idx % 10 == 0:
            pct = min(100.0, (end_sec / total_duration) * 100.0)
            print(
                f"  [Transcribe] {pct:5.1f}% ({end_sec:.0f}s / {total_duration:.0f}s)",
                flush=True,
            )

    payload = {
        "audio": str(audio_path),
        "language": getattr(info, "language", None),
        "duration": round(float(getattr(info, "duration", 0.0)), 2),
        "segments": segments,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    transcript_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    srt_path.write_text(segments_to_srt(segments), encoding="utf-8")

    return transcript_path, srt_path, segments
