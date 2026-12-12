from __future__ import annotations

import json
from pathlib import Path
import tempfile
import time
from typing import Any
import unittest

from fastapi.testclient import TestClient

from src.engine import PipelineEngine, WorkspacePaths
from src.ingest import IngestResult
from src.publishing.service import _merge_tags
from src.web import create_app


def _wait_for_status(client: TestClient, job_id: str, expected: set[str], timeout: float = 5.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    last: dict[str, Any] = {}
    while time.time() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        if resp.status_code == 200:
            last = resp.json()
            if last.get("status") in expected:
                return last
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not reach {expected}; last={last.get('status')} error={last.get('error')}")


class TestChildJobAndDualFormatApi(unittest.TestCase):
    def test_profiles_and_llm_options_endpoints_return_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = WorkspacePaths.from_root(Path(tmp))
            app = create_app(workspace=ws)
            with TestClient(app) as client:
                prof_resp = client.get("/api/profiles")
                self.assertEqual(prof_resp.status_code, 200)
                slugs = [p["slug"] for p in prof_resp.json()["profiles"]]
                self.assertIn("podcast-comedia-br", slugs)

                llm_resp = client.get("/api/llm/options")
                self.assertEqual(llm_resp.status_code, 200)
                body = llm_resp.json()
                self.assertIn("ollama", body["providers"])
                self.assertIn("gemini", body["providers"])
                self.assertIn("openrouter", body["providers"])
                self.assertIn("openrouter_configured", body)
                self.assertIn("openrouter_models", body)

    def test_derive_shorts_creates_child_job_reusing_sliced_transcript_without_retranscribing(self) -> None:
        transcribe_calls = 0
        analyzed_segment_ranges: list[tuple[float, float]] = []

        def fake_ingest(source_path: Path, output_root: Path, force: bool = False) -> IngestResult:
            out_dir = output_root / source_path.stem
            out_dir.mkdir(parents=True, exist_ok=True)
            audio = out_dir / "audio.wav"
            audio.write_bytes(b"RIFF")
            return IngestResult(
                source_path=source_path,
                media_type="video",
                audio_path=audio,
                output_dir=out_dir,
            )

        def fake_transcribe(audio_path: Path, output_dir: Path, **kwargs: Any):
            nonlocal transcribe_calls
            transcribe_calls += 1
            segments = [
                {"start": 0.0, "end": 100.0, "text": "Intro do podcast."},
                {"start": 100.0, "end": 300.0, "text": "História principal parte 1."},
                {"start": 300.0, "end": 500.0, "text": "História principal punchline."},
                {"start": 500.0, "end": 900.0, "text": "Outro assunto distante."},
            ]
            t_path = output_dir / "transcript.json"
            t_path.write_text(json.dumps({"duration": 900.0, "segments": segments}), encoding="utf-8")
            srt_path = output_dir / "subtitles.srt"
            srt_path.write_text("1\n00:01:40,000 --> 00:05:00,000\nHistória\n", encoding="utf-8")
            return t_path, srt_path, segments

        def fake_analyze(segments: list[dict[str, Any]], output_dir: Path, **kwargs: Any):
            if segments:
                analyzed_segment_ranges.append((float(segments[0]["start"]), float(segments[-1]["end"])))
            output_mode = kwargs.get("output_mode", "short")
            if output_mode == "video_cut":
                cuts = [
                    {
                        "start": 100.0,
                        "end": 500.0,
                        "duration": 400.0,
                        "label": "story",
                        "score": 9,
                        "title": "Historia principal",
                        "youtube_title": "A HISTÓRIA PRINCIPAL DO EPISÓDIO",
                        "hook": "Você precisa ouvir isso",
                        "description": "Corte longo completo.",
                        "reason": "Arco fechado",
                        "cut_format": "video_cut",
                    }
                ]
            else:
                cuts = [
                    {
                        "start": 310.0,
                        "end": 370.0,
                        "duration": 60.0,
                        "label": "funny",
                        "score": 9,
                        "title": "Punchline",
                        "youtube_title": "A PUNCHLINE #Shorts",
                        "hook": "Olha o final disso",
                        "description": "Short derivado.",
                        "reason": "Muito engraçado",
                        "cut_format": "short",
                        "framing_mode": kwargs.get("framing_mode", "blur_background"),
                    }
                ]
            cuts_path = output_dir / "cuts.json"
            cuts_path.write_text(json.dumps(cuts), encoding="utf-8")
            return cuts_path, cuts

        def fake_cut(source_path: Path, media_type: str, cuts: list[dict[str, Any]], output_dir: Path, **kwargs: Any):
            output_dir.mkdir(parents=True, exist_ok=True)
            written: list[Path] = []
            for idx, cut in enumerate(cuts, start=1):
                prefix = "short_" if cut.get("cut_format") == "short" else ""
                clip = output_dir / f"{idx:02d}_{prefix}clip.mp4"
                clip.write_bytes(b"mp4")
                meta = {**cut, "clip_file": clip.name, "source_file": source_path.name}
                clip.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
                if kwargs.get("on_clip_created"):
                    kwargs["on_clip_created"](idx, len(cuts), clip, meta)
                written.append(clip)
            return written

        with tempfile.TemporaryDirectory() as tmp:
            ws = WorkspacePaths.from_root(Path(tmp))
            ws.ensure_dirs()
            (ws.videos_in / "ep_podcast.mp4").write_bytes(b"video")

            engine = PipelineEngine(
                workspace=ws,
                ingester=fake_ingest,
                transcriber=fake_transcribe,
                analyzer=fake_analyze,
                cutter=fake_cut,
            )
            app = create_app(workspace=ws, engine=engine)
            with TestClient(app) as client:
                # 1. Create parent video_cut job
                create_resp = client.post(
                    "/api/jobs",
                    json={
                        "source_name": "ep_podcast.mp4",
                        "source_category": "video",
                        "config": {
                            "output_mode": "video_cut",
                            "execution_mode": "auto_cut",
                            "video_cut_min_duration": 300,
                            "video_cut_max_duration": 1500,
                            "editorial_profile": "podcast-comedia-br",
                        },
                    },
                )
                self.assertEqual(create_resp.status_code, 201)
                parent_id = create_resp.json()["job_id"]
                parent_job = _wait_for_status(client, parent_id, {"completed"})
                self.assertEqual(transcribe_calls, 1)
                self.assertEqual(len(parent_job["rendered_clips"]), 1)
                parent_clip = parent_job["rendered_clips"][0]
                self.assertEqual(parent_clip["cut_format"], "video_cut")

                # 2. Derive Shorts child job from the rendered video_cut
                derive_resp = client.post(
                    f"/api/jobs/{parent_id}/clips/{parent_clip['name']}/derive-shorts",
                    json={
                        "framing_mode": "blur_background",
                        "short_min_duration": 30,
                        "short_max_duration": 179,
                        "execution_mode": "review",
                    },
                )
                self.assertEqual(derive_resp.status_code, 201)
                child_id = derive_resp.json()["job_id"]
                self.assertNotEqual(child_id, parent_id)

                child_job = _wait_for_status(client, child_id, {"awaiting_review"})
                # Whisper was NOT called a second time!
                self.assertEqual(transcribe_calls, 1)
                self.assertEqual(child_job["parent_job_id"], parent_id)
                self.assertEqual(child_job["parent_clip_name"], parent_clip["name"])
                self.assertEqual(child_job["candidate_cuts"][0]["cut_format"], "short")
                self.assertEqual(child_job["candidate_cuts"][0]["framing_mode"], "blur_background")
                # Analyzed range was sliced strictly to the parent video_cut [100, 500]
                self.assertEqual(analyzed_segment_ranges[-1], (100.0, 500.0))

    def test_merge_tags_adds_shorts_for_short_format_up_to_179s_and_never_for_video_cut(self) -> None:
        short_tags = _merge_tags(
            ["podcast"],
            [],
            auto_shorts_tag=True,
            duration_seconds=120.0,
            cut_format="short",
        )
        self.assertIn("#shorts", short_tags)

        vc_tags = _merge_tags(
            ["podcast"],
            [],
            auto_shorts_tag=True,
            duration_seconds=50.0,
            cut_format="video_cut",
        )
        self.assertNotIn("#shorts", vc_tags)


if __name__ == "__main__":
    unittest.main()
