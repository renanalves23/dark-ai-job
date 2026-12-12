from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".opus"}


@dataclass(frozen=True)
class IngestResult:
    source_path: Path
    media_type: str  # "video" or "audio"
    audio_path: Path
    output_dir: Path


def detect_media_type(input_path: Path) -> str:
    ext = input_path.suffix.lower()
    if ext in VIDEO_EXTENSIONS:
        return "video"
    if ext in AUDIO_EXTENSIONS:
        return "audio"
    raise ValueError(
        f"Unsupported media extension '{ext}' for '{input_path}'. "
        f"Supported video: {sorted(VIDEO_EXTENSIONS)}; audio: {sorted(AUDIO_EXTENSIONS)}"
    )


def extract_audio_wav(video_path: Path, output_wav: Path) -> Path:
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        "16000",
        "-ac",
        "1",
        str(output_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return output_wav


def preprocess_audio(
    source_path: Path,
    output_dir: Path,
    force: bool = False,
) -> Path:
    """Convert audio or extract video audio into a 16kHz mono WAV for fast transcription."""
    target_wav = output_dir / "audio.wav"
    if force or not target_wav.exists():
        extract_audio_wav(source_path, target_wav)
    return target_wav


def ingest_media(
    input_path: Path,
    output_root: Path = Path("output"),
    force: bool = False,
) -> IngestResult:
    source = input_path.expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"Input file not found: {source}")

    media_type = detect_media_type(source)
    job_dir = output_root / source.stem
    job_dir.mkdir(parents=True, exist_ok=True)

    return IngestResult(
        source_path=source,
        media_type=media_type,
        audio_path=source,
        output_dir=job_dir,
    )
