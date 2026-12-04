"""Edge mobile C++/LiteRT-LM interface specification stub (zero local weights)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from dentassist_bench.adapters.base import (
    AdapterResponse,
    ClinicalModelAdapter,
    ModelSpec,
)


EDGE_LITERT_LM_CONTRACT = {
    "architecture": "DentAssist Mobile C++17 / LiteRT-LM FFI",
    "ffi_header": "ffi/mlc_llm_bridge.h",
    "air_gap_gate": "dentassist_is_offline_verified()",
    "memory_sanitization": "dentassist_secure_wipe_buffer(ptr, len)",
    "target_artifact_format": ".litertlm (INT4 quantized, ~2.0 GB on-device only)",
    "laptop_gpu_watts": 0,
    "weights_downloaded_on_host": False,
}


class EdgeStubSpecAdapter(ClinicalModelAdapter):
    """Documents the mobile C++/LiteRT-LM contract without downloading weights."""

    def __init__(self, spec: ModelSpec) -> None:
        super().__init__(spec)

    def _stub_response(self, capability: str, prompt: str) -> AdapterResponse:
        payload = {
            "mode": "EDGE_STUB_SPEC",
            "capability": capability,
            "model_id": self.spec.model_id,
            "contract": EDGE_LITERT_LM_CONTRACT,
            "prompt_preview": prompt[:120],
        }
        return AdapterResponse(
            text=json.dumps(payload, indent=2),
            model_id=self.spec.model_id,
            adapter_type=self.spec.adapter,
            status="EDGE_STUB",
        )

    def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> AdapterResponse:
        return self._stub_response("generate_text", prompt)

    def generate_with_tools(
        self,
        prompt: str,
        tools: list[dict[str, Any]],
        tool_executor: Callable[[str, dict[str, Any]], Any],
        system_prompt: str | None = None,
        max_rounds: int = 4,
    ) -> AdapterResponse:
        return self._stub_response("generate_with_tools", prompt)

    def analyze_image(
        self,
        image_path_or_bytes: str | Path | bytes,
        prompt: str,
        system_prompt: str | None = None,
    ) -> AdapterResponse:
        return self._stub_response("analyze_image", prompt)
