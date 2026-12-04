"""OpenAI-compatible cloud and LiteLLM proxy adapter (default 0-watt cloud route)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import httpx

from dentassist_bench.adapters.base import (
    AdapterResponse,
    ClinicalModelAdapter,
    ModelSpec,
    encode_image_base64,
    resolve_env_secret,
)


def _is_loopback_url(url: str | None) -> bool:
    if not url:
        return False
    host = (urlparse(url).hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "::1"}


class LiteLLMOpenAIAdapter(ClinicalModelAdapter):
    """Adapter for LiteLLM proxy (:4000) and OpenAI-compatible cloud endpoints."""

    def __init__(
        self,
        spec: ModelSpec,
        http_client: httpx.Client | None = None,
    ) -> None:
        super().__init__(spec)
        self._metrics_lock = threading.Lock()
        self.base_url = (spec.base_url or "http://127.0.0.1:4000/v1").rstrip("/")
        if http_client is not None:
            self._client = http_client
            self._owns_client = False
        else:
            # Bypass system HTTP proxy for local LiteLLM loopback traffic.
            trust_env = not _is_loopback_url(self.base_url)
            self._client = httpx.Client(
                timeout=spec.timeout_seconds,
                trust_env=trust_env,
                follow_redirects=True,
            )
            self._owns_client = True

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self.spec.extra_headers}
        token = resolve_env_secret(self.spec.api_key_env)
        if token:
            headers["Authorization"] = f"Bearer {token}"
        elif _is_loopback_url(self.base_url):
            headers["Authorization"] = "Bearer local-litellm-placeholder"
        return headers

    def _post_chat(self, payload: dict[str, Any]) -> tuple[dict[str, Any], float]:
        url = f"{self.base_url}/chat/completions"
        t0 = time.perf_counter()
        resp = self._client.post(url, headers=self._headers(), json=payload)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        with self._metrics_lock:
            self.live_http_calls += 1
            self.latencies_ms.append(elapsed_ms)
        resp.raise_for_status()
        return resp.json(), elapsed_ms

    def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> AdapterResponse:
        messages: list[dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": self.spec.model_id,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        try:
            data, latency_ms = self._post_chat(payload)
            choice = data["choices"][0]["message"]
            return AdapterResponse(
                text=choice.get("content") or "",
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                raw_usage=data.get("usage") or {},
                latency_ms=latency_ms,
                status="OK",
            )
        except Exception as exc:
            return AdapterResponse(
                text="",
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                status="ERROR",
                error=f"{type(exc).__name__}: {exc}",
            )

    def generate_with_tools(
        self,
        prompt: str,
        tools: list[dict[str, Any]],
        tool_executor: Callable[[str, dict[str, Any]], Any],
        system_prompt: str | None = None,
        max_rounds: int = 4,
    ) -> AdapterResponse:
        if not self.spec.supports_tools:
            return self.generate_text(prompt, system_prompt=system_prompt)

        messages: list[dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        recorded_calls: list[dict[str, Any]] = []
        total_latency = 0.0
        last_usage: dict[str, Any] = {}

        try:
            for _ in range(max_rounds):
                payload = {
                    "model": self.spec.model_id,
                    "messages": messages,
                    "tools": tools,
                    "tool_choice": "auto",
                    "temperature": 0.0,
                }
                data, latency_ms = self._post_chat(payload)
                total_latency += latency_ms
                last_usage = data.get("usage") or {}
                msg = data["choices"][0]["message"]
                tool_calls = msg.get("tool_calls") or []
                if not tool_calls:
                    return AdapterResponse(
                        text=msg.get("content") or "",
                        model_id=self.spec.model_id,
                        adapter_type=self.spec.adapter,
                        tool_calls=recorded_calls,
                        raw_usage=last_usage,
                        latency_ms=total_latency,
                        status="OK",
                    )

                messages.append(msg)
                for call in tool_calls:
                    fn = call.get("function", {})
                    name = fn.get("name", "")
                    raw_args = fn.get("arguments", "{}")
                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    result = tool_executor(name, args)
                    recorded_calls.append({"name": name, "arguments": args, "result": result})
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.get("id", f"call_{len(recorded_calls)}"),
                            "content": json.dumps(result),
                        }
                    )

            return AdapterResponse(
                text="",
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                tool_calls=recorded_calls,
                raw_usage=last_usage,
                latency_ms=total_latency,
                status="ERROR",
                error="Exceeded max_rounds without final assistant message",
            )
        except Exception as exc:
            return AdapterResponse(
                text="",
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                tool_calls=recorded_calls,
                latency_ms=total_latency,
                status="ERROR",
                error=f"{type(exc).__name__}: {exc}",
            )

    def analyze_image(
        self,
        image_path_or_bytes: str | Path | bytes,
        prompt: str,
        system_prompt: str | None = None,
    ) -> AdapterResponse:
        if not self.spec.supports_vision:
            return AdapterResponse(
                text="OOD_FAILURE: Configured model is text-only (supports_vision=false).",
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                status="OOD_FAILURE",
                error="Model does not support multimodal image input",
            )

        b64, mime = encode_image_base64(image_path_or_bytes)
        messages: list[dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ],
            }
        )
        try:
            data, latency_ms = self._post_chat(
                {"model": self.spec.model_id, "messages": messages, "temperature": 0.0}
            )
            msg = data["choices"][0]["message"]
            return AdapterResponse(
                text=msg.get("content") or "",
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                raw_usage=data.get("usage") or {},
                latency_ms=latency_ms,
                status="OK",
            )
        except Exception as exc:
            return AdapterResponse(
                text="",
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                status="OOD_FAILURE",
                error=f"{type(exc).__name__}: {exc}",
            )
