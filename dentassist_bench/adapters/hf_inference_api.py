"""Hugging Face Inference API adapter for MedGemma 2 and future MedGemma 3/4."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import httpx

from dentassist_bench.adapters.base import (
    AdapterResponse,
    ModelSpec,
    resolve_env_secret,
)
from dentassist_bench.adapters.litellm_openai import LiteLLMOpenAIAdapter


class HFInferenceAPIAdapter(LiteLLMOpenAIAdapter):
    """Serverless/Dedicated HTTPS adapter for Hugging Face Inference API."""

    DEFAULT_ROUTER_URL = "https://router.huggingface.co/v1"

    def __init__(
        self,
        spec: ModelSpec,
        http_client: httpx.Client | None = None,
    ) -> None:
        normalized_base = (spec.base_url or self.DEFAULT_ROUTER_URL).rstrip("/")
        if normalized_base.endswith("/chat/completions"):
            normalized_base = normalized_base[: -len("/chat/completions")]
        updated_spec = ModelSpec(
            name=spec.name,
            adapter=spec.adapter,
            model_id=spec.model_id,
            base_url=normalized_base,
            api_key_env=spec.api_key_env or "HF_TOKEN",
            supports_tools=spec.supports_tools,
            supports_vision=spec.supports_vision,
            timeout_seconds=spec.timeout_seconds,
            extra_headers=spec.extra_headers,
            notes=spec.notes,
        )
        super().__init__(updated_spec, http_client=http_client)
        self._has_injected_client = http_client is not None

    def _missing_token_response(self) -> AdapterResponse:
        env_name = self.spec.api_key_env or "HF_TOKEN"
        return AdapterResponse(
            text="",
            model_id=self.spec.model_id,
            adapter_type=self.spec.adapter,
            status="ERROR",
            error=f"Missing required environment variable: {env_name}",
        )

    def _require_token_or_mock(self) -> bool:
        if self._has_injected_client:
            return True
        return resolve_env_secret(self.spec.api_key_env) is not None

    def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> AdapterResponse:
        if not self._require_token_or_mock():
            return self._missing_token_response()
        return super().generate_text(
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def generate_with_tools(
        self,
        prompt: str,
        tools: list[dict[str, Any]],
        tool_executor: Callable[[str, dict[str, Any]], Any],
        system_prompt: str | None = None,
        max_rounds: int = 4,
    ) -> AdapterResponse:
        if not self._require_token_or_mock():
            return self._missing_token_response()
        return super().generate_with_tools(
            prompt=prompt,
            tools=tools,
            tool_executor=tool_executor,
            system_prompt=system_prompt,
            max_rounds=max_rounds,
        )

    def analyze_image(
        self,
        image_path_or_bytes: str | Path | bytes,
        prompt: str,
        system_prompt: str | None = None,
    ) -> AdapterResponse:
        if not self._require_token_or_mock():
            return self._missing_token_response()
        return super().analyze_image(
            image_path_or_bytes=image_path_or_bytes,
            prompt=prompt,
            system_prompt=system_prompt,
        )
