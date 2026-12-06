from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
from typing import Any


def slugify(text: str, max_length: int = 40) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return (slug[:max_length].rstrip("_")) or "clip"


def cut_clips(
    source_path: Path,
    media_type: str,
    cuts: list[dict[str, Any]],
    output_dir: Path,
    pad_seconds: float = 0.5,
    burn_subtitles: bool = False,
    srt_path: Path | None = None,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    ext = ".mp4" if media_type == "video" else ".mp3"
    written: list[Path] = []

    for idx, cut in enumerate(cuts, start=1):
        start = max(0.0, float(cut["start"]) - pad_seconds)
        end = float(cut["end"]) + pad_seconds
        duration = max(0.1, end - start)

        label = slugify(str(cut.get("label", "highlight")), max_length=16)
        title = slugify(str(cut.get("title", "clip")))
        base_name = f"{idx:02d}_{label}_{title}"
        clip_path = output_dir / f"{base_name}{ext}"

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
            if burn_subtitles and srt_path and srt_path.exists():
                escaped_srt = str(srt_path).replace("\\", "\\\\").replace(":", "\\:")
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
        subprocess.run(
            cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
        )

        meta_path = output_dir / f"{base_name}.json"
        meta_path.write_text(
            json.dumps(
                {
                    "clip_file": clip_path.name,
                    "source_file": source_path.name,
                    "start": cut["start"],
                    "end": cut["end"],
                    "duration": cut.get("duration", round(end - start, 2)),
                    "label": cut.get("label", "highlight"),
                    "score": cut.get("score"),
                    "title": cut.get("title", ""),
                    "reason": cut.get("reason", ""),
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        written.append(clip_path)

    return written
