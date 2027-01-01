from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Iterable

from .config import ModelConfig


class ModelError(RuntimeError):
    pass


PROVIDER_PRESETS = {
    "openai": {"name": "OpenAI", "kind": "openai", "cost": "paid", "base": "https://api.openai.com/v1"},
    "anthropic": {"name": "Anthropic", "kind": "anthropic", "cost": "paid", "base": "https://api.anthropic.com"},
    "google": {"name": "Google Gemini", "kind": "google", "cost": "free tier / paid", "base": "https://generativelanguage.googleapis.com"},
    "openrouter": {"name": "OpenRouter", "kind": "openai", "cost": "free and paid", "base": "https://openrouter.ai/api/v1"},
    "groq": {"name": "Groq", "kind": "openai", "cost": "free tier / paid", "base": "https://api.groq.com/openai/v1"},
    "mistral": {"name": "Mistral AI", "kind": "openai", "cost": "free tier / paid", "base": "https://api.mistral.ai/v1"},
    "deepseek": {"name": "DeepSeek", "kind": "openai", "cost": "paid", "base": "https://api.deepseek.com"},
    "xai": {"name": "xAI", "kind": "openai", "cost": "paid", "base": "https://api.x.ai/v1"},
    "together": {"name": "Together AI", "kind": "openai", "cost": "free trial / paid", "base": "https://api.together.xyz/v1"},
    "fireworks": {"name": "Fireworks AI", "kind": "openai", "cost": "free trial / paid", "base": "https://api.fireworks.ai/inference/v1"},
    "cohere": {"name": "Cohere", "kind": "openai", "cost": "trial / paid", "base": "https://api.cohere.com/v1"},
    "huggingface": {"name": "Hugging Face", "kind": "openai", "cost": "free serverless / paid", "base": "https://router.huggingface.co/v1"},
    "azure": {"name": "Azure OpenAI", "kind": "openai", "cost": "paid", "base": None},
    "perplexity": {"name": "Perplexity", "kind": "openai", "cost": "paid", "base": "https://api.perplexity.ai"},
    "github": {"name": "GitHub Models", "kind": "openai", "cost": "free preview / paid", "base": "https://models.github.ai/inference"},
    "cerebras": {"name": "Cerebras", "kind": "openai", "cost": "free tier / paid", "base": "https://api.cerebras.ai/v1"},
    "sambanova": {"name": "SambaNova", "kind": "openai", "cost": "free tier / paid", "base": "https://api.sambanova.ai/v1"},
    "replicate": {"name": "Replicate", "kind": "openai", "cost": "free credits / paid", "base": "https://api.replicate.com/v1"},
    "ollama": {"name": "Ollama", "kind": "openai", "cost": "free / local", "base": "http://localhost:11434/v1"},
    "lmstudio": {"name": "LM Studio", "kind": "openai", "cost": "free / local", "base": "http://localhost:1234/v1"},
    "custom": {"name": "Custom OpenAI-compatible", "kind": "openai", "cost": "provider-dependent", "base": None},
}


def provider_presets() -> dict:
    return PROVIDER_PRESETS


class OpenAICompatibleModel:
    def __init__(self, config: ModelConfig) -> None:
        if not config.configured:
            raise ModelError(config_error(config.provider))
        self.config = config
        preset = PROVIDER_PRESETS.get(config.provider)
        self.base = (
            config.api_base
            or (preset.get("base") if preset else None)
        )
        if not self.base:
            raise ModelError(
                f"Provider '{config.provider}' requires FORGECODE_API_BASE."
            )

    def complete(self, system: str, messages: Iterable[dict[str, str]]) -> str:
        url = self.base.rstrip("/") + "/chat/completions"
        payload = {
            "model": self.config.model,
            "messages": [{"role": "system", "content": system}, *messages],
            "temperature": 0.1,
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.api_key or 'not-set'}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ModelError(f"Model API returned HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ModelError(f"Could not reach model API: {exc.reason}") from exc
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelError("Model API returned an unexpected response") from exc


class AnthropicModel:
    def __init__(self, config: ModelConfig) -> None:
        if not config.configured:
            raise ModelError(config_error(config.provider))
        self.config = config

    def complete(self, system: str, messages: Iterable[dict[str, str]]) -> str:
        url = (self.config.api_base or PROVIDER_PRESETS["anthropic"]["base"]).rstrip("/") + "/v1/messages"
        payload = {
            "model": self.config.model,
            "system": system,
            "messages": list(messages),
            "max_tokens": 4096,
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.config.api_key or "",
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        data = _open_json(request, self.config.timeout)
        try:
            return "".join(
                block["text"]
                for block in data["content"]
                if block.get("type") == "text"
            )
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelError("Anthropic API returned an unexpected response") from exc


class GoogleModel:
    def __init__(self, config: ModelConfig) -> None:
        if not config.configured:
            raise ModelError(config_error(config.provider))
        self.config = config

    def complete(self, system: str, messages: Iterable[dict[str, str]]) -> str:
        base = (self.config.api_base or PROVIDER_PRESETS["google"]["base"]).rstrip("/")
        model = self.config.model
        url = f"{base}/v1beta/models/{model}:generateContent?key={self.config.api_key}"
        contents = []
        for message in messages:
            role = "model" if message["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": message["content"]}]})
        payload = {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.1},
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        data = _open_json(request, self.config.timeout)
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelError("Google Gemini API returned an unexpected response") from exc


def _open_json(request: urllib.request.Request, timeout: int) -> dict:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise ModelError(f"Model API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise ModelError(f"Could not reach model API: {exc.reason}") from exc


def config_error(provider: str) -> str:
    if provider in {"ollama", "lmstudio"}:
        return f"Set FORGECODE_MODEL for the local {provider} provider."
    if provider == "custom":
        return "Set FORGECODE_API_BASE and FORGECODE_MODEL for a custom provider."
    if provider == "azure":
        return "Set FORGECODE_API_BASE and FORGECODE_MODEL for Azure OpenAI."
    return f"Set FORGECODE_API_KEY and FORGECODE_MODEL for {provider}."


def create_model(config: ModelConfig):
    preset = PROVIDER_PRESETS.get(config.provider)
    if not preset:
        raise ModelError(
            f"Unknown provider '{config.provider}'. Use FORGECODE_PROVIDER=custom "
            "or one of: " + ", ".join(sorted(PROVIDER_PRESETS))
        )
    kind = preset["kind"]
    if kind == "anthropic":
        return AnthropicModel(config)
    if kind == "google":
        return GoogleModel(config)
    return OpenAICompatibleModel(config)


class RetryModel:
    def __init__(self, model, retries: int = 2) -> None:
        self.model = model
        self.retries = max(0, retries)

    def complete(self, system: str, messages: Iterable[dict[str, str]]) -> str:
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                return self.model.complete(system, messages)
            except ModelError as exc:
                last_error = exc
        raise ModelError(f"Model failed after {self.retries + 1} attempt(s): {last_error}")
