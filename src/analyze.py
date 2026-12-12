from __future__ import annotations

from collections.abc import Callable
import json
import os
from pathlib import Path
from typing import Any, Literal

from src.cancellation import JobCancelledError
from src.llm_provider import (
    DEFAULT_OLLAMA_HOST,
    DEFAULT_OLLAMA_MODEL,
    LLMProvider,
    LLMProviderName,
    create_llm_provider,
)
from src.profiles import load_editorial_profile

DEFAULT_MODEL = DEFAULT_OLLAMA_MODEL

CutFormat = Literal["video_cut", "short"]
OutputMode = Literal["video_cut", "short", "both"]
FramingMode = Literal["center_crop", "blur_background"]

DEFAULT_VIDEO_CUT_MIN_DURATION = 300.0   # 5 min
DEFAULT_VIDEO_CUT_MAX_DURATION = 1500.0  # 25 min
DEFAULT_SHORT_MIN_DURATION = 30.0        # 30 s
DEFAULT_SHORT_MAX_DURATION = 179.0       # 2m59s (YouTube Shorts cap)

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
                    "youtube_title": {"type": "string"},
                    "hook": {"type": "string"},
                    "description": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": [
                    "start",
                    "end",
                    "label",
                    "score",
                    "title",
                    "youtube_title",
                    "hook",
                    "description",
                    "reason",
                ],
            },
        }
    },
    "required": ["cuts"],
}

CHAPTERS_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "chapters": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start": {"type": "number"},
                    "end": {"type": "number"},
                    "topic": {"type": "string"},
                    "energy_score": {"type": "integer", "minimum": 1, "maximum": 10},
                    "summary": {"type": "string"},
                },
                "required": ["start", "end", "topic", "energy_score", "summary"],
            },
        }
    },
    "required": ["chapters"],
}

SYSTEM_PROMPT = (
    "You are an expert podcast and YouTube clip editor. Given a timestamped transcript chunk, "
    "find the 1 to 3 best standalone moments suitable for YouTube Shorts or clips "
    "(funny, insightful, strong opinion, or engaging story). "
    "Each clip should span multiple consecutive segments with a clear start and end. "
    "Use exact start and end times in seconds from the transcript timestamps. "
    "Write 'title', 'youtube_title', 'hook', 'description', and 'reason' in the same language as the transcript. "
    "Return ONLY valid JSON matching the requested schema."
)


def _compose_system_prompt(base_prompt: str, editorial_profile_text: str | None) -> str:
    if not editorial_profile_text or not editorial_profile_text.strip():
        return base_prompt
    return (
        f"{base_prompt}\n\n"
        "=== EDITORIAL PROFILE & CHANNEL GUIDELINES ===\n"
        f"{editorial_profile_text.strip()}\n"
        "=== END EDITORIAL PROFILE ==="
    )


def _short_system_prompt(
    min_duration: float,
    max_duration: float,
    editorial_profile_text: str | None,
) -> str:
    base = (
        "You are an expert YouTube Shorts editor for Brazilian podcasts and comedy channels. "
        f"Find the 1 to 3 strongest standalone Shorts between {int(min_duration)}s and {int(max_duration)}s. "
        "Start right on a compelling hook (first 3 seconds), keep the full build-up and punchline/reaction, "
        "and never cut mid-sentence. Use exact start and end timestamps in seconds from the transcript. "
        "Provide a punchy 'youtube_title' (YouTube Shorts BR style), a 'hook' describing the opening pull, "
        "a concise 'description' ready for publishing, and a 'reason' in the same language as the transcript. "
        "Return ONLY valid JSON matching the requested schema."
    )
    return _compose_system_prompt(base, editorial_profile_text)


def _chapter_map_system_prompt(editorial_profile_text: str | None) -> str:
    base = (
        "You are a senior podcast producer mapping the thematic chapters of a long-form episode. "
        "Identify every distinct topic, story arc, or comedic bit in this transcript block with exact "
        "start and end timestamps in seconds, a concise topic title, an energy/entertainment score (1-10), "
        "and a 1-2 sentence summary in the same language as the transcript. "
        "Return ONLY valid JSON matching the requested schema."
    )
    return _compose_system_prompt(base, editorial_profile_text)


