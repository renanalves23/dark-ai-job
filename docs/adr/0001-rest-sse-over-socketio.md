# Use FastAPI REST + Server-Sent Events Instead of Socket.IO

We replaced the bidirectional `python-socketio` + `socket.io-client` transport with typed HTTP REST endpoints (FastAPI + Pydantic) for commands and Server-Sent Events (`EventSource`) for real-time **Job** telemetry. Commands (uploading or selecting **Source Media**, starting/cancelling a **Job**, submitting **Curated Cuts**) are request/response operations that benefit from schema validation and HTTP status codes, while telemetry (progress, logs, **Rendered Clips**) flows strictly from server to browser and reconnects natively over SSE without room synchronization bugs.

## Considered Options

- **Socket.IO (`aiohttp` + `python-socketio`)**: Previously attempted; suffered from event-name drift, missing payload validation, broken room state on page reload, and heavy mocking overhead in tests.
- **FastAPI REST + SSE**: Native browser `EventSource`, zero WebSocket framing libraries, native HTTP Range video streaming for clip previews, and straightforward end-to-end testing via `TestClient` / `httpx`.
