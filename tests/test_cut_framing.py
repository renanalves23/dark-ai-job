from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from src.cut import cut_clips


class TestCutFraming(unittest.TestCase):
    def test_short_center_crop_builds_9_16_crop_and_writes_format_metadata(self) -> None:
        captured_cmds: list[list[str]] = []

        def fake_runner(cmd: list[str], output_path: Path, should_cancel=None) -> None:
            captured_cmds.append(cmd)
            output_path.write_bytes(b"fake-mp4")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "ep1.mp4"
            source.write_bytes(b"source-mp4")
            out_dir = root / "out"

            written = cut_clips(
                source_path=source,
                media_type="video",
                cuts=[
                    {
                        "start": 10.0,
                        "end": 55.0,
                        "label": "funny",
                        "score": 9,
                        "title": "Piada do café",
                        "youtube_title": "A PIADA DO CAFÉ #Shorts",
                        "hook": "Ele pediu um café e...",
                        "description": "Corte rápido do episódio.",
                        "reason": "Muito engraçado",
                        "cut_format": "short",
                        "framing_mode": "center_crop",
                    }
                ],
                output_dir=out_dir,
                ffmpeg_runner=fake_runner,
            )

            self.assertEqual(len(written), 1)
            cmd = captured_cmds[0]
            self.assertIn("-vf", cmd)
            vf = cmd[cmd.index("-vf") + 1]
            self.assertIn("crop=ih*9/16:ih", vf)
            self.assertIn("scale=1080:1920", vf)

            meta = json.loads(written[0].with_suffix(".json").read_text(encoding="utf-8"))
            self.assertEqual(meta["cut_format"], "short")
            self.assertEqual(meta["framing_mode"], "center_crop")
            self.assertEqual(meta["youtube_title"], "A PIADA DO CAFÉ #Shorts")

    def test_short_blur_background_uses_filter_complex_with_blur_and_overlay(self) -> None:
        captured_cmds: list[list[str]] = []

        def fake_runner(cmd: list[str], output_path: Path, should_cancel=None) -> None:
            captured_cmds.append(cmd)
            output_path.write_bytes(b"fake-mp4")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "ep1.mp4"
            source.write_bytes(b"source-mp4")
            out_dir = root / "out"

            written = cut_clips(
                source_path=source,
                media_type="video",
                cuts=[
                    {
                        "start": 20.0,
                        "end": 80.0,
                        "label": "story",
                        "score": 8,
                        "title": "Mesa rindo",
                        "cut_format": "short",
                        "framing_mode": "blur_background",
                    }
                ],
                output_dir=out_dir,
                ffmpeg_runner=fake_runner,
            )

            self.assertEqual(len(written), 1)
            cmd = captured_cmds[0]
            self.assertIn("-filter_complex", cmd)
            fc = cmd[cmd.index("-filter_complex") + 1]
            self.assertIn("boxblur", fc)
            self.assertIn("overlay=", fc)
            self.assertIn("[vout]", cmd)

    def test_video_cut_keeps_original_16_9_without_vertical_filters(self) -> None:
        captured_cmds: list[list[str]] = []

        def fake_runner(cmd: list[str], output_path: Path, should_cancel=None) -> None:
            captured_cmds.append(cmd)
            output_path.write_bytes(b"fake-mp4")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "ep1.mp4"
            source.write_bytes(b"source-mp4")
            out_dir = root / "out"

            written = cut_clips(
                source_path=source,
                media_type="video",
                cuts=[
                    {
                        "start": 60.0,
                        "end": 660.0,
                        "label": "story",
                        "score": 9,
                        "title": "História completa",
                        "cut_format": "video_cut",
                    }
                ],
                output_dir=out_dir,
                ffmpeg_runner=fake_runner,
            )

            self.assertEqual(len(written), 1)
            cmd = captured_cmds[0]
            self.assertNotIn("-filter_complex", cmd)
            self.assertNotIn("-vf", cmd)
            meta = json.loads(written[0].with_suffix(".json").read_text(encoding="utf-8"))
            self.assertEqual(meta["cut_format"], "video_cut")


if __name__ == "__main__":
    unittest.main()
