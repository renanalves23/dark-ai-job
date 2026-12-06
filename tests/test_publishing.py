from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import tempfile
import threading
import time
import unittest

from fastapi.testclient import TestClient

from src.engine import PipelineEngine, WorkspacePaths
from src.publishing import (
    ChannelDefaults,
    OAuthExchangeResult,
    ProviderUploadRequest,
    ProviderUploadResult,
    PublishingService,
    PublishingStore,
    TokenCipher,
    TokenRefreshResult,
    UploadCancelledError,
)
from src.web import create_app


class FakeYouTubeProvider:
    def __init__(self, *, slow_cancel_gate: threading.Event | None = None) -> None:
        self.slow_cancel_gate = slow_cancel_gate
        self.refresh_calls = 0
        self.upload_requests: list[tuple[str, ProviderUploadRequest]] = []
        self.exchange_count = 0

    def build_auth_url(self, client_id: str, redirect_uri: str, state: str) -> str:
        return (
            f"https://accounts.google.com/o/oauth2/v2/auth"
            f"?client_id={client_id}&redirect_uri={redirect_uri}&state={state}"
        )

    def exchange_code(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        code: str,
    ) -> OAuthExchangeResult:
        self.exchange_count += 1
        idx = self.exchange_count
        return OAuthExchangeResult(
            channel_id=f"UC_CHANNEL_{idx}",
            channel_title=f"Canal Teste {idx}",
            channel_handle=f"@canalteste{idx}",
            thumbnail_url=f"https://example.com/thumb_{idx}.jpg",
            access_token=f"access_tok_{idx}",
            refresh_token=f"refresh_tok_{idx}",
            expires_in=3600,
        )

    def refresh_access_token(
        self,
        client_id: str,
        client_secret: str,
        refresh_token: str,
    ) -> TokenRefreshResult:
        self.refresh_calls += 1
        return TokenRefreshResult(
            access_token=f"refreshed_access_{self.refresh_calls}",
            expires_in=3600,
            refresh_token=None,
        )

    def upload_video(
        self,
        access_token: str,
        req: ProviderUploadRequest,
        on_progress,
        cancel_event: threading.Event,
    ) -> ProviderUploadResult:
        self.upload_requests.append((access_token, req))
        total = req.video_path.stat().st_size
        on_progress(max(1, total // 2), total)
        if self.slow_cancel_gate is not None:
            self.slow_cancel_gate.wait(timeout=3.0)
        if cancel_event.is_set():
            raise UploadCancelledError("Upload cancelled in test")
        on_progress(total, total)
        cost = 1600 + (50 if req.thumbnail_path else 0) + (400 if req.captions_path else 0)
        return ProviderUploadResult(
            video_id="yt_vid_123",
            video_url="https://www.youtube.com/watch?v=yt_vid_123",
            studio_url="https://studio.youtube.com/video/yt_vid_123/edit",
            quota_cost=cost,
        )


def _wait_for_upload_terminal(client: TestClient, publish_id: str, timeout: float = 3.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/publishing/uploads/{publish_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("completed", "error", "cancelled"):
            return data
        time.sleep(0.02)
    raise AssertionError(f"Upload {publish_id} did not finish within {timeout}s")


class TestYouTubePublishing(unittest.TestCase):
    def test_token_cipher_roundtrip_and_tamper_rejection(self) -> None:
        cipher = TokenCipher("super-secret-passphrase")
        encrypted = cipher.encrypt("ya29.secret-token-value")
        self.assertTrue(encrypted.startswith("v1:"))
        self.assertEqual(cipher.decrypt(encrypted), "ya29.secret-token-value")

        parts = encrypted.split(":")
        tampered = f"{parts[0]}:{parts[1]}:{parts[2]}:AAAA"
        with self.assertRaises(ValueError):
            cipher.decrypt(tampered)

    def test_store_env_precedence_json_import_permissions_and_accounts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env_path = root / ".env"
            data_dir = root / ".data" / "publishing"

            store = PublishingStore(data_dir=data_dir, env_path=env_path)

            # Import Google "installed" format JSON
            installed_json = json.dumps(
                {
                    "installed": {
                        "client_id": "platform-client-id.apps.googleusercontent.com",
                        "client_secret": "platform-secret-xyz",
                        "redirect_uris": ["http://localhost"],
                    }
                }
            )
            cfg = store.import_youtube_client_secret_json(installed_json)
            self.assertEqual(cfg.source, "platform")
            self.assertTrue(cfg.has_client_secret)

            # Verify 0600 permissions on config and secret key
            cfg_mode = stat.S_IMODE((data_dir / "config.json").stat().st_mode)
            key_mode = stat.S_IMODE((data_dir / ".secret_key").stat().st_mode)
            self.assertEqual(cfg_mode, 0o600)
            self.assertEqual(key_mode, 0o600)

            # .env takes precedence over platform config
            env_path.write_text(
                "YOUTUBE_CLIENT_ID=env-client-id.apps.googleusercontent.com\n"
                "YOUTUBE_CLIENT_SECRET=env-secret-abc\n",
                encoding="utf-8",
            )
            store = PublishingStore(data_dir=data_dir, env_path=env_path)
            cid, csec, _redir, src = store.get_youtube_oauth_secrets()
            self.assertEqual(src, "env")
            self.assertEqual(cid, "env-client-id.apps.googleusercontent.com")
            self.assertEqual(csec, "env-secret-abc")

            # Multi-account CRUD & default switching
            acc1 = store.upsert_account(
                platform="youtube",
                channel_id="UC_1",
                channel_title="Channel One",
                channel_handle="@one",
                thumbnail_url=None,
                access_token="tok1",
                refresh_token="ref1",
                token_expires_at=time.time() + 3600,
            )
            acc2 = store.upsert_account(
                platform="youtube",
                channel_id="UC_2",
                channel_title="Channel Two",
                channel_handle="@two",
                thumbnail_url=None,
                access_token="tok2",
                refresh_token="ref2",
                token_expires_at=time.time() + 3600,
            )
            self.assertTrue(acc1.is_default)
            self.assertFalse(acc2.is_default)

            acc2_updated = store.update_account(acc2.account_id, is_default=True)
            self.assertTrue(acc2_updated.is_default)
            self.assertEqual(store.get_default_account("youtube").account_id, acc2.account_id)

            acc_mode = stat.S_IMODE((data_dir / "accounts.json").stat().st_mode)
            self.assertEqual(acc_mode, 0o600)

            # Quota math
            q = store.record_quota(2050)
            self.assertEqual(q.used_units, 2050)
            self.assertEqual(q.remaining_units, 7950)
            self.assertEqual(q.estimated_uploads_left, 4)

    def test_oauth_flow_clip_upload_refresh_and_cancellation_via_api(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = WorkspacePaths.from_root(root)
            ws.ensure_dirs()

            # Prepare a fake CLI-hydrated job with a rendered video clip and .srt
            stem = "episode_01"
            (ws.audios_out / stem).mkdir(parents=True, exist_ok=True)
            (ws.audios_out / stem / "transcript.json").write_text(
                json.dumps({"duration": 45.0, "segments": []}), encoding="utf-8"
            )
            (ws.audios_out / stem / "cuts.json").write_text("[]", encoding="utf-8")
            clip_dir = ws.videos_out / stem
            clip_dir.mkdir(parents=True, exist_ok=True)
            clip_file = clip_dir / "01_funny_clip.mp4"
            clip_file.write_bytes(b"0123456789" * 100)
            clip_file.with_suffix(".srt").write_text(
                "1\n00:00:00,000 --> 00:00:02,000\nOi!\n", encoding="utf-8"
            )
            clip_file.with_suffix(".json").write_text(
                json.dumps(
                    {
                        "clip_file": clip_file.name,
                        "source_file": "episode_01.mp4",
                        "start": 0.0,
                        "end": 35.0,
                        "duration": 35.0,
                        "label": "funny",
                        "score": 9,
                        "title": "Corte Engraçado",
                        "reason": "Momento muito bom",
                    }
                ),
                encoding="utf-8",
            )
            (ws.videos_in / "episode_01.mp4").write_bytes(b"source-video")

            fake_provider = FakeYouTubeProvider()
            store = PublishingStore(data_dir=root / ".data" / "publishing")
            store.save_youtube_config(
                client_id="cid.apps.googleusercontent.com",
                client_secret="csecret",
            )
            pub_service = PublishingService(store=store, youtube_provider=fake_provider)
            engine = PipelineEngine(workspace=ws)
            app = create_app(workspace=ws, engine=engine, publishing_service=pub_service)

            with TestClient(app) as client:
                # 1. Start OAuth & complete callback
                start_resp = client.post("/api/publishing/youtube/oauth/start")
                self.assertEqual(start_resp.status_code, 200)
                state = start_resp.json()["state"]

                cb_resp = client.get(
                    f"/api/publishing/youtube/oauth/callback?code=auth_code_1&state={state}"
                )
                self.assertEqual(cb_resp.status_code, 200)
                self.assertIn("Canal Teste 1", cb_resp.text)

                # Reused state must fail
                replay_resp = client.get(
                    f"/api/publishing/youtube/oauth/callback?code=auth_code_1&state={state}"
                )
                self.assertEqual(replay_resp.status_code, 400)

                # Accounts endpoint never leaks tokens
                acc_resp = client.get("/api/publishing/accounts")
                self.assertEqual(acc_resp.status_code, 200)
                accounts = acc_resp.json()["accounts"]
                self.assertEqual(len(accounts), 1)
                acc_id = accounts[0]["account_id"]
                self.assertNotIn("access_token", accounts[0])
                self.assertNotIn("refresh_token", accounts[0])

                # Configure defaults on channel
                patch_resp = client.patch(
                    f"/api/publishing/accounts/{acc_id}",
                    json={
                        "defaults": ChannelDefaults(
                            privacy_status="unlisted",
                            default_tags=["podcast"],
                            description_footer="Siga o canal!",
                            auto_shorts_tag=True,
                        ).model_dump()
                    },
                )
                self.assertEqual(patch_resp.status_code, 200)

                # Force token expiry to verify automatic refresh before upload
                store.update_account(acc_id, token_expires_at=time.time() - 60)

                # 2. Enqueue clip upload
                up_resp = client.post(
                    "/api/publishing/uploads/from-clip",
                    json={
                        "job_id": f"cli-{stem}",
                        "clip_name": clip_file.name,
                        "include_subtitles": True,
                    },
                )
                self.assertEqual(up_resp.status_code, 201)
                publish_id = up_resp.json()["publish_id"]

                done = _wait_for_upload_terminal(client, publish_id)
                self.assertEqual(done["status"], "completed")
                self.assertEqual(done["progress_percent"], 100.0)
                self.assertEqual(done["video_id"], "yt_vid_123")
                self.assertEqual(done["quota_cost"], 2000)
                self.assertEqual(fake_provider.refresh_calls, 1)
                self.assertIn("#shorts", done["tags"])
                self.assertIn("podcast", done["tags"])
                self.assertIn("Siga o canal!", done["description"])

                # 3. Local file upload with cancellation
                gate = threading.Event()
                cancel_provider = FakeYouTubeProvider(slow_cancel_gate=gate)
                pub_service.youtube_provider = cancel_provider

                local_resp = client.post(
                    "/api/publishing/uploads/file",
                    files={"file": ("avulso.mp4", b"video-bytes-123456", "video/mp4")},
                    data={"metadata": json.dumps({"title": "Meu Vídeo Avulso"})},
                )
                self.assertEqual(local_resp.status_code, 201)
                local_id = local_resp.json()["publish_id"]

                cancel_resp = client.post(f"/api/publishing/uploads/{local_id}/cancel")
                self.assertEqual(cancel_resp.status_code, 200)
                gate.set()

                cancelled_job = _wait_for_upload_terminal(client, local_id)
                self.assertEqual(cancelled_job["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
