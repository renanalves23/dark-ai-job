from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
import urllib.error
import urllib.request

DEFAULT_OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
DEFAULT_MODEL = "llama3.1:8b"

CUTS_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "cuts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start": {"type": "number"},
                    "end": {"type": "number"},
                    "label": {
                        "type": "string",
                        "enum": ["funny", "insightful", "story", "controversial", "highlight"],
                    },
                    "score": {"type": "integer", "minimum": 1, "maximum": 10},
                    "title": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["start", "end", "label", "score", "title", "reason"],
            },
        }
    },
    "required": ["cuts"],
}

SYSTEM_PROMPT = (
    "You are an expert podcast and YouTube clip editor. Given a timestamped transcript chunk, "
    "find the 1 to 3 best standalone moments suitable for YouTube Shorts or clips "
    "(funny, insightful, strong opinion, or engaging story). "
    "Each clip should span multiple consecutive segments (typically 15 to 90 seconds) with a clear start and end. "
    "Use exact start and end times in seconds from the transcript timestamps. "
    "Write the 'title' and 'reason' in the same language as the transcript. "
    "Return ONLY valid JSON matching the requested schema."
)


def chunk_segments(
    segments: list[dict[str, Any]],
    window_seconds: float = 240.0,
    overlap_seconds: float = 30.0,
) -> list[list[dict[str, Any]]]:
    if not segments:
        return []
    if window_seconds <= overlap_seconds:
        raise ValueError("window_seconds must be greater than overlap_seconds")

    chunks: list[list[dict[str, Any]]] = []
    start_time = float(segments[0]["start"])
    max_end = max(float(s["end"]) for s in segments)
    step = window_seconds - overlap_seconds

    cursor = start_time
    while cursor <= max_end:
        window_end = cursor + window_seconds
        window = [
            s
            for s in segments
            if float(s["end"]) > cursor and float(s["start"]) < window_end
        ]
        if window:
            chunks.append(window)
        if window_end >= max_end:
            break
        cursor += step

    return chunks


def format_chunk_for_prompt(chunk: list[dict[str, Any]]) -> str:
    lines = [
        f"[{float(seg['start']):.2f}s - {float(seg['end']):.2f}s] {str(seg['text']).strip()}"
        for seg in chunk
        if str(seg.get("text", "")).strip()
    ]
    return "\n".join(lines)


def call_ollama_for_cuts(
    chunk_text: str,
    model: str = DEFAULT_MODEL,
    ollama_host: str = DEFAULT_OLLAMA_HOST,
    timeout_seconds: int = 180,
) -> list[dict[str, Any]]:
    url = f"{ollama_host.rstrip('/')}/api/chat"
    body = {
        "model": model,
        "stream": False,
        "format": CUTS_JSON_SCHEMA,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Analyze this podcast transcript chunk and return the best clip timestamps:\n\n"
                    f"{chunk_text}"
                ),
            },
        ],
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Could not reach Ollama at {url}. Make sure Ollama is running and model '{model}' is pulled."
        ) from exc

    content = data.get("message", {}).get("content", "{}")
    parsed = json.loads(content)
    cuts = parsed.get("cuts", [])
    return cuts if isinstance(cuts, list) else []


def merge_and_filter_cuts(
    cuts: list[dict[str, Any]],
    min_duration: float = 15.0,
    max_duration: float = 90.0,
    min_score: int = 6,
    overlap_threshold: float = 0.5,
) -> list[dict[str, Any]]:
    valid: list[dict[str, Any]] = []
    for c in cuts:
        try:
            start = round(float(c["start"]), 2)
            end = round(float(c["end"]), 2)
            score = int(c.get("score", 0))
        except (KeyError, TypeError, ValueError):
            continue

        duration = end - start
        if duration < min_duration or duration > max_duration or score < min_score:
            continue

        valid.append(
            {
                "start": start,
                "end": end,
                "duration": round(duration, 2),
                "label": str(c.get("label", "highlight")),
                "score": score,
                "title": str(c.get("title", "Untitled clip")).strip(),
                "reason": str(c.get("reason", "")).strip(),
            }
        )

    # Sort by highest score first, then earliest start time
    valid.sort(key=lambda x: (-x["score"], x["start"]))

    selected: list[dict[str, Any]] = []
    for candidate in valid:
        is_duplicate = False
        for kept in selected:
            inter_start = max(candidate["start"], kept["start"])
            inter_end = min(candidate["end"], kept["end"])
            overlap = max(0.0, inter_end - inter_start)
            shorter = min(candidate["duration"], kept["duration"])
            if shorter > 0 and (overlap / shorter) >= overlap_threshold:
                is_duplicate = True
                break
        if not is_duplicate:
            selected.append(candidate)

    selected.sort(key=lambda x: x["start"])
    return selected


def analyze_transcript(
    segments: list[dict[str, Any]],
    output_dir: Path,
    model: str = DEFAULT_MODEL,
    ollama_host: str = DEFAULT_OLLAMA_HOST,
    window_seconds: float = 240.0,
    overlap_seconds: float = 30.0,
    min_duration: float = 15.0,
    max_duration: float = 90.0,
    min_score: int = 6,
    force: bool = False,
) -> tuple[Path, list[dict[str, Any]]]:
    cuts_path = output_dir / "cuts.json"
    if not force and cuts_path.exists():
        cached = json.loads(cuts_path.read_text(encoding="utf-8"))
        return cuts_path, cached

    chunks = chunk_segments(
        segments, window_seconds=window_seconds, overlap_seconds=overlap_seconds
    )
    raw_cuts: list[dict[str, Any]] = []
    for idx, chunk in enumerate(chunks, start=1):
        print(f"Analyzing chunk {idx}/{len(chunks)} with local model '{model}'...")
        chunk_text = format_chunk_for_prompt(chunk)
        raw_cuts.extend(
            call_ollama_for_cuts(chunk_text, model=model, ollama_host=ollama_host)
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    raw_cuts_path = output_dir / "raw_cuts.json"
    raw_cuts_path.write_text(
        json.dumps(raw_cuts, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    final_cuts = merge_and_filter_cuts(
        raw_cuts,
        min_duration=min_duration,
        max_duration=max_duration,
        min_score=min_score,
    )

    cuts_path.write_text(
        json.dumps(final_cuts, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    feedback_path = output_dir / "feedback.json"
    if force or not feedback_path.exists():
        feedback_template = [
            {
                **cut,
                "approved": None,
                "adjusted_start": cut["start"],
                "adjusted_end": cut["end"],
                "notes": "",
            }
            for cut in final_cuts
        ]
        feedback_path.write_text(
            json.dumps(feedback_template, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    return cuts_path, final_cuts
