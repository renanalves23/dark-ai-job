from __future__ import annotations

from collections.abc import Callable
import json
import os
from pathlib import Path
from typing import Any
import urllib.error
import urllib.request

from src.cancellation import JobCancelledError

DEFAULT_OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
DEFAULT_MODEL = "llama3.1:8b"
DEFAULT_MIN_CUTS = 3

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


def build_system_prompt(min_duration: float = 15.0, max_duration: float = 90.0) -> str:
    min_s = int(round(min_duration))
    max_s = int(round(max_duration))
    return (
        "You are an expert podcast and YouTube clip editor. Given a timestamped transcript chunk, "
        "find the 1 to 3 best standalone moments suitable for YouTube Shorts or clips "
        "(funny, insightful, strong opinion, or engaging story). "
        f"CRITICAL DURATION RULE: Each clip MUST span multiple consecutive transcript segments so that "
        f"(end - start) is strictly between {min_s} and {max_s} seconds. "
        "Never return a single 2 to 10 second sentence by itself — include the setup before and payoff after the punchline. "
        "Use exact start and end times in seconds from the transcript timestamps. "
        "Write the 'title' and 'reason' in the same language as the transcript. "
        "Return ONLY valid JSON matching the requested schema."
    )


SYSTEM_PROMPT = build_system_prompt()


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
    min_duration: float = 15.0,
    max_duration: float = 90.0,
) -> list[dict[str, Any]]:
    url = f"{ollama_host.rstrip('/')}/api/chat"
    system_prompt = build_system_prompt(min_duration=min_duration, max_duration=max_duration)
    body = {
        "model": model,
        "stream": False,
        "format": CUTS_JSON_SCHEMA,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    f"Analyze this podcast transcript chunk and return 1 to 3 complete clips "
                    f"({int(round(min_duration))}s to {int(round(max_duration))}s each):\n\n"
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


def _format_mmss(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    return f"{total // 60:02d}:{total % 60:02d}"


def _is_overlapping(
    candidate: dict[str, Any],
    selected: list[dict[str, Any]],
    overlap_threshold: float,
) -> bool:
    for kept in selected:
        inter_start = max(candidate["start"], kept["start"])
        inter_end = min(candidate["end"], kept["end"])
        overlap = max(0.0, inter_end - inter_start)
        shorter = min(candidate["duration"], kept["duration"])
        if shorter > 0 and (overlap / shorter) >= overlap_threshold:
            return True
    return False


def _normalize_cut_to_segments(
    start: float,
    end: float,
    segments: list[dict[str, Any]],
    min_duration: float,
    max_duration: float,
) -> tuple[float, float, bool]:
    """Expand short cuts or trim overly long cuts along Transcript Segment boundaries.

    Returns (new_start, new_end, was_adjusted).
    """
    if not segments:
        return start, end, False

    duration = end - start
    if min_duration <= duration <= max_duration:
        return start, end, False

    # Find overlapping segments (or nearest segment to the midpoint).
    overlapping_indices = [
        idx
        for idx, seg in enumerate(segments)
        if float(seg["end"]) > start and float(seg["start"]) < end
    ]
    if overlapping_indices:
        lo, hi = overlapping_indices[0], overlapping_indices[-1]
    else:
        mid = (start + end) / 2.0
        nearest = min(
            range(len(segments)),
            key=lambda i: abs(((float(segments[i]["start"]) + float(segments[i]["end"])) / 2.0) - mid),
        )
        lo = hi = nearest

    cur_start = float(segments[lo]["start"])
    cur_end = float(segments[hi]["end"])

    if (cur_end - cur_start) < min_duration:
        target_duration = min(max_duration, max(min_duration, 25.0))
        # Forward-biased expansion (2 forward steps per 1 backward step) to keep setup + payoff.
        step_pattern = (1, 1, -1)
        step_idx = 0
        while (cur_end - cur_start) < target_duration:
            progressed = False
            for offset in range(len(step_pattern)):
                direction = step_pattern[(step_idx + offset) % len(step_pattern)]
                if direction > 0 and hi + 1 < len(segments):
                    cand_end = float(segments[hi + 1]["end"])
                    if (cand_end - cur_start) <= max_duration or (cur_end - cur_start) < min_duration:
                        hi += 1
                        cur_end = cand_end
                        step_idx = (step_idx + offset + 1) % len(step_pattern)
                        progressed = True
                        break
                elif direction < 0 and lo - 1 >= 0:
                    cand_start = float(segments[lo - 1]["start"])
                    if (cur_end - cand_start) <= max_duration or (cur_end - cur_start) < min_duration:
                        lo -= 1
                        cur_start = cand_start
                        step_idx = (step_idx + offset + 1) % len(step_pattern)
                        progressed = True
                        break
            if not progressed:
                break

    if (cur_end - cur_start) > max_duration:
        while hi > lo and (float(segments[hi]["end"]) - cur_start) > max_duration:
            hi -= 1
        cur_end = float(segments[hi]["end"])
        if (cur_end - cur_start) > max_duration:
            cur_end = cur_start + max_duration

    return round(cur_start, 2), round(cur_end, 2), True


def _build_fallback_windows(
    segments: list[dict[str, Any]],
    needed: int,
    existing: list[dict[str, Any]],
    min_duration: float,
    max_duration: float,
    min_score: int,
    overlap_threshold: float,
) -> list[dict[str, Any]]:
    """Build evenly spaced segment-aligned fallback windows when LLM returns too few cuts."""
    if needed <= 0 or not segments:
        return []

    t_min = float(segments[0]["start"])
    t_max = max(float(s["end"]) for s in segments)
    total_span = max(0.0, t_max - t_min)
    if total_span <= 0.0:
        return []

    target_dur = min(max_duration, max(min_duration, 30.0))
    total_slots = max(needed + len(existing), needed)
    slot_span = total_span / max(1, total_slots)

    fallback_cuts: list[dict[str, Any]] = []
    combined = list(existing)

    for slot in range(total_slots):
        if len(fallback_cuts) >= needed:
            break
        center = t_min + (slot + 0.5) * slot_span
        raw_start = max(t_min, center - target_dur / 2.0)
        raw_end = min(t_max, raw_start + target_dur)
        norm_start, norm_end, _ = _normalize_cut_to_segments(
            raw_start, raw_end, segments, min_duration=min_duration, max_duration=max_duration
        )
        dur = round(norm_end - norm_start, 2)
        if dur <= 0.0:
            continue

        candidate = {
            "start": norm_start,
            "end": norm_end,
            "duration": dur,
            "label": "highlight",
            "score": min_score,
            "title": f"Highlight {_format_mmss(norm_start)}–{_format_mmss(norm_end)}",
            "reason": "Auto-selected fallback window so preselected media always has cuts to review.",
        }
        if not _is_overlapping(candidate, combined, overlap_threshold):
            fallback_cuts.append(candidate)
            combined.append(candidate)

    return fallback_cuts


def merge_and_filter_cuts(
    cuts: list[dict[str, Any]],
    min_duration: float = 15.0,
    max_duration: float = 90.0,
    min_score: int = 6,
    overlap_threshold: float = 0.5,
    segments: list[dict[str, Any]] | None = None,
    min_cuts: int = 0,
) -> list[dict[str, Any]]:
    transcript_span = (
        max(float(s["end"]) for s in segments) - float(segments[0]["start"])
        if segments
        else None
    )
    effective_min_duration = (
        min(min_duration, transcript_span)
        if transcript_span is not None and transcript_span > 0
        else min_duration
    )

    normalized: list[dict[str, Any]] = []
    for c in cuts:
        try:
            start = round(float(c["start"]), 2)
            end = round(float(c["end"]), 2)
            score = int(c.get("score", 0))
        except (KeyError, TypeError, ValueError):
            continue

        if end <= start:
            continue

        adjusted = False
        if segments:
            start, end, adjusted = _normalize_cut_to_segments(
                start,
                end,
                segments,
                min_duration=effective_min_duration,
                max_duration=max_duration,
            )

        duration = round(end - start, 2)
        if duration < effective_min_duration or duration > max_duration:
            continue

        reason = str(c.get("reason", "")).strip()
        if adjusted and "expanded to full segment context" not in reason.lower():
            suffix = "Expanded to full segment context."
            reason = f"{reason} ({suffix})" if reason else suffix

        normalized.append(
            {
                "start": start,
                "end": end,
                "duration": duration,
                "label": str(c.get("label", "highlight")),
                "score": score,
                "title": str(c.get("title", "Untitled clip")).strip() or "Untitled clip",
                "reason": reason,
            }
        )

    # Tier 1: Strict score filter
    strict_candidates = [c for c in normalized if c["score"] >= min_score]
    strict_candidates.sort(key=lambda x: (-x["score"], x["start"]))

    selected: list[dict[str, Any]] = []
    for candidate in strict_candidates:
        if not _is_overlapping(candidate, selected, overlap_threshold):
            selected.append(candidate)

    # Tier 2: Progressive score relaxation when preselected media needs at least min_cuts
    if min_cuts > 0 and len(selected) < min_cuts:
        relaxed_candidates = [c for c in normalized if c["score"] < min_score]
        relaxed_candidates.sort(key=lambda x: (-x["score"], x["start"]))
        for candidate in relaxed_candidates:
            if len(selected) >= min_cuts:
                break
            if not _is_overlapping(candidate, selected, overlap_threshold):
                promoted = dict(candidate)
                note = "Selected via minimum-cuts fallback."
                promoted["reason"] = (
                    f"{promoted['reason']} ({note})" if promoted["reason"] else note
                )
                selected.append(promoted)

    # Tier 3: Deterministic segment-aligned windows if LLM returned too few/zero candidates
    if min_cuts > 0 and len(selected) < min_cuts and segments:
        selected.extend(
            _build_fallback_windows(
                segments=segments,
                needed=min_cuts - len(selected),
                existing=selected,
                min_duration=effective_min_duration,
                max_duration=max_duration,
                min_score=min_score,
                overlap_threshold=overlap_threshold,
            )
        )

    selected.sort(key=lambda x: x["start"])
    return selected


def build_curated_cuts_template(cuts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": idx,
            **cut,
            "approved": True if cut.get("approved") is None else bool(cut.get("approved")),
            "adjusted_start": round(float(cut.get("adjusted_start", cut["start"])), 2),
            "adjusted_end": round(float(cut.get("adjusted_end", cut["end"])), 2),
            "notes": str(cut.get("notes", "")),
        }
        for idx, cut in enumerate(cuts, start=1)
    ]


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
    min_cuts: int = DEFAULT_MIN_CUTS,
    force: bool = False,
    on_progress: Callable[[float, str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    llm_caller: Callable[..., list[dict[str, Any]]] | None = None,
) -> tuple[Path, list[dict[str, Any]]]:
    if should_cancel and should_cancel():
        raise JobCancelledError("Job cancelled before analysis")

    cuts_path = output_dir / "cuts.json"
    if not force and cuts_path.exists():
        cached = json.loads(cuts_path.read_text(encoding="utf-8"))
        if cached or min_cuts <= 0:
            if on_progress:
                on_progress(100.0, f"Loaded cached candidate cuts ({len(cached)} cuts)")
            return cuts_path, cached

    chunks = chunk_segments(
        segments, window_seconds=window_seconds, overlap_seconds=overlap_seconds
    )
    raw_cuts: list[dict[str, Any]] = []
    total_chunks = len(chunks)

    for idx, chunk in enumerate(chunks, start=1):
        if should_cancel and should_cancel():
            raise JobCancelledError("Job cancelled during LLM analysis")

        start_pct = round(((idx - 1) / max(1, total_chunks)) * 100.0, 1)
        msg = f"Analyzing chunk {idx}/{total_chunks} with '{model}'..."
        print(msg)
        if on_progress:
            on_progress(start_pct, msg)

        chunk_text = format_chunk_for_prompt(chunk)
        if chunk_text:
            if llm_caller is not None:
                raw_cuts.extend(
                    llm_caller(chunk_text, model=model, ollama_host=ollama_host)
                )
            else:
                raw_cuts.extend(
                    call_ollama_for_cuts(
                        chunk_text,
                        model=model,
                        ollama_host=ollama_host,
                        min_duration=min_duration,
                        max_duration=max_duration,
                    )
                )

        end_pct = round((idx / max(1, total_chunks)) * 95.0, 1)
        if on_progress:
            on_progress(end_pct, f"Completed chunk {idx}/{total_chunks}")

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
        segments=segments,
        min_cuts=min_cuts,
    )

    cuts_path.write_text(
        json.dumps(final_cuts, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    feedback_path = output_dir / "feedback.json"
    if force or not feedback_path.exists():
        feedback_path.write_text(
            json.dumps(build_curated_cuts_template(final_cuts), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    if on_progress:
        on_progress(100.0, f"Analysis found {len(final_cuts)} candidate cut(s)")

    return cuts_path, final_cuts
