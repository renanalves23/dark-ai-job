from faster_whisper import WhisperModel

model = WhisperModel(
    "./models/medium",
    device="cpu",
    compute_type="int8"
)

print("Model loaded offline successfully")
