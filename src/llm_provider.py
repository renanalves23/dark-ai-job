from __future__ import annotations

from collections.abc import Callable
import json
import os
from typing import Any, Literal, Protocol
import urllib.error
import urllib.request

DEFAULT_OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
DEFAULT_OLLAMA_MODEL = "llama3.1:8b"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_OPENROUTER_BASE_URL = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
DEFAULT_OPENROUTER_MODEL = "meta-llama/llama-3.3-70b-instruct:free"

LLMProviderName = Literal["ollama", "gemini", "openrouter"]
HttpPostFn = Callable[[str, dict[str, str], dict[str, Any], int], dict[str, Any]]

RECOMMENDED_OLLAMA_MODELS: tuple[str, ...] = (
    "gemma3:12b",
    "qwen2.5:14b",
    "llama3.1:8b",
)

RECOMMENDED_GEMINI_MODELS: tuple[str, ...] = (
    "gemini-2.5-flash",
    "gemini-2.5-pro",
)

RECOMMENDED_OPENROUTER_MODELS: tuple[str, ...] = (
    "meta-llama/llama-3.3-70b-instruct:free",
    "deepseek/deepseek-chat-v3-0324:free",
    "google/gemini-2.5-flash",
)


def _default_http_post(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_seconds: int,
) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
        return json.loads(resp.read().decode("utf-8"))


def list_ollama_models(
    ollama_host: str = DEFAULT_OLLAMA_HOST,
    timeout_seconds: int = 3,
) -> list[str]:
    url = f"{ollama_host.rstrip('/')}/api/tags"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = data.get("models", [])
        return [str(m["name"]) for m in models if isinstance(m, dict) and m.get("name")]
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return []


class LLMProvider(Protocol):
    name: LLMProviderName
    model: str
    supports_full_transcript: bool

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]: ...


class OllamaProvider:
    name: LLMProviderName = "ollama"
    supports_full_transcript: bool = False

    def __init__(
        self,
        model: str = DEFAULT_OLLAMA_MODEL,
        ollama_host: str = DEFAULT_OLLAMA_HOST,
        timeout_seconds: int = 180,
        http_post: HttpPostFn | None = None,
    ) -> None:
        self.model = model
        self.ollama_host = ollama_host
        self.timeout_seconds = timeout_seconds
        self._http_post = http_post or _default_http_post

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        url = f"{self.ollama_host.rstrip('/')}/api/chat"
        payload = {
            "model": self.model,
            "stream": False,
            "format": schema,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            data = self._http_post(url, {}, payload, self.timeout_seconds)
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Could not reach Ollama at {url}. Make sure Ollama is running and model '{self.model}' is pulled."
            ) from exc

        content = data.get("message", {}).get("content", "{}")
        parsed = json.loads(content) if isinstance(content, str) else content
        return parsed if isinstance(parsed, dict) else {}


class GeminiProvider:
    name: LLMProviderName = "gemini"
    supports_full_transcript: bool = True

    def __init__(
        self,
        model: str = DEFAULT_GEMINI_MODEL,
        api_key: str | None = None,
        timeout_seconds: int = 180,
        http_post: HttpPostFn | None = None,
    ) -> None:
        resolved_key = (api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()
        if not resolved_key:
            raise ValueError(
                "GEMINI_API_KEY is required when using the 'gemini' LLM provider."
            )
        self.model = model or DEFAULT_GEMINI_MODEL
        self._api_key = resolved_key
        self.timeout_seconds = timeout_seconds
        self._http_post = http_post or _default_http_post

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        headers = {"x-goog-api-key": self._api_key}
        payload = {
            "systemInstruction": {
                "parts": [{"text": system_prompt}],
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": user_prompt}],
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
            },
        }
        try:
            data = self._http_post(url, headers, payload, self.timeout_seconds)
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Could not reach Gemini API for model '{self.model}': {exc}"
            ) from exc

        candidates = data.get("candidates", [])
        if not candidates:
            return {}
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict)).strip()
        if not text:
            return {}
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}


