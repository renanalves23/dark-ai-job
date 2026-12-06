# 04: Interactive Cut Curation Studio and Real Clip Player/Downloader

**What to build:** Complete the creator workflow in the TypeScript Dashboard with an interactive **Review Mode** curation studio (previewing **Source Media** at each **Candidate Cut**, toggling approval, editing title and start/end bounds, and triggering **Rendered Clip** generation) and a functional **Rendered Clip** gallery with inline HTML5 `<video>` / `<audio>` playback and one-click file download.

**Blocked by:** 03: Strict TypeScript Dashboard with Real Telemetry, Upload, and Job History

**Status:** ready-for-agent

- [ ] When a **Job** enters `awaiting_review` (or when inspecting cuts on a completed **Job**), creators can preview the **Source Media** segment, edit `title`, `adjusted_start`, `adjusted_end`, and `approved` state for each **Curated Cut**, and render approved clips.
- [ ] Clicking any **Rendered Clip** in the gallery opens an inline HTML5 `<video>` or `<audio>` player streaming from the backend with working scrubbing, and clicking Download saves the real `.mp4` / `.mp3` file.
