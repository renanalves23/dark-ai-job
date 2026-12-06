# 01: Deep Pipeline Engine, Shifted Subtitles, and Review Mode Core

**What to build:** Unify **Job** execution behind one deep pipeline engine shared by CLI and Web callers, supporting real stage/item progress callbacks, cooperative cancellation, in-memory speech model caching, **Auto-Cut Mode** and **Review Mode** curation (`awaiting_review` and resuming from **Curated Cuts**), and accurate clip-relative subtitle shifting when burning subtitles into **Rendered Clips**. Keep the CLI working seamlessly as a thin adapter over this engine.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Running a **Job** in **Auto-Cut Mode** executes `ingest`, `transcribe`, `analyze`, and `cut` over `audios/{in,out}` and `videos/{in,out}`, automatically pairing matching **Source Media** video by stem and emitting monotonic stage progress events.
- [ ] Running a **Job** in **Review Mode** halts cleanly at `awaiting_review` after `analyze`, persists initial **Curated Cuts**, and later resumes `cut` using approved and timestamp/title-adjusted **Curated Cuts**.
- [ ] Burning subtitles generates a clip-scoped `.srt` whose cue timestamps are shifted relative to each clip's padded start offset rather than episode zero.
- [ ] Triggering cancellation halts execution cooperatively between segments/chunks/clips without corrupting cached workspace files.
- [ ] Existing CLI flags (`--from-stage`, `--force`, `--burn-subs`, duration/score filters) continue to work through the unified engine.
