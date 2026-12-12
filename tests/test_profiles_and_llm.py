from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error

from src.llm_provider import GeminiProvider, OllamaProvider, OpenRouterProvider, create_llm_provider
from src.profiles import list_editorial_profiles, load_editorial_profile


class TestEditorialProfilesAndLLMProvider(unittest.TestCase):
    def test_lists_and_loads_markdown_editorial_profiles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profiles_dir = Path(tmp)
            (profiles_dir / "podcast-comedia-br.md").write_text(
                "# Podcast & Comédia Brasil\n\nHistórias leves e punchlines rápidas.\n",
                encoding="utf-8",
            )
            (profiles_dir / "tech-deep-dive.md").write_text(
                "# Tech Deep Dive\n\nAnálises técnicas.\n",
                encoding="utf-8",
            )

            profiles = list_editorial_profiles(profiles_dir)
            self.assertEqual([p.slug for p in profiles], ["podcast-comedia-br", "tech-deep-dive"])
            self.assertEqual(profiles[0].title, "Podcast & Comédia Brasil")

            loaded = load_editorial_profile("podcast-comedia-br", profiles_dir)
            self.assertIn("Histórias leves", loaded.content)

    def test_load_editorial_profile_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                load_editorial_profile("../secrets", Path(tmp))

    def test_ollama_provider_sends_schema_and_parses_json_response(self) -> None:
        captured: dict[str, object] = {}

        def fake_transport(url: str, headers: dict[str, str], payload: dict[str, object], timeout: int) -> dict[str, object]:
            captured["url"] = url
            captured["payload"] = payload
            return {
                "message": {
                    "content": json.dumps({"cuts": [{"start": 10.0, "end": 55.0}]})
                }
            }

        provider = create_llm_provider(
            "ollama",
            model="gemma3:12b",
            ollama_host="http://localhost:11434",
            http_post=fake_transport,
        )
        self.assertIsInstance(provider, OllamaProvider)
        result = provider.generate_json(
            system_prompt="System rules",
            user_prompt="Transcript here",
            schema={"type": "object"},
        )
        self.assertEqual(captured["url"], "http://localhost:11434/api/chat")
        self.assertEqual(result["cuts"][0]["start"], 10.0)

    def test_gemini_provider_formats_request_and_parses_json_candidate(self) -> None:
        captured: dict[str, object] = {}

        def fake_transport(url: str, headers: dict[str, str], payload: dict[str, object], timeout: int) -> dict[str, object]:
            captured["url"] = url
            captured["headers"] = headers
            captured["payload"] = payload
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": json.dumps({"cuts": [{"start": 100.0, "end": 420.0}]})}
                            ]
                        }
                    }
                ]
            }

        provider = create_llm_provider(
            "gemini",
            model="gemini-2.5-flash",
            gemini_api_key="test-key-123",
            http_post=fake_transport,
        )
        self.assertIsInstance(provider, GeminiProvider)
        result = provider.generate_json(
            system_prompt="System rules",
            user_prompt="Transcript here",
            schema={"type": "object"},
        )
        self.assertIn("gemini-2.5-flash:generateContent", str(captured["url"]))
        self.assertEqual(captured["headers"]["x-goog-api-key"], "test-key-123")
        self.assertEqual(result["cuts"][0]["end"], 420.0)

    def test_gemini_provider_requires_api_key(self) -> None:
        with self.assertRaises(ValueError):
            create_llm_provider("gemini", model="gemini-2.5-flash", gemini_api_key="")

    def test_openrouter_provider_avoids_unsupported_free_params_and_parses_fenced_json(self) -> None:
        captured: dict[str, object] = {}

        def fake_transport(url: str, headers: dict[str, str], payload: dict[str, object], timeout: int) -> dict[str, object]:
            captured["url"] = url
            captured["headers"] = headers
            captured["payload"] = payload
            return {
                "choices": [
                    {
                        "message": {
                            "content": '```json\n{"cuts": [{"start": 12.0, "end": 75.0}]}\n```'
                        }
                    }
                ]
            }

        provider = create_llm_provider(
            "openrouter",
            model="meta-llama/llama-3.3-70b-instruct:free",
            openrouter_api_key="or-key-123",
            openrouter_base_url="https://openrouter.ai/api/v1/chat/completions/",
            http_post=fake_transport,
        )
        self.assertIsInstance(provider, OpenRouterProvider)
        result = provider.generate_json(
            system_prompt="System rules",
            user_prompt="Transcript here",
            schema={"type": "object"},
        )
        self.assertEqual(captured["url"], "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(captured["headers"]["Authorization"], "Bearer or-key-123")
        payload = captured["payload"]
        assert isinstance(payload, dict)
        roles = [m["role"] for m in payload["messages"]]
        self.assertEqual(roles, ["system", "user"])
        for forbidden in ("stream_options", "tools", "tool_choice", "parallel_tool_calls", "reasoning", "thinking"):
            self.assertNotIn(forbidden, payload)
        self.assertEqual(result["cuts"][0]["end"], 75.0)

    def test_openrouter_provider_retries_without_response_format_on_free_500(self) -> None:
        calls: list[dict[str, object]] = []

        def fake_transport(url: str, headers: dict[str, str], payload: dict[str, object], timeout: int) -> dict[str, object]:
            calls.append(dict(payload))
            if "response_format" in payload:
                raise urllib.error.HTTPError(
                    url,
                    500,
                    "Internal Server Error",
                    {},  # type: ignore[arg-type]
                    io.BytesIO(b'{"error":{"message":"Provider returned error"}}'),
                )
            return {
                "choices": [
                    {"message": {"content": json.dumps({"cuts": [{"start": 5.0, "end": 45.0}]})}}
                ]
            }

        provider = create_llm_provider(
            "openrouter",
            model="meta-llama/llama-3.3-70b-instruct:free",
            openrouter_api_key="or-key-123",
            http_post=fake_transport,
        )
        result = provider.generate_json(
            system_prompt="System rules",
            user_prompt="Transcript here",
            schema={"type": "object"},
        )
        self.assertEqual(len(calls), 2)
        self.assertIn("response_format", calls[0])
        self.assertNotIn("response_format", calls[1])
        self.assertEqual(result["cuts"][0]["start"], 5.0)

    def test_openrouter_provider_requires_api_key(self) -> None:
        with self.assertRaises(ValueError):
            create_llm_provider("openrouter", model="meta-llama/llama-3.3-70b-instruct:free", openrouter_api_key="")


if __name__ == "__main__":
    unittest.main()
