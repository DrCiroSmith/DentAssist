"""Base clinical model adapter interface and secret-safe configuration types."""

from __future__ import annotations

import base64
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


@dataclass(frozen=True)
class ModelSpec:
    """Declarative model specification loaded from configs/models.yaml."""

    name: str
    adapter: str
    model_id: str
    base_url: str | None = None
    api_key_env: str | None = None
    location: str | None = None
    project_env: str | None = None
    endpoint_id_env: str | None = None
    supports_tools: bool = True
    supports_vision: bool = False
    timeout_seconds: float = 60.0
    use_job_polling: bool = False
    extra_headers: dict[str, str] = field(default_factory=dict)
    notes: str = ""

    def __repr__(self) -> str:
        return (
            f"ModelSpec(name={self.name!r}, adapter={self.adapter!r}, "
            f"model_id={self.model_id!r}, api_key_env={self.api_key_env!r})"
        )


@dataclass
class AdapterResponse:
    """Normalized response returned by every ClinicalModelAdapter."""

    text: str
    model_id: str
    adapter_type: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    raw_usage: dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0
    status: str = "OK"
    error: str | None = None


# Output budget for no-tool text arms. Reasoning models spend most of a 1024-token
# budget on hidden reasoning and return empty content (finish_reason == "length"),
# which would score a token-budget artifact instead of clinical accuracy.
REASONING_TEXT_MAX_TOKENS = 16384


def resolve_env_secret(env_var_name: str | None) -> str | None:
    """Read an API token strictly from os.environ by variable name.

    Never reads .env files from disk and never logs secret values.
    """
    if not env_var_name or env_var_name.upper() == "NONE":
        return None
    val = os.environ.get(env_var_name)
    return val if val else None


def encode_image_base64(image_path_or_bytes: str | Path | bytes) -> tuple[str, str]:
    """Return (base64_str, mime_type) for a local image path or raw bytes."""
    if isinstance(image_path_or_bytes, (str, Path)):
        path = Path(image_path_or_bytes)
        raw = path.read_bytes()
        suffix = path.suffix.lower()
        mime = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }.get(suffix, "image/png")
    else:
        raw = bytes(image_path_or_bytes)
        mime = "image/png"
    return base64.b64encode(raw).decode("ascii"), mime


class ClinicalModelAdapter(ABC):
    """Unified cloud-API-first interface for clinical language and vision models."""

    def __init__(self, spec: ModelSpec) -> None:
        self.spec = spec
        self.live_http_calls: int = 0
        self.latencies_ms: list[float] = []

    @abstractmethod
    def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> AdapterResponse:
        """Generate a text response for a clinical prompt."""

    @abstractmethod
    def generate_with_tools(
        self,
        prompt: str,
        tools: list[dict[str, Any]],
        tool_executor: Callable[[str, dict[str, Any]], Any],
        system_prompt: str | None = None,
        max_rounds: int = 4,
    ) -> AdapterResponse:
        """Run a tool-calling loop using sandboxed Python tool definitions."""

    @abstractmethod
    def analyze_image(
        self,
        image_path_or_bytes: str | Path | bytes,
        prompt: str,
        system_prompt: str | None = None,
    ) -> AdapterResponse:
        """Analyze a base64-encoded image with a clinical prompt."""
