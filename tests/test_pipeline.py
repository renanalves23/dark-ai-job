from pathlib import Path
import tempfile
import unittest

from pipeline import find_input_audios, find_matching_video
from src.analyze import chunk_segments, merge_and_filter_cuts
from src.cut import slugify
from src.ingest import detect_media_type
from src.transcribe import format_srt_timestamp, segments_to_srt


class TestCutsMakerPipeline(unittest.TestCase):
    def test_detect_media_type(self) -> None:
        self.assertEqual(detect_media_type(Path("episode.mp4")), "video")
        self.assertEqual(detect_media_type(Path("episode.MKV")), "video")
        self.assertEqual(detect_media_type(Path("audio.mp3")), "audio")
        self.assertEqual(detect_media_type(Path("voice.wav")), "audio")
        with self.assertRaises(ValueError):
            detect_media_type(Path("notes.txt"))

    def test_format_srt_timestamp_and_blocks(self) -> None:
        self.assertEqual(format_srt_timestamp(0.0), "00:00:00,000")
        self.assertEqual(format_srt_timestamp(303.45), "00:05:03,450")
        srt = segments_to_srt(
            [
                {"start": 1.0, "end": 3.5, "text": "Hello world"},
                {"start": 4.0, "end": 6.25, "text": "That was funny!"},
            ]
        )
        self.assertIn("1\n00:00:01,000 --> 00:00:03,500\nHello world", srt)
        self.assertIn("2\n00:00:04,000 --> 00:00:06,250\nThat was funny!", srt)

    def test_chunk_segments_overlapping(self) -> None:
        segments = [
            {"start": i * 30.0, "end": (i + 1) * 30.0, "text": f"seg {i}"}
            for i in range(10)
        ]
        chunks = chunk_segments(segments, window_seconds=120.0, overlap_seconds=30.0)
        self.assertGreaterEqual(len(chunks), 3)
        # Overlap between chunk 0 and chunk 1
        chunk0_texts = {s["text"] for s in chunks[0]}
        chunk1_texts = {s["text"] for s in chunks[1]}
        self.assertTrue(chunk0_texts & chunk1_texts)

    def test_merge_and_filter_cuts(self) -> None:
        raw = [
            {"start": 10, "end": 15, "label": "funny", "score": 9, "title": "Too short", "reason": "r"},
            {"start": 100, "end": 140, "label": "funny", "score": 7, "title": "Lower score dup", "reason": "r"},
            {"start": 102, "end": 142, "label": "funny", "score": 9, "title": "Best funny bit", "reason": "r"},
            {"start": 200, "end": 230, "label": "insightful", "score": 5, "title": "Low score", "reason": "r"},
            {"start": 300, "end": 345, "label": "story", "score": 8, "title": "Great story", "reason": "r"},
        ]
        result = merge_and_filter_cuts(raw, min_duration=15.0, max_duration=90.0, min_score=6)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["title"], "Best funny bit")
        self.assertEqual(result[1]["title"], "Great story")

    def test_merge_and_filter_expands_short_anchors_to_segment_boundaries(self) -> None:
        segments = [
            {"start": i * 5.0, "end": (i + 1) * 5.0, "text": f"Sentence {i}"}
            for i in range(40)  # 0..200s
        ]
        # LLM returned only single 5s punchlines (like llama3.1:8b on short quotes)
        raw = [
            {"start": 25.0, "end": 30.0, "label": "funny", "score": 9, "title": "Punchline 1", "reason": "Strong hook"},
            {"start": 120.0, "end": 125.0, "label": "insightful", "score": 8, "title": "Punchline 2", "reason": "Great point"},
        ]
        result = merge_and_filter_cuts(
            raw, min_duration=15.0, max_duration=90.0, min_score=6, segments=segments, min_cuts=2
        )
        self.assertEqual(len(result), 2)
        for cut in result:
            self.assertGreaterEqual(cut["duration"], 15.0)
            self.assertLessEqual(cut["duration"], 90.0)
            self.assertIn("Expanded to full segment context", cut["reason"])

    def test_merge_and_filter_relaxes_score_when_below_min_cuts(self) -> None:
        segments = [
            {"start": i * 10.0, "end": (i + 1) * 10.0, "text": f"Segment {i}"}
            for i in range(20)  # 0..200s
        ]
        raw = [
            {"start": 10.0, "end": 40.0, "label": "story", "score": 4, "title": "Decent story", "reason": "Good arc"},
            {"start": 80.0, "end": 110.0, "label": "funny", "score": 5, "title": "Light joke", "reason": "Amusing"},
            {"start": 140.0, "end": 170.0, "label": "insightful", "score": 3, "title": "Context", "reason": "Useful"},
        ]
        result = merge_and_filter_cuts(
            raw, min_duration=15.0, max_duration=90.0, min_score=7, segments=segments, min_cuts=2
        )
        self.assertEqual(len(result), 2)
        titles = {c["title"] for c in result}
        self.assertEqual(titles, {"Light joke", "Decent story"})
        for cut in result:
            self.assertIn("minimum-cuts fallback", cut["reason"])

    def test_merge_and_filter_generates_fallback_windows_when_llm_returns_empty(self) -> None:
        segments = [
            {"start": i * 10.0, "end": (i + 1) * 10.0, "text": f"Segment {i}"}
            for i in range(30)  # 0..300s
        ]
        result = merge_and_filter_cuts(
            [], min_duration=15.0, max_duration=90.0, min_score=6, segments=segments, min_cuts=3
        )
        self.assertEqual(len(result), 3)
        for cut in result:
            self.assertGreaterEqual(cut["duration"], 15.0)
            self.assertLessEqual(cut["duration"], 90.0)
            self.assertIn("fallback window", cut["reason"].lower())

    def test_slugify(self) -> None:
        self.assertEqual(slugify("Why AI Podcasts Are Wild!!"), "why_ai_podcasts_are_wild")

    def test_find_input_audios_and_matching_video(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a_in = root / "audios" / "in"
            v_in = root / "videos" / "in"
            a_in.mkdir(parents=True)
            v_in.mkdir(parents=True)

            audio = a_in / "Fábio Akita.mp3"
            video = v_in / "Fábio Akita.mp4"
            audio.write_bytes(b"")
            video.write_bytes(b"")

            found_audios = find_input_audios(a_in)
            self.assertEqual(found_audios, [audio])
            self.assertEqual(find_matching_video(audio, v_in), video)


if __name__ == "__main__":
    unittest.main()
