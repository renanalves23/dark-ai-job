FROM python:3.11

RUN apt-get update && \
    apt-get install -y ffmpeg && \
    rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir faster-whisper

WORKDIR /app
COPY . .

CMD ["python", "pipeline.py"]