def _video_cut_system_prompt(
    min_duration: float,
    max_duration: float,
    target_count_hint: str,
    editorial_profile_text: str | None,
) -> str:
    min_m = round(min_duration / 60.0, 1)
    max_m = round(max_duration / 60.0, 1)
    base = (
        "You are a senior YouTube cuts-channel producer (canal de cortes). "
        f"Select {target_count_hint} standalone long-form Video Cuts between {int(min_duration)}s ({min_m} min) "
        f"and {int(max_duration)}s ({max_m} min). Each cut MUST cover a complete topic or story arc "
        "with a clear beginning, entertaining progression, and natural ending — never abruptly mid-thought. "
        "Use exact start and end timestamps in seconds. "
        "Write an engaging, natural 'youtube_title' in the transcript's language, a compelling 'hook', "
        "a ready-to-publish 'description', and an editorial 'reason'. "
        "Return ONLY valid JSON matching the requested schema."
    )
    return _compose_system_prompt(base, editorial_profile_text)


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


def slice_transcript_segments(
    segments: list[dict[str, Any]],
    window_start: float,
    window_end: float,
) -> list[dict[str, Any]]:
    """Return transcript segments overlapping [window_start, window_end]."""
    return [
        seg
        for seg in segments
        if float(seg.get("end", 0.0)) > window_start and float(seg.get("start", 0.0)) < window_end
    ]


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
    provider = create_llm_provider(
        "ollama",
        model=model,
        ollama_host=ollama_host,
        timeout_seconds=timeout_seconds,
    )
    parsed = provider.generate_json(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=(
            "Analyze this podcast transcript chunk and return the best clip timestamps:\n\n"
            f"{chunk_text}"
        ),
        schema=CUTS_JSON_SCHEMA,
    )
    cuts = parsed.get("cuts", [])
    return cuts if isinstance(cuts, list) else []


def _effective_video_cut_bounds(
    total_duration: float,
    min_duration: float,
    max_duration: float,
) -> tuple[float, float, str, bool]:
    """Adapt long-form duration bounds when the input recording is itself short (<= 15 min)."""
    if total_duration <= 900.0 and total_duration > 0 and min_duration > total_duration * 0.35:
        eff_min = round(max(60.0, min(min_duration, total_duration * 0.2)), 1)
        eff_max = round(max(eff_min + 30.0, min(max_duration, total_duration * 0.65)), 1)
        return eff_min, eff_max, "2 to 3", True
    target_hint = "6 to 8" if total_duration >= 2400.0 else "3 to 5"
    return min_duration, max_duration, target_hint, False