def _parse_json_object_text(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, tolerating markdown code fences."""
    text = raw_text.strip()
    if not text:
        return {}
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            return {}
        parsed = json.loads(text[start : end + 1])
    return parsed if isinstance(parsed, dict) else {}


def _normalize_openrouter_base_url(base_url: str) -> str:
    clean = (base_url or "https://openrouter.ai/api/v1").strip().rstrip("/")
    if clean.endswith("/chat/completions"):
        clean = clean[: -len("/chat/completions")].rstrip("/")
    return clean


class OpenRouterProvider:
    name: LLMProviderName = "openrouter"
    supports_full_transcript: bool = True

    def __init__(
        self,
        model: str = DEFAULT_OPENROUTER_MODEL,
        api_key: str | None = None,
        base_url: str = DEFAULT_OPENROUTER_BASE_URL,
        timeout_seconds: int = 180,
        http_post: HttpPostFn | None = None,
    ) -> None:
        resolved_key = (
            api_key if api_key is not None else os.environ.get("OPENROUTER_API_KEY", "")
        ).strip()
        if not resolved_key:
            raise ValueError(
                "OPENROUTER_API_KEY is required when using the 'openrouter' LLM provider."
            )
        self.model = (model or DEFAULT_OPENROUTER_MODEL).strip() or DEFAULT_OPENROUTER_MODEL
        self._api_key = resolved_key
        self.base_url = _normalize_openrouter_base_url(base_url)
        self.timeout_seconds = timeout_seconds
        self._http_post = http_post or _default_http_post

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Cuts Maker AI",
        }
        schema_note = (
            f"\n\nReturn ONLY a valid JSON object matching this JSON Schema:\n{json.dumps(schema, ensure_ascii=False)}"
            if schema
            else ""
        )
        base_payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": f"{system_prompt}{schema_note}"},
                {"role": "user", "content": user_prompt},
            ],
        }
        payload_with_format = {
            **base_payload,
            "response_format": {"type": "json_object"},
        }

        data: dict[str, Any]
        try:
            data = self._http_post(url, headers, payload_with_format, self.timeout_seconds)
        except urllib.error.HTTPError as exc:
            # Many :free upstream providers fail with 400/422/500 when response_format is sent.
            if exc.code in {400, 422, 500, 502, 503}:
                try:
                    data = self._http_post(url, headers, base_payload, self.timeout_seconds)
                except urllib.error.HTTPError as retry_exc:
                    body = retry_exc.read().decode("utf-8", errors="replace")[:500]
                    raise RuntimeError(
                        f"OpenRouter API error ({retry_exc.code}) for model '{self.model}': {body or retry_exc.reason}"
                    ) from retry_exc
                except urllib.error.URLError as retry_exc:
                    raise RuntimeError(
                        f"Could not reach OpenRouter API for model '{self.model}': {retry_exc}"
                    ) from retry_exc
            else:
                body = exc.read().decode("utf-8", errors="replace")[:500]
                raise RuntimeError(
                    f"OpenRouter API error ({exc.code}) for model '{self.model}': {body or exc.reason}"
                ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Could not reach OpenRouter API for model '{self.model}': {exc}"
            ) from exc

        choices = data.get("choices", [])
        if not choices or not isinstance(choices, list):
            return {}
        message = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
        content = message.get("content", "")
        if isinstance(content, list):
            text = "".join(
                str(part.get("text", "")) for part in content if isinstance(part, dict)
            )
        else:
            text = str(content or "")
        return _parse_json_object_text(text)


def create_llm_provider(
    provider_name: LLMProviderName = "ollama",
    *,
    model: str | None = None,
    ollama_host: str = DEFAULT_OLLAMA_HOST,
    gemini_api_key: str | None = None,
    openrouter_api_key: str | None = None,
    openrouter_base_url: str = DEFAULT_OPENROUTER_BASE_URL,
    timeout_seconds: int = 180,
    http_post: HttpPostFn | None = None,
) -> LLMProvider:
    if provider_name == "ollama":
        return OllamaProvider(
            model=model or DEFAULT_OLLAMA_MODEL,
            ollama_host=ollama_host,
            timeout_seconds=timeout_seconds,
            http_post=http_post,
        )
    if provider_name == "gemini":
        return GeminiProvider(
            model=model or DEFAULT_GEMINI_MODEL,
            api_key=gemini_api_key,
            timeout_seconds=timeout_seconds,
            http_post=http_post,
        )
    if provider_name == "openrouter":
        return OpenRouterProvider(
            model=model or DEFAULT_OPENROUTER_MODEL,
            api_key=openrouter_api_key,
            base_url=openrouter_base_url,
            timeout_seconds=timeout_seconds,
            http_post=http_post,
        )
    raise ValueError(f"Unsupported LLM provider: '{provider_name}'")
