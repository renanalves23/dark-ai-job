from __future__ import annotations

import json
from pathlib import Path
import tempfile
import time
import unittest

from fastapi.testclient import TestClient

from src.engine import PipelineEngine, WorkspacePaths
from src.ingest import IngestResult
from src.web import create_app


def _make_fake_engine(workspace: WorkspacePaths) -> PipelineEngine:
    def fake_ingester(input_path: Path, output_root: Path, force: bool = False) -> IngestResult:
        out_dir = output_root / input_path.stem
        out_dir.mkdir(parents=True, exist_ok=True)
        media_type = "video" if input_path.suffix.lower() == ".mp4" else "audio"
        return IngestResult(
            source_path=input_path,
            media_type=media_type,
            audio_path=input_path,
            output_dir=out_dir,
        )

    def fake_transcriber(audio_path: Path, output_dir: Path, **kwargs):
        on_progress = kwargs.get("on_progress")
        if on_progress:
            on_progress(50.0, "Transcribing...")
        segments = [
            {"start": 5.0, "end": 35.0, "text": "Segment one"},
            {"start": 40.0, "end": 80.0, "text": "Segment two"},
        ]
        t_path = output_dir / "transcript.json"
        s_path = output_dir / "subtitles.srt"
        t_path.write_text(
            json.dumps({"duration": 80.0, "segments": segments}),
            encoding="utf-8",
        )
        s_path.write_text("1\n00:00:05,000 --> 00:00:35,000\nSegment one\n", encoding="utf-8")
        return t_path, s_path, segments

    def fake_analyzer(segments, output_dir: Path, **kwargs):
        cuts = [
            {
                "start": 5.0,
                "end": 35.0,
                "duration": 30.0,
                "label": "funny",
                "score": 9,
                "title": "Laugh Moment",
                "reason": "Funny joke",
            },
            {
                "start": 40.0,
                "end": 75.0,
                "duration": 35.0,
                "label": "insightful",
                "score": 8,
                "title": "Deep Insight",
                "reason": "Strong takeaway",
            },
        ]
        cuts_path = output_dir / "cuts.json"
        cuts_path.write_text(json.dumps(cuts), encoding="utf-8")
        return cuts_path, cuts

    def fake_cutter(source_path: Path, media_type: str, cuts: list[dict], output_dir: Path, **kwargs):
        output_dir.mkdir(parents=True, exist_ok=True)
        ext = ".mp4" if media_type == "video" else ".mp3"
        on_clip = kwargs.get("on_clip_created")
        written: list[Path] = []
        for idx, c in enumerate(cuts, start=1):
            clip_path = output_dir / f"{idx:02d}_{c['label']}_clip{ext}"
            clip_path.write_bytes(b"fake-media-binary-0123456789")
            meta = {
                "clip_file": clip_path.name,
                "source_file": source_path.name,
                "start": c["start"],
                "end": c["end"],
                "duration": c["duration"],
                "label": c["label"],
                "score": c["score"],
                "title": c["title"],
                "reason": c["reason"],
            }
            (output_dir / f"{idx:02d}_{c['label']}_clip.json").write_text(
                json.dumps(meta), encoding="utf-8"
            )
            if on_clip:
                on_clip(idx, len(cuts), clip_path, meta)
            written.append(clip_path)
        return written

    return PipelineEngine(
        workspace=workspace,
        ingester=fake_ingester,
        preprocessor=lambda src, output_dir, force=False: output_dir / "audio.wav",
        transcriber=fake_transcriber,
        analyzer=fake_analyzer,
        cutter=fake_cutter,
    )


