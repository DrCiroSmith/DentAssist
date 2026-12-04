"""Google Cloud Vertex AI Model Garden REST adapter for MedGemma 2/3/4."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Callable

import httpx

from dentassist_bench.adapters.base import (
    AdapterResponse,
    ClinicalModelAdapter,
    ModelSpec,
    encode_image_base64,
    resolve_env_secret,
)


class VertexAIEndpointAdapter(ClinicalModelAdapter):
    """REST adapter for Vertex AI Model Garden endpoints (predict / chat)."""

    def __init__(
        self,
        spec: ModelSpec,
        http_client: httpx.Client | None = None,
    ) -> None:
        super().__init__(spec)
        self._client = http_client or httpx.Client(timeout=spec.timeout_seconds)
        self._has_injected_client = http_client is not None

    def _endpoint_url(self) -> str:
        if self.spec.base_url:
            return self.spec.base_url.rstrip("/")
        location = self.spec.location or "us-central1"
        project = os.environ.get(self.spec.project_env or "GOOGLE_CLOUD_PROJECT", "PROJECT_ID")
        endpoint_id = os.environ.get(
            self.spec.endpoint_id_env or "VERTEX_MEDGEMMA_ENDPOINT_ID",
            "ENDPOINT_ID",
        )
        return (
            f"https://{location}-aiplatform.googleapis.com/v1/"
            f"projects/{project}/locations/{location}/endpoints/{endpoint_id}:predict"
        )

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self.spec.extra_headers}
        token = resolve_env_secret(self.spec.api_key_env or "GOOGLE_CLOUD_ACCESS_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _post_predict(self, instances: list[dict[str, Any]]) -> tuple[dict[str, Any], float]:
        t0 = time.perf_counter()
        self.live_http_calls += 1
        resp = self._client.post(
            self._endpoint_url(),
            headers=self._headers(),
            json={"instances": instances},
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.latencies_ms.append(elapsed_ms)
        resp.raise_for_status()
        return resp.json(), elapsed_ms

    @staticmethod
    def _extract_prediction_text(data: dict[str, Any]) -> str:
        preds = data.get("predictions") or []
        if not preds:
            return ""
        first = preds[0]
        if isinstance(first, str):
            return first
        if isinstance(first, dict):
            return str(first.get("content") or first.get("text") or first.get("output") or "")
        return json.dumps(first)

    def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> AdapterResponse:
        if not self._has_injected_client and not resolve_env_secret(
            self.spec.api_key_env or "GOOGLE_CLOUD_ACCESS_TOKEN"
        ):
            return AdapterResponse(
                text="",
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                status="ERROR",
                error=f"Missing required environment variable: {self.spec.api_key_env}",
            )
        combined = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
        try:
            data, latency_ms = self._post_predict(
                [{"prompt": combined, "temperature": temperature, "max_tokens": max_tokens}]
            )
            return AdapterResponse(
                text=self._extract_prediction_text(data),
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                raw_usage=data.get("metadata") or {},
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
        tool_desc = json.dumps([t.get("function", t) for t in tools], indent=2)
        augmented_prompt = (
            f"{prompt}\n\nAvailable tools (JSON schema):\n{tool_desc}\n"
            'If a tool is needed, respond with JSON: {"tool": "<name>", "arguments": {...}}.'
        )
        first = self.generate_text(augmented_prompt, system_prompt=system_prompt)
        if first.status != "OK":
            return first

        recorded_calls: list[dict[str, Any]] = []
        try:
            parsed = json.loads(first.text)
            if isinstance(parsed, dict) and "tool" in parsed:
                name = str(parsed["tool"])
                args = parsed.get("arguments") or {}
                result = tool_executor(name, args)
                recorded_calls.append({"name": name, "arguments": args, "result": result})
                followup = self.generate_text(
                    f"{prompt}\n\nTool {name} returned: {json.dumps(result)}\n"
                    "Provide your final clinical answer.",
                    system_prompt=system_prompt,
                )
                followup.tool_calls = recorded_calls
                return followup
        except json.JSONDecodeError:
            pass
        return first

    def analyze_image(
        self,
        image_path_or_bytes: str | Path | bytes,
        prompt: str,
        system_prompt: str | None = None,
    ) -> AdapterResponse:
        if not self.spec.supports_vision:
            return AdapterResponse(
                text="OOD_FAILURE: Configured Vertex AI model is text-only.",
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                status="OOD_FAILURE",
                error="Model does not support vision",
            )
        if not self._has_injected_client and not resolve_env_secret(
            self.spec.api_key_env or "GOOGLE_CLOUD_ACCESS_TOKEN"
        ):
            return AdapterResponse(
                text="",
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                status="ERROR",
                error=f"Missing required environment variable: {self.spec.api_key_env}",
            )
        b64, mime = encode_image_base64(image_path_or_bytes)
        combined = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
        try:
            data, latency_ms = self._post_predict(
                [{"prompt": combined, "image": {"bytesBase64Encoded": b64, "mimeType": mime}}]
            )
            return AdapterResponse(
                text=self._extract_prediction_text(data),
                model_id=self.spec.model_id,
                adapter_type=self.spec.adapter,
                raw_usage=data.get("metadata") or {},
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