def merge_and_filter_cuts(
    cuts: list[dict[str, Any]],
    min_duration: float = 15.0,
    max_duration: float = 90.0,
    min_score: int = 6,
    overlap_threshold: float = 0.5,
    default_cut_format: CutFormat = "short",
    default_framing_mode: FramingMode | None = None,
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

        cut_format: CutFormat = (
            "video_cut" if c.get("cut_format") == "video_cut" else (
                "short" if c.get("cut_format") == "short" else default_cut_format
            )
        )
        title = str(c.get("title", "Untitled clip")).strip() or "Untitled clip"
        youtube_title = str(c.get("youtube_title") or title).strip() or title
        hook = str(c.get("hook", "")).strip()
        description = str(c.get("description", "")).strip()
        framing = c.get("framing_mode") or (default_framing_mode if cut_format == "short" else None)

        entry: dict[str, Any] = {
            "start": start,
            "end": end,
            "duration": round(duration, 2),
            "label": str(c.get("label", "highlight")),
            "score": score,
            "title": title,
            "youtube_title": youtube_title,
            "hook": hook,
            "description": description,
            "reason": str(c.get("reason", "")).strip(),
            "cut_format": cut_format,
        }
        if framing:
            entry["framing_mode"] = str(framing)
        valid.append(entry)

    valid.sort(key=lambda x: (-x["score"], x["start"]))

    selected: list[dict[str, Any]] = []
    for candidate in valid:
        is_duplicate = False
        for kept in selected:
            if candidate["cut_format"] != kept["cut_format"]:
                continue
            inter_start = max(candidate["start"], kept["start"])
            inter_end = min(candidate["end"], kept["end"])
            overlap = max(0.0, inter_end - inter_start)
            shorter = min(candidate["duration"], kept["duration"])
            if shorter > 0 and (overlap / shorter) >= overlap_threshold:
                is_duplicate = True
                break
        if not is_duplicate:
            selected.append(candidate)

    selected.sort(key=lambda x: (x["start"], 0 if x["cut_format"] == "video_cut" else 1))
    return selected


def build_curated_cuts_template(cuts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for idx, cut in enumerate(cuts, start=1):
        title = str(cut.get("title", "Untitled clip")).strip() or "Untitled clip"
        cut_format = "video_cut" if cut.get("cut_format") == "video_cut" else "short"
        item: dict[str, Any] = {
            "id": idx,
            **cut,
            "title": title,
            "youtube_title": str(cut.get("youtube_title") or title).strip() or title,
            "hook": str(cut.get("hook", "")).strip(),
            "description": str(cut.get("description", "")).strip(),
            "cut_format": cut_format,
            "approved": True if cut.get("approved") is None else bool(cut.get("approved")),
            "adjusted_start": round(float(cut.get("adjusted_start", cut["start"])), 2),
            "adjusted_end": round(float(cut.get("adjusted_end", cut["end"])), 2),
            "notes": str(cut.get("notes", "")),
        }
        if cut_format == "short" and not item.get("framing_mode"):
            item["framing_mode"] = "center_crop"
        result.append(item)
    return result


def _run_short_analysis(
    segments: list[dict[str, Any]],
    *,
    provider: LLMProvider | None,
    legacy_caller: Callable[..., list[dict[str, Any]]] | None,
    model: str,
    ollama_host: str,
    window_seconds: float,
    overlap_seconds: float,
    min_duration: float,
    max_duration: float,
    min_score: int,
    framing_mode: FramingMode,
    editorial_profile_text: str | None,
    progress_offset: float,
    progress_span: float,
    on_progress: Callable[[float, str], None] | None,
    should_cancel: Callable[[], bool] | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    chunks = chunk_segments(segments, window_seconds=window_seconds, overlap_seconds=overlap_seconds)
    raw_cuts: list[dict[str, Any]] = []
    total_chunks = max(1, len(chunks))
    system_prompt = _short_system_prompt(min_duration, max_duration, editorial_profile_text)

    for idx, chunk in enumerate(chunks, start=1):
        if should_cancel and should_cancel():
            raise JobCancelledError("Job cancelled during Shorts analysis")

        start_pct = round(progress_offset + ((idx - 1) / total_chunks) * progress_span, 1)
        msg = f"[Shorts] Analyzing chunk {idx}/{len(chunks)} with '{model}'..."
        print(msg)
        if on_progress:
            on_progress(start_pct, msg)

        chunk_text = format_chunk_for_prompt(chunk)
        if chunk_text:
            if legacy_caller is not None:
                found = legacy_caller(chunk_text, model=model, ollama_host=ollama_host)
            else:
                assert provider is not None
                resp = provider.generate_json(
                    system_prompt=system_prompt,
                    user_prompt=(
                        f"Find the best YouTube Shorts ({int(min_duration)}s-{int(max_duration)}s) "
                        f"in this transcript chunk:\n\n{chunk_text}"
                    ),
                    schema=CUTS_JSON_SCHEMA,
                )
                found = resp.get("cuts", []) if isinstance(resp, dict) else []
            for item in found if isinstance(found, list) else []:
                if isinstance(item, dict):
                    raw_cuts.append({**item, "cut_format": "short", "framing_mode": framing_mode})

        end_pct = round(progress_offset + (idx / total_chunks) * progress_span, 1)
        if on_progress:
            on_progress(end_pct, f"[Shorts] Completed chunk {idx}/{len(chunks)}")

    filtered = merge_and_filter_cuts(
        raw_cuts,
        min_duration=min_duration,
        max_duration=max_duration,
        min_score=min_score,
        default_cut_format="short",
        default_framing_mode=framing_mode,
    )
    return raw_cuts, filtered


def _run_video_cut_analysis(
    segments: list[dict[str, Any]],
    *,
    provider: LLMProvider,
    model: str,
    min_duration: float,
    max_duration: float,
    min_score: int,
    editorial_profile_text: str | None,
    progress_offset: float,
    progress_span: float,
    on_progress: Callable[[float, str], None] | None,
    should_cancel: Callable[[], bool] | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not segments:
        return [], []

    total_duration = max(0.0, max(float(s["end"]) for s in segments) - float(segments[0]["start"]))
    eff_min, eff_max, target_hint, adapted = _effective_video_cut_bounds(
        total_duration, min_duration, max_duration
    )
    if adapted and on_progress:
        on_progress(
            round(progress_offset, 1),
            f"[Video Cut] Adaptive mode enabled ({int(eff_min)}s-{int(eff_max)}s for {int(total_duration)}s source)",
        )

    system_prompt = _video_cut_system_prompt(eff_min, eff_max, target_hint, editorial_profile_text)
    raw_cuts: list[dict[str, Any]] = []

    if provider.supports_full_transcript or total_duration <= 900.0:
        if should_cancel and should_cancel():
            raise JobCancelledError("Job cancelled during Video Cut analysis")
        if on_progress:
            on_progress(
                round(progress_offset + progress_span * 0.2, 1),
                f"[Video Cut] Analyzing full transcript with '{model}'...",
            )
        full_text = format_chunk_for_prompt(segments)
        resp = provider.generate_json(
            system_prompt=system_prompt,
            user_prompt=(
                f"Analyze this full timestamped transcript (total {int(total_duration)}s) and select "
                f"{target_hint} complete Video Cuts between {int(eff_min)}s and {int(eff_max)}s:\n\n{full_text}"
            ),
            schema=CUTS_JSON_SCHEMA,
        )
        found = resp.get("cuts", []) if isinstance(resp, dict) else []
        for item in found if isinstance(found, list) else []:
            if isinstance(item, dict):
                raw_cuts.append({**item, "cut_format": "video_cut"})
    else:
        # Two-pass chapter mapping for long episodes on local context-limited models
        chapter_chunks = chunk_segments(segments, window_seconds=1200.0, overlap_seconds=120.0)
        chapters: list[dict[str, Any]] = []
        chapter_prompt = _chapter_map_system_prompt(editorial_profile_text)
        total_blocks = max(1, len(chapter_chunks))

        for idx, block in enumerate(chapter_chunks, start=1):
            if should_cancel and should_cancel():
                raise JobCancelledError("Job cancelled during chapter mapping")
            pct = round(progress_offset + ((idx - 1) / total_blocks) * (progress_span * 0.65), 1)
            if on_progress:
                on_progress(pct, f"[Video Cut] Mapping chapters block {idx}/{len(chapter_chunks)} with '{model}'...")
            block_text = format_chunk_for_prompt(block)
            if not block_text:
                continue
            resp = provider.generate_json(
                system_prompt=chapter_prompt,
                user_prompt=(
                    "Map the main topics, stories, and funny arcs in this transcript block:\n\n"
                    f"{block_text}"
                ),
                schema=CHAPTERS_JSON_SCHEMA,
            )
            block_chapters = resp.get("chapters", []) if isinstance(resp, dict) else []
            for ch in block_chapters if isinstance(block_chapters, list) else []:
                if isinstance(ch, dict):
                    chapters.append(ch)

        if should_cancel and should_cancel():
            raise JobCancelledError("Job cancelled before Video Cut selection")
        if on_progress:
            on_progress(
                round(progress_offset + progress_span * 0.75, 1),
                f"[Video Cut] Selecting {target_hint} best long-form cuts from {len(chapters)} chapters...",
            )
        chapters_json = json.dumps(chapters, indent=2, ensure_ascii=False)
        resp = provider.generate_json(
            system_prompt=system_prompt,
            user_prompt=(
                f"Episode duration: {int(total_duration)}s.\n"
                f"Select {target_hint} best standalone Video Cuts ({int(eff_min)}s-{int(eff_max)}s) "
                f"from this mapped chapter list (merge adjacent related chapters when needed):\n\n"
                f"{chapters_json}"
            ),
            schema=CUTS_JSON_SCHEMA,
        )
        found = resp.get("cuts", []) if isinstance(resp, dict) else []
        for item in found if isinstance(found, list) else []:
            if isinstance(item, dict):
                raw_cuts.append({**item, "cut_format": "video_cut"})

    if on_progress:
        on_progress(round(progress_offset + progress_span, 1), "[Video Cut] Analysis complete")

    filtered = merge_and_filter_cuts(
        raw_cuts,
        min_duration=eff_min,
        max_duration=eff_max,
        min_score=min_score,
        default_cut_format="video_cut",
    )
    return raw_cuts, filtered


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
    output_mode: OutputMode = "short",
    video_cut_min_duration: float = DEFAULT_VIDEO_CUT_MIN_DURATION,
    video_cut_max_duration: float = DEFAULT_VIDEO_CUT_MAX_DURATION,
    short_min_duration: float | None = None,
    short_max_duration: float | None = None,
    framing_mode: FramingMode = "center_crop",
    llm_provider_name: LLMProviderName = "ollama",
    gemini_api_key: str | None = None,
    openrouter_api_key: str | None = None,
    editorial_profile: str | None = None,
    editorial_profile_text: str | None = None,
    on_progress: Callable[[float, str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    llm_caller: Callable[..., list[dict[str, Any]]] | None = None,
    llm_provider: LLMProvider | None = None,
) -> tuple[Path, list[dict[str, Any]]]:
    if should_cancel and should_cancel():
        raise JobCancelledError("Job cancelled before analysis")

    cuts_path = output_dir / "cuts.json"
    if not force and cuts_path.exists():
        cached = json.loads(cuts_path.read_text(encoding="utf-8"))
        if on_progress:
            on_progress(100.0, f"Loaded cached candidate cuts ({len(cached)} cuts)")
        return cuts_path, cached

    profile_text = editorial_profile_text
    if profile_text is None and editorial_profile:
        try:
            profile_text = load_editorial_profile(editorial_profile).content
        except (FileNotFoundError, ValueError):
            profile_text = None

    resolved_short_min = short_min_duration if short_min_duration is not None else min_duration
    resolved_short_max = short_max_duration if short_max_duration is not None else max_duration

    provider: LLMProvider | None = llm_provider
    if provider is None and llm_caller is None:
        provider = create_llm_provider(
            llm_provider_name,
            model=model,
            ollama_host=ollama_host,
            gemini_api_key=gemini_api_key,
            openrouter_api_key=openrouter_api_key,
        )

    all_raw: list[dict[str, Any]] = []
    all_final: list[dict[str, Any]] = []

    if output_mode == "video_cut":
        assert provider is not None
        raw_vc, final_vc = _run_video_cut_analysis(
            segments,
            provider=provider,
            model=model,
            min_duration=video_cut_min_duration,
            max_duration=video_cut_max_duration,
            min_score=min_score,
            editorial_profile_text=profile_text,
            progress_offset=0.0,
            progress_span=95.0,
            on_progress=on_progress,
            should_cancel=should_cancel,
        )
        all_raw.extend(raw_vc)
        all_final.extend(final_vc)
    elif output_mode == "both":
        assert provider is not None
        raw_vc, final_vc = _run_video_cut_analysis(
            segments,
            provider=provider,
            model=model,
            min_duration=video_cut_min_duration,
            max_duration=video_cut_max_duration,
            min_score=min_score,
            editorial_profile_text=profile_text,
            progress_offset=0.0,
            progress_span=48.0,
            on_progress=on_progress,
            should_cancel=should_cancel,
        )
        raw_sh, final_sh = _run_short_analysis(
            segments,
            provider=provider,
            legacy_caller=None,
            model=model,
            ollama_host=ollama_host,
            window_seconds=window_seconds,
            overlap_seconds=overlap_seconds,
            min_duration=resolved_short_min,
            max_duration=resolved_short_max,
            min_score=min_score,
            framing_mode=framing_mode,
            editorial_profile_text=profile_text,
            progress_offset=48.0,
            progress_span=47.0,
            on_progress=on_progress,
            should_cancel=should_cancel,
        )
        all_raw.extend(raw_vc)
        all_raw.extend(raw_sh)
        all_final.extend(final_vc)
        all_final.extend(final_sh)
        all_final.sort(key=lambda x: (x["start"], 0 if x["cut_format"] == "video_cut" else 1))
    else:
        raw_sh, final_sh = _run_short_analysis(
            segments,
            provider=provider,
            legacy_caller=llm_caller,
            model=model,
            ollama_host=ollama_host,
            window_seconds=window_seconds,
            overlap_seconds=overlap_seconds,
            min_duration=resolved_short_min,
            max_duration=resolved_short_max,
            min_score=min_score,
            framing_mode=framing_mode,
            editorial_profile_text=profile_text,
            progress_offset=0.0,
            progress_span=95.0,
            on_progress=on_progress,
            should_cancel=should_cancel,
        )
        all_raw.extend(raw_sh)
        all_final.extend(final_sh)

    output_dir.mkdir(parents=True, exist_ok=True)
    raw_cuts_path = output_dir / "raw_cuts.json"
    raw_cuts_path.write_text(
        json.dumps(all_raw, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    cuts_path.write_text(
        json.dumps(all_final, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    feedback_path = output_dir / "feedback.json"
    if force or not feedback_path.exists():
        feedback_path.write_text(
            json.dumps(build_curated_cuts_template(all_final), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    if on_progress:
        on_progress(100.0, f"Analysis found {len(all_final)} candidate cut(s)")

    return cuts_path, all_final