def _wait_for_job_status(client: TestClient, job_id: str, expected: set[str], timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        last = resp.json()
        if last["status"] in expected:
            return last
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not reach {expected}; last status={last.get('status')}")


class TestWebApiAndJobStore(unittest.TestCase):
    def test_upload_media_and_list_paired_workspace_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = WorkspacePaths.from_root(Path(tmp))
            workspace.ensure_dirs()
            engine = _make_fake_engine(workspace)

            with TestClient(create_app(workspace=workspace, engine=engine)) as client:
                up_audio = client.post(
                    "/api/media/upload",
                    files={"file": ("show_01.mp3", b"mp3-content", "audio/mpeg")},
                )
                self.assertEqual(up_audio.status_code, 201)
                self.assertEqual(up_audio.json()["category"], "audio")

                up_video = client.post(
                    "/api/media/upload",
                    files={"file": ("show_01.mp4", b"mp4-content", "video/mp4")},
                )
                self.assertEqual(up_video.status_code, 201)
                self.assertEqual(up_video.json()["category"], "video")

                listing = client.get("/api/media")
                self.assertEqual(listing.status_code, 200)
                items = listing.json()["items"]
                audio_entry = next(i for i in items if i["name"] == "show_01.mp3")
                self.assertEqual(audio_entry["paired_video_name"], "show_01.mp4")

    def test_review_mode_job_lifecycle_sse_and_clip_streaming(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = WorkspacePaths.from_root(Path(tmp))
            workspace.ensure_dirs()
            (workspace.audios_in / "ep42.mp3").write_bytes(b"audio-bytes")
            (workspace.videos_in / "ep42.mp4").write_bytes(b"video-bytes-0123456789")

            engine = _make_fake_engine(workspace)
            with TestClient(create_app(workspace=workspace, engine=engine)) as client:
                create_resp = client.post(
                    "/api/jobs",
                    json={
                        "source_name": "ep42.mp3",
                        "source_category": "audio",
                        "config": {
                            "execution_mode": "review",
                            "min_score": 6,
                        },
                    },
                )
                self.assertEqual(create_resp.status_code, 201)
                job_id = create_resp.json()["job_id"]

                paused_job = _wait_for_job_status(client, job_id, {"awaiting_review"})
                self.assertEqual(len(paused_job["curated_cuts"]), 2)
                self.assertEqual(len(paused_job["rendered_clips"]), 0)

                # SSE endpoint returns initial snapshot cleanly
                with client.stream("GET", f"/api/jobs/{job_id}/events") as sse_resp:
                    self.assertEqual(sse_resp.status_code, 200)
                    lines = []
                    for line in sse_resp.iter_lines():
                        if line:
                            lines.append(line)
                        if len(lines) >= 2:
                            break
                    self.assertTrue(any("event: snapshot" in ln for ln in lines))

                # Submit review: approve only second cut with adjusted timestamps
                updated_cuts = [
                    {**paused_job["curated_cuts"][0], "approved": False},
                    {
                        **paused_job["curated_cuts"][1],
                        "approved": True,
                        "adjusted_start": 42.0,
                        "adjusted_end": 74.0,
                        "title": "Edited Insight",
                    },
                ]
                review_resp = client.post(
                    f"/api/jobs/{job_id}/review",
                    json={"curated_cuts": updated_cuts},
                )
                self.assertEqual(review_resp.status_code, 200)

                done_job = _wait_for_job_status(client, job_id, {"completed"})
                self.assertEqual(len(done_job["rendered_clips"]), 1)
                clip = done_job["rendered_clips"][0]
                self.assertEqual(clip["title"], "Edited Insight")

                # Stream clip with HTTP Range header and download query
                range_resp = client.get(
                    clip["stream_url"],
                    headers={"Range": "bytes=0-9"},
                )
                self.assertEqual(range_resp.status_code, 206)
                self.assertEqual(len(range_resp.content), 10)

                dl_resp = client.get(clip["download_url"])
                self.assertEqual(dl_resp.status_code, 200)
                self.assertIn("attachment", dl_resp.headers.get("content-disposition", ""))

            # Restarting a brand new app instance over the same workspace hydrates the job from disk!
            with TestClient(create_app(workspace=workspace, engine=_make_fake_engine(workspace))) as restarted_client:
                jobs_resp = restarted_client.get("/api/jobs")
                self.assertEqual(jobs_resp.status_code, 200)
                jobs = jobs_resp.json()["jobs"]
                self.assertEqual(len(jobs), 1)
                self.assertEqual(jobs[0]["job_id"], job_id)
                self.assertEqual(jobs[0]["status"], "completed")
                self.assertEqual(len(jobs[0]["rendered_clips"]), 1)

    def test_auto_cut_job_and_cli_artifact_hydration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = WorkspacePaths.from_root(Path(tmp))
            workspace.ensure_dirs()
            (workspace.audios_in / "solo.mp3").write_bytes(b"audio")

            # Simulate pre-existing CLI output directory without job.json
            cli_dir = workspace.audios_out / "legacy_ep"
            cli_dir.mkdir(parents=True)
            (cli_dir / "transcript.json").write_text(
                json.dumps({"duration": 120.0, "segments": [{"start": 0, "end": 10, "text": "hi"}]}),
                encoding="utf-8",
            )
            (cli_dir / "cuts.json").write_text(
                json.dumps(
                    [{"start": 10.0, "end": 30.0, "duration": 20.0, "label": "story", "score": 8, "title": "CLI Cut", "reason": "ok"}]
                ),
                encoding="utf-8",
            )

            engine = _make_fake_engine(workspace)
            with TestClient(create_app(workspace=workspace, engine=engine)) as client:
                hydrated = client.get("/api/jobs").json()["jobs"]
                self.assertTrue(any(j["job_id"] == "cli-legacy_ep" for j in hydrated))

                resp = client.post(
                    "/api/jobs",
                    json={
                        "source_name": "solo.mp3",
                        "source_category": "audio",
                        "config": {"execution_mode": "auto_cut"},
                    },
                )
                self.assertEqual(resp.status_code, 201)
                job_id = resp.json()["job_id"]
                done = _wait_for_job_status(client, job_id, {"completed"})
                self.assertEqual(len(done["rendered_clips"]), 2)
                self.assertEqual(done["media_type"], "audio")


if __name__ == "__main__":
    unittest.main()
