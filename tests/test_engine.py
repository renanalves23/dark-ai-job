from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from src.cut import shift_srt_for_window
from src.engine import (
    CancellationToken,
    JobCancelledError,
    JobConfig,
    PipelineEngine,
    WorkspacePaths,
)
from src.ingest import IngestResult


class TestPipelineEngineAndSubtitles(unittest.TestCase):
    def test_shift_srt_for_window_shifts_and_clamps_timestamps(self) -> None:
        episode_srt = (
            "1\n"
            "00:00:02,000 --> 00:00:05,000\n"
            "Intro line that should be excluded\n\n"
            "2\n"
            "00:10:09,500 --> 00:10:12,500\n"
            "Overlaps clip start\n\n"
            "3\n"
            "00:10:13,000 --> 00:10:18,250\n"
            "Fully inside clip\n\n"
            "4\n"
            "00:10:39,000 --> 00:10:42,000\n"
            "Overlaps clip end\n\n"
            "5\n"
            "00:12:00,000 --> 00:12:05,000\n"
            "Much later line\n"
        )
        # Clip window from 610.0s (00:10:10,000) to 640.0s (00:10:40,000)
        shifted = shift_srt_for_window(episode_srt, window_start=610.0, window_end=640.0)

        self.assertNotIn("Intro line", shifted)
        self.assertNotIn("Much later line", shifted)
        # Cue 2 clamped to 0.0 -> 2.5s and re-numbered to 1
        self.assertIn("1\n00:00:00,000 --> 00:00:02,500\nOverlaps clip start", shifted)
        # Cue 3 shifted by -610s -> 3.0s to 8.25s and re-numbered to 2
        self.assertIn("2\n00:00:03,000 --> 00:00:08,250\nFully inside clip", shifted)
        # Cue 4 clamped to 29.0s -> 30.0s and re-numbered to 3
        self.assertIn("3\n00:00:29,000 --> 00:00:30,000\nOverlaps clip end", shifted)

    def test_auto_cut_mode_pairs_matching_video_and_emits_progress(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = WorkspacePaths.from_root(root)
            workspace.ensure_dirs()

            audio_file = workspace.audios_in / "podcast_ep1.mp3"
            video_file = workspace.videos_in / "podcast_ep1.mp4"
            audio_file.write_bytes(b"fake-audio")
            video_file.write_bytes(b"fake-video")

            events: list[dict] = []
            cut_calls: list[dict] = []

            def fake_ingester(input_path: Path, output_root: Path, force: bool = False) -> IngestResult:
                out_dir = output_root / input_path.stem
                out_dir.mkdir(parents=True, exist_ok=True)
                return IngestResult(
                    source_path=input_path,
                    media_type="audio",
                    audio_path=input_path,
                    output_dir=out_dir,
                )

            def fake_transcriber(audio_path: Path, output_dir: Path, **kwargs):
                on_progress = kwargs.get("on_progress")
                if on_progress:
                    on_progress(50.0, "Halfway transcribed")
                segments = [
                    {"start": 10.0, "end": 35.0, "text": "Great funny story here"},
                    {"start": 35.0, "end": 60.0, "text": "Insightful conclusion"},
                ]
                t_path = output_dir / "transcript.json"
                s_path = output_dir / "subtitles.srt"
                t_path.write_text('{"duration": 60.0, "segments": []}', encoding="utf-8")
                s_path.write_text("1\n00:00:10,000 --> 00:00:35,000\nGreat\n", encoding="utf-8")
                return t_path, s_path, segments

            def fake_analyzer(segments, output_dir: Path, **kwargs):
                on_progress = kwargs.get("on_progress")
                if on_progress:
                    on_progress(50.0, "Chunk 1/2")
                cuts = [
                    {
                        "start": 10.0,
                        "end": 45.0,
                        "duration": 35.0,
                        "label": "funny",
                        "score": 9,
                        "title": "Funny Opening",
                        "reason": "High energy",
                    }
                ]
                cuts_path = output_dir / "cuts.json"
                cuts_path.write_text("[]", encoding="utf-8")
                return cuts_path, cuts

            def fake_cutter(source_path: Path, media_type: str, cuts: list[dict], output_dir: Path, **kwargs):
                cut_calls.append(
                    {"source_path": source_path, "media_type": media_type, "cuts": cuts, "output_dir": output_dir}
                )
                output_dir.mkdir(parents=True, exist_ok=True)
                clip_file = output_dir / "01_funny_funny_opening.mp4"
                clip_file.write_bytes(b"rendered-mp4")
                on_clip = kwargs.get("on_clip_created")
                if on_clip:
                    on_clip(1, len(cuts), clip_file, cuts[0])
                return [clip_file]

            engine = PipelineEngine(
                workspace=workspace,
                ingester=fake_ingester,
                preprocessor=lambda src, output_dir, force=False: output_dir / "audio.wav",
                transcriber=fake_transcriber,
                analyzer=fake_analyzer,
                cutter=fake_cutter,
            )

            result = engine.run_job(
                audio_file,
                config=JobConfig(execution_mode="auto_cut"),
                on_event=events.append,
            )

            self.assertEqual(result.status, "completed")
            self.assertEqual(len(cut_calls), 1)
            self.assertEqual(cut_calls[0]["source_path"], video_file)
            self.assertEqual(cut_calls[0]["media_type"], "video")
            self.assertEqual(cut_calls[0]["output_dir"], workspace.videos_out / "podcast_ep1")
            self.assertEqual(len(result.rendered_clips), 1)
            self.assertEqual(result.rendered_clips[0]["title"], "Funny Opening")

            stage_events = [e["stage"] for e in events if e["type"] == "stage_started"]
            self.assertEqual(stage_events, ["ingest", "preprocess", "transcribe", "analyze", "cut"])

    def test_review_mode_pauses_after_analyze_and_renders_only_approved_adjusted_cuts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = WorkspacePaths.from_root(root)
            workspace.ensure_dirs()

            video_file = workspace.videos_in / "interview.mp4"
            video_file.write_bytes(b"video-bytes")

            cutter_invocations: list[list[dict]] = []

            def fake_ingester(input_path: Path, output_root: Path, force: bool = False) -> IngestResult:
                out_dir = output_root / input_path.stem
                out_dir.mkdir(parents=True, exist_ok=True)
                wav = out_dir / "audio.wav"
                wav.write_bytes(b"wav")
                return IngestResult(
                    source_path=input_path,
                    media_type="video",
                    audio_path=wav,
                    output_dir=out_dir,
                )

            def fake_transcriber(audio_path: Path, output_dir: Path, **kwargs):
                segments = [{"start": 0.0, "end": 120.0, "text": "Full interview"}]
                t_path = output_dir / "transcript.json"
                s_path = output_dir / "subtitles.srt"
                t_path.write_text('{"duration": 120.0, "segments": []}', encoding="utf-8")
                s_path.write_text("1\n00:00:00,000 --> 00:02:00,000\nFull interview\n", encoding="utf-8")
                return t_path, s_path, segments

            def fake_analyzer(segments, output_dir: Path, **kwargs):
                cuts = [
                    {
                        "start": 10.0,
                        "end": 40.0,
                        "duration": 30.0,
                        "label": "insightful",
                        "score": 8,
                        "title": "First Cut",
                        "reason": "Good point",
                    },
                    {
                        "start": 60.0,
                        "end": 95.0,
                        "duration": 35.0,
                        "label": "story",
                        "score": 7,
                        "title": "Second Cut",
                        "reason": "Nice story",
                    },
                ]
                cuts_path = output_dir / "cuts.json"
                cuts_path.write_text("[]", encoding="utf-8")
                return cuts_path, cuts

            def fake_cutter(source_path: Path, media_type: str, cuts: list[dict], output_dir: Path, **kwargs):
                cutter_invocations.append(cuts)
                output_dir.mkdir(parents=True, exist_ok=True)
                written = []
                for idx, c in enumerate(cuts, start=1):
                    p = output_dir / f"{idx:02d}_{c['label']}.mp4"
                    p.write_bytes(b"clip")
                    written.append(p)
                return written

            engine = PipelineEngine(
                workspace=workspace,
                ingester=fake_ingester,
                preprocessor=lambda src, output_dir, force=False: output_dir / "audio.wav",
                transcriber=fake_transcriber,
                analyzer=fake_analyzer,
                cutter=fake_cutter,
            )

            review_result = engine.run_job(
                video_file,
                config=JobConfig(execution_mode="review"),
            )

            self.assertEqual(review_result.status, "awaiting_review")
            self.assertEqual(len(cutter_invocations), 0)
            self.assertEqual(len(review_result.curated_cuts), 2)

            # Curator rejects cut #1 and adjusts cut #2 timestamps + title
            curated = [
                {**review_result.curated_cuts[0], "approved": False},
                {
                    **review_result.curated_cuts[1],
                    "approved": True,
                    "adjusted_start": 58.5,
                    "adjusted_end": 92.0,
                    "title": "Curated Story Title",
                },
            ]

            final_result = engine.render_curated_cuts(
                video_file,
                curated_cuts=curated,
                config=JobConfig(execution_mode="review"),
            )

            self.assertEqual(final_result.status, "completed")
            self.assertEqual(len(cutter_invocations), 1)
            self.assertEqual(len(cutter_invocations[0]), 1)
            self.assertEqual(cutter_invocations[0][0]["start"], 58.5)
            self.assertEqual(cutter_invocations[0][0]["end"], 92.0)
            self.assertEqual(cutter_invocations[0][0]["title"], "Curated Story Title")

    def test_cooperative_cancellation_halts_before_cutting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = WorkspacePaths.from_root(root)
            workspace.ensure_dirs()
            audio_file = workspace.audios_in / "ep.mp3"
            audio_file.write_bytes(b"audio")

            token = CancellationToken()
            cutter_called = False

            def fake_ingester(input_path: Path, output_root: Path, force: bool = False) -> IngestResult:
                out_dir = output_root / input_path.stem
                out_dir.mkdir(parents=True, exist_ok=True)
                return IngestResult(input_path, "audio", input_path, out_dir)

            def fake_transcriber(audio_path: Path, output_dir: Path, **kwargs):
                token.cancel()
                should_cancel = kwargs.get("should_cancel")
                if should_cancel and should_cancel():
                    raise JobCancelledError("Cancelled during transcribe")
                return output_dir / "t.json", output_dir / "s.srt", []

            def fake_cutter(*args, **kwargs):
                nonlocal cutter_called
                cutter_called = True
                return []

            engine = PipelineEngine(
                workspace=workspace,
                ingester=fake_ingester,
                preprocessor=lambda src, output_dir, force=False: output_dir / "audio.wav",
                transcriber=fake_transcriber,
                analyzer=lambda *a, **kw: (Path("c.json"), []),
                cutter=fake_cutter,
            )

            with self.assertRaises(JobCancelledError):
                engine.run_job(audio_file, config=JobConfig(), cancel_token=token)

            self.assertFalse(cutter_called)


if __name__ == "__main__":
    unittest.main()
