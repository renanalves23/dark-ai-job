Status: ready-for-agent

# Unified Pipeline Engine & Neural Dashboard v2

## Problem Statement

Podcast and video creators using Cuts Maker AI currently face a split, broken system: the CLI works on local workspace folders (`audios/in` and `videos/in`), while the previously generated Web Dashboard cannot actually start, pause, cancel, upload, preview, or download anything because its WebSocket event names, payload schemas, file handling, and progress reporting were fabricated or mismatched. In addition, burning subtitles into exported video clips desynchronizes timestamps because subtitle times are not shifted relative to each clip's start offset, and creators have no way in the UI to curate proposed cuts before spending CPU time encoding video clips.

## Solution

Unify both CLI and Web execution behind a single deep pipeline engine over the canonical media workspace (`audios/{in,out}` and `videos/{in,out}`), expose a typed HTTP REST + Server-Sent Events interface for job orchestration, media upload/selection, human curation, and HTTP Range media playback, and migrate the Dashboard to strict TypeScript with real telemetry, **Auto-Cut Mode**, **Review Mode**, and working clip playback/download.

## User Stories

1. As a creator, I want to select existing **Source Media** already placed in the local audio or video workspace folders from the Dashboard, so that I do not duplicate multi-gigabyte recordings on disk.
2. As a creator, I want to upload new audio or video **Source Media** from my browser directly into the canonical workspace folders with upload progress, so that I can start a **Job** from any file on my machine.
3. As a creator, I want an audio recording to automatically pair with its matching video recording of the same base name when cutting, so that audio-first transcription still produces video **Rendered Clips**.
4. As a creator, I want to configure transcription model, LLM model, duration bounds, minimum score, padding, subtitle burning, force re-run, starting **Stage**, and execution mode (**Auto-Cut Mode** vs **Review Mode**), so that I have full control over highlight extraction.
5. As a creator, I want to watch real-time **Stage** progress, segment/chunk telemetry, elapsed timing, and structured logs over a resilient live stream, so that I know the true progress of long transcriptions and LLM analyses.
6. As a creator, I want to run a **Job** in **Review Mode** so that execution pauses at `awaiting_review` after the `analyze` **Stage**, letting me inspect **Candidate Cuts** before video encoding starts.
7. As a creator, I want to preview **Source Media** around a **Candidate Cut**, edit its title and start/end timestamps, toggle approval, and trigger the `cut` **Stage** for my **Curated Cuts**, so that only high-value, well-timed moments are rendered.
8. As a creator, I want to run a **Job** in **Auto-Cut Mode**, so that all four **Stages** execute end-to-end unattended when I do not need manual review.
9. As a creator, I want burned-in subtitles on **Rendered Clips** to match the spoken words at the exact millisecond of each clip, so that exported clips have accurate captions instead of subtitles from the start of the episode.
10. As a creator, I want to cancel an active or queued **Job** cleanly, including terminating any active media cutting subprocess and halting between segments or analysis chunks, so that my machine resources are freed immediately.
11. As a creator, I want to play **Rendered Clips** inline inside the Dashboard with scrubbing support and download them with one click, so that I can verify and publish clips immediately.
12. As a creator, I want existing **Jobs**, **Candidate Cuts**, **Curated Cuts**, and **Rendered Clips** on disk to remain visible after refreshing the browser or restarting the server, so that I never lose completed work.
13. As a CLI user, I want the command-line interface to keep working with the exact same workspace conventions, caching rules, and flags while benefiting from subtitle-burn fixes and shared engine improvements, so that scripted workflows remain intact.

## Implementation Decisions

- **Single Deep Pipeline Engine**: Both the CLI adapter and the Web adapter invoke one shared engine module that owns **Stage** sequencing, cache reuse, audio-to-video pairing, **Curated Cut** persistence, cooperative cancellation, and progress reporting callbacks.
- **Whisper Model Caching**: The transcription adapter caches loaded speech-to-text model instances in memory keyed by model identifier, device, and compute type so consecutive **Jobs** do not reload hundreds of megabytes from disk.
- **Shifted Subtitle Burning**: Before burning subtitles into a **Rendered Clip**, the media cutting module slices overlapping **Transcript Segments** (or subtitle cues), clamps and shifts their timestamps by subtracting the padded clip start offset, writes a clip-scoped `.srt` file, and burns that shifted subtitle file into the video stream.
- **Sequential Job Queue with Disk Hydration**: Heavy local inference **Jobs** run one at a time through a managed worker queue while additional submitted **Jobs** wait in `queued` state. On startup and on query, the job store hydrates historical **Jobs** from existing workspace artifacts on disk (`transcript.json`, `cuts.json`, `feedback.json`, and rendered clip metadata).
- **Typed REST + SSE Web Adapter**: Commands use JSON/multipart HTTP endpoints validated by schemas (`GET /api/health`, `GET /api/media`, `POST /api/media/upload`, `GET /api/jobs`, `POST /api/jobs`, `GET /api/jobs/{job_id}`, `POST /api/jobs/{job_id}/review`, `POST /api/jobs/{job_id}/cancel`, `GET /api/jobs/{job_id}/events` SSE, and HTTP Range media endpoints for **Source Media** and **Rendered Clips**).
- **Strict TypeScript Frontend**: The React Dashboard uses strict TypeScript contracts aligned with the HTTP and SSE payloads, static Tailwind style lookup maps (no dynamic class interpolation), real upload progress via `XMLHttpRequest` / fetch, native `EventSource` telemetry subscription, an interactive **Review Mode** curation panel, and HTML5 `<video>` / `<audio>` preview + file download.
- **Unified Workspace & Runner**: Canonical workspace directories are `audios/in`, `audios/out`, `videos/in`, and `videos/out`. The unified runner always invokes the project virtual environment interpreter and supports `dev`, `prod`, `backend-only`, and `frontend-only` modes cleanly.

## Testing Decisions

- **Test external behavior at seams**: Tests exercise public module interfaces rather than internal helpers, verifying observable outputs, emitted events, HTTP status codes, and generated artifacts in temporary workspace directories.
- **Seam 1 — Pipeline Engine**: Tested directly by injecting lightweight fake transcription, analysis, and cutting adapters to verify **Auto-Cut Mode**, **Review Mode** (`awaiting_review` -> resume with **Curated Cuts**), cache reuse, `--from-stage`, audio-to-video pairing, cooperative cancellation, and real progress emission.
- **Seam 2 — Subtitle Time-Shifting & Cutter**: Tested at the cutter/subtitle interface to verify that clip-scoped `.srt` cues are filtered to the clip window and shifted by the padded start timestamp, and that FFmpeg invocations receive the shifted subtitle file.
- **Seam 3 — HTTP API & SSE Stream**: Tested end-to-end through FastAPI's HTTP test client over temporary workspace folders, covering media listing, multipart upload, **Job** creation, SSE event streaming, **Review Mode** approval/adjustment, cancellation, disk hydration across restarts, and clip download/streaming.
- **Prior Art**: Extends the existing `unittest` suite (`TestCutsMakerPipeline`) using `tempfile.TemporaryDirectory()` for isolated filesystem verification.

## Out of Scope

- Multi-user authentication, cloud object storage, or distributed multi-node worker clusters.
- Automatic 9:16 face-tracking vertical video reframing.
- Speaker diarization.

## Further Notes

- Follow all terminology in `GLOSSARY.md` and architectural constraints in `docs/adr/`.
