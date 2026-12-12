from __future__ import annotations

from pathlib import Path
import tempfile
from typing import Any
import unittest

from src.analyze import analyze_transcript


class FakeLLMProvider:
    def __init__(self, responses: list[dict[str, Any]], supports_full_transcript: bool = False) -> None:
        self.name = "ollama"
        self.model = "fake-model"
        self.supports_full_transcript = supports_full_transcript
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "schema": schema,
            }
        )
        if not self._responses:
            return {}
        return self._responses.pop(0)


def _make_segments(total_seconds: int, step: int = 30) -> list[dict[str, Any]]:
    return [
        {
            "start": float(t),
            "end": float(min(total_seconds, t + step)),
            "text": f"Trecho divertido de podcast no segundo {t}.",
        }
        for t in range(0, total_seconds, step)
    ]


class TestDualFormatAnalysis(unittest.TestCase):
    def test_video_cut_long_episode_runs_two_pass_and_populates_youtube_metadata(self) -> None:
        # 60-minute episode
        segments = _make_segments(3600, step=60)
        # Pass 1: chapter map per chunk (for 60m with 20m window / 2m overlap -> 4 chunks)
        # Pass 2: final selection of long video_cuts (5-25 min)
        chapter_resp = {
            "chapters": [
                {
                    "start": 120.0,
                    "end": 780.0,
                    "topic": "Perrengue no aeroporto",
                    "energy_score": 9,
                    "summary": "Host conta história hilária de viagem.",
                }
            ]
        }
        final_cuts_resp = {
            "cuts": [
                {
                    "start": 120.0,
                    "end": 780.0,
                    "label": "funny",
                    "score": 9,
                    "title": "Perrengue no aeroporto",
                    "youtube_title": "O DIA QUE EU PERDI O VOO POR CAUSA DE UM CAFÉ",
                    "hook": "Você não vai acreditar no que aconteceu no portão de embarque...",
                    "description": "Neste corte, contamos a história completa do perrengue no aeroporto.",
                    "reason": "Arco completo com começo, desenvolvimento e clímax engraçado.",
                }
            ]
        }
        provider = FakeLLMProvider([chapter_resp, chapter_resp, chapter_resp, chapter_resp, final_cuts_resp])

        with tempfile.TemporaryDirectory() as tmp:
            _, cuts = analyze_transcript(
                segments=segments,
                output_dir=Path(tmp),
                output_mode="video_cut",
                video_cut_min_duration=300.0,
                video_cut_max_duration=1500.0,
                editorial_profile_text="# Perfil Comédia BR\nFoco em causos engraçados.",
                llm_provider=provider,
            )

            self.assertEqual(len(cuts), 1)
            cut = cuts[0]
            self.assertEqual(cut["cut_format"], "video_cut")
            self.assertEqual(cut["duration"], 660.0)
            self.assertEqual(cut["youtube_title"], "O DIA QUE EU PERDI O VOO POR CAUSA DE UM CAFÉ")
            self.assertIn("portão de embarque", cut["hook"])
            self.assertIn("Perfil Comédia BR", provider.calls[0]["system_prompt"])

    def test_video_cut_adapts_duration_bounds_for_short_10min_source(self) -> None:
        # 10-minute source video: standard 5-25 min would reject 3-4 min thematic cuts
        segments = _make_segments(600, step=30)
        provider = FakeLLMProvider(
            [
                {
                    "cuts": [
                        {
                            "start": 10.0,
                            "end": 220.0,
                            "label": "story",
                            "score": 8,
                            "title": "Primeiro tema completo",
                            "youtube_title": "A HISTÓRIA QUE ABRIU O EPISÓDIO",
                            "hook": "Tudo começou quando...",
                            "description": "Primeiro bloco temático do vídeo.",
                            "reason": "Assunto fechado e envolvente.",
                        },
                        {
                            "start": 240.0,
                            "end": 540.0,
                            "label": "funny",
                            "score": 9,
                            "title": "Segundo tema completo",
                            "youtube_title": "O FINAL MAIS INESPERADO",
                            "hook": "E aí ninguém esperava isso...",
                            "description": "Segundo bloco temático do vídeo.",
                            "reason": "Punchline forte no final.",
                        },
                    ]
                }
            ],
            supports_full_transcript=True,
        )

        with tempfile.TemporaryDirectory() as tmp:
            _, cuts = analyze_transcript(
                segments=segments,
                output_dir=Path(tmp),
                output_mode="video_cut",
                video_cut_min_duration=300.0,
                video_cut_max_duration=1500.0,
                llm_provider=provider,
            )

            self.assertEqual(len(cuts), 2)
            self.assertTrue(all(c["cut_format"] == "video_cut" for c in cuts))
            self.assertEqual(cuts[0]["duration"], 210.0)
            self.assertEqual(cuts[1]["duration"], 300.0)

    def test_both_mode_keeps_short_inside_video_cut_without_cross_format_dedup(self) -> None:
        segments = _make_segments(600, step=30)
        provider = FakeLLMProvider(
            [
                # video_cut call
                {
                    "cuts": [
                        {
                            "start": 30.0,
                            "end": 390.0,
                            "label": "story",
                            "score": 9,
                            "title": "Bloco completo",
                            "youtube_title": "BLOCO COMPLETO DO PODCAST",
                            "hook": "Olha essa história...",
                            "description": "Bloco longo.",
                            "reason": "Completo.",
                        }
                    ]
                },
                # short calls (for 600s with 240s window / 30s overlap -> 3 chunks)
                {
                    "cuts": [
                        {
                            "start": 100.0,
                            "end": 165.0,
                            "label": "funny",
                            "score": 9,
                            "title": "Punchline rápida",
                            "youtube_title": "A PIADA QUE QUEBROU A MESA #Shorts",
                            "hook": "Ele falou isso sério?!",
                            "description": "Momento mais engraçado.",
                            "reason": "Short viral dentro do bloco.",
                        }
                    ]
                },
                {"cuts": []},
                {"cuts": []},
            ],
            supports_full_transcript=True,
        )

        with tempfile.TemporaryDirectory() as tmp:
            _, cuts = analyze_transcript(
                segments=segments,
                output_dir=Path(tmp),
                output_mode="both",
                short_min_duration=30.0,
                short_max_duration=179.0,
                framing_mode="blur_background",
                llm_provider=provider,
            )

            formats = [c["cut_format"] for c in cuts]
            self.assertIn("video_cut", formats)
            self.assertIn("short", formats)
            short_cut = next(c for c in cuts if c["cut_format"] == "short")
            self.assertEqual(short_cut["framing_mode"], "blur_background")
            self.assertEqual(short_cut["duration"], 65.0)


if __name__ == "__main__":
    unittest.main()
