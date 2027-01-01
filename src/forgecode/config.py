from __future__ import annotations

import os
from dataclasses import dataclass


def _positive_int(name: str, default: int) -> int:
    try:
        return max(0 if name == "FORGECODE_RETRIES" else 1, int(os.getenv(name, str(default))))
    except ValueError:
        return default


@dataclass(frozen=True)
class ModelConfig:
    provider: str
    api_base: str | None
    api_key: str | None
    model: str | None
    timeout: int = 120
    retries: int = 2

    @classmethod
    def from_environment(cls, provider: str | None = None) -> "ModelConfig":
        selected = (
            provider
            or os.getenv("FORGECODE_PROVIDER")
            or "openai"
        ).strip().lower()
        return cls(
            provider=selected,
            api_base=os.getenv("FORGECODE_API_BASE"),
            api_key=os.getenv("FORGECODE_API_KEY"),
            model=os.getenv("FORGECODE_MODEL"),
            timeout=_positive_int("FORGECODE_TIMEOUT", 120),
            retries=_positive_int("FORGECODE_RETRIES", 2),
        )

    @property
    def configured(self) -> bool:
        if self.provider in {"ollama", "lmstudio"}:
            return bool(self.model)
        if self.provider in {"anthropic", "google", "bedrock"}:
            return bool(self.model and (self.api_key or os.getenv("AWS_REGION")))
        if self.provider == "custom":
            return bool(self.api_base and self.model)
        return bool(self.model and self.api_key)
