Run Your First Test

With your existing audio.mp3 (via Docker, where faster-whisper is installed):

bash
docker compose run --rm audio-cuts python pipeline.py audio.mp3

Or with a podcast video file:

bash
docker compose run --rm audio-cuts python pipeline.py podcast.mp4 --model llama3.1:8b --burn-subs

To re-run only the AI analysis with a different local model (e.g. qwen2.5:3b) without re-transcribing:

bash
docker compose run --rm audio-cuts python pipeline.py audio.mp3 --from-stage analyze --model qwen2.5:3b --force