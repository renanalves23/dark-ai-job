from faster_whisper import WhisperModel

model = WhisperModel(
    "./models/medium",
    device="cpu",
    compute_type="int8"
)

segments, info = model.transcribe(
    "audio.mp3",
    vad_filter=True,
    beam_size=5
)

cuts = []

MIN_DURATION = 6     # seconds
MAX_DURATION = 60

for seg in segments:
    duration = seg.end - seg.start

    if MIN_DURATION <= duration <= MAX_DURATION:
        cuts.append({
            "start": round(seg.start, 2),
            "end": round(seg.end, 2),
            "text": seg.text.strip()
        })

for c in cuts:
    print(f"{c['start']} → {c['end']} | {c['text']}")
