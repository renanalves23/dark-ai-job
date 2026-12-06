# 03: Strict TypeScript Dashboard with Real Telemetry, Upload, and Job History

**What to build:** Migrate the React Dashboard to strict TypeScript connected to the REST + SSE API, replacing every fake simulation and broken Socket.IO call with real backend communication: live connection health, dual **Source Media** picker (workspace browser + drag-and-drop HTTP upload with progress), **Job** history switcher hydrated from the server, real-time **Stage** progress/logs/metrics over `EventSource`, and static Tailwind styling safe for production builds.

**Blocked by:** 02: Typed REST + SSE Web Adapter, Media Upload, and Disk-Backed Job Store

**Status:** ready-for-agent

- [ ] Frontend compiles cleanly under `tsc --noEmit` (`strict: true`) and `vite build` with zero `socket.io-client` dependencies and zero dynamic Tailwind class-name string interpolation.
- [ ] Users can either pick an existing file from `audios/in` / `videos/in` or upload a new media file with live upload progress, configure **Job** parameters (including **Review Mode** toggle), start, and cancel **Jobs**.
- [ ] Connection status badge accurately reflects live backend health, elapsed timer ticks smoothly only while a **Job** is active, and refreshing the page restores existing **Jobs** and their artifacts from the API.
