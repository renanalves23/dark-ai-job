# 02: Typed REST + SSE Web Adapter, Media Upload, and Disk-Backed Job Store

**What to build:** Expose the unified pipeline engine over HTTP REST + Server-Sent Events so clients can list local **Source Media**, upload new audio/video files into `audios/in` or `videos/in`, enqueue and cancel **Jobs** sequentially, stream real-time progress/logs/stats/clips via SSE, submit **Curated Cuts** in **Review Mode**, play or download **Source Media** and **Rendered Clips** via HTTP Range streaming, and recover existing **Jobs** from disk across server restarts. Update the unified dashboard runner and Dockerfile to use the canonical `.venv` and FastAPI server.

**Blocked by:** 01: Deep Pipeline Engine, Shifted Subtitles, and Review Mode Core

**Status:** ready-for-agent

- [ ] `GET /api/media` lists available audio and video **Source Media** in `audios/in` and `videos/in` along with paired video detection, and `POST /api/media/upload` streams uploaded media into the right workspace directory.
- [ ] `POST /api/jobs` enqueues a **Job** (supporting both **Auto-Cut Mode** and **Review Mode**), `GET /api/jobs` and `GET /api/jobs/{id}` return current + disk-hydrated **Jobs**, and `POST /api/jobs/{id}/cancel` cancels queued or running **Jobs**.
- [ ] `POST /api/jobs/{id}/review` saves **Curated Cuts** (approval, adjusted start/end, title, notes) and triggers the `cut` **Stage** to produce **Rendered Clips**.
- [ ] `GET /api/jobs/{id}/events` streams real-time SSE snapshots and incremental events (`status`, `stage`, `progress`, `log`, `stats`, `cuts`, `clip`, `complete`, `error`).
- [ ] Media streaming endpoints serve **Source Media** and **Rendered Clips** with HTTP Range support and optional download attachment headers.
