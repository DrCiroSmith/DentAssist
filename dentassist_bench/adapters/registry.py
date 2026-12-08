"""Config-driven model registry mapping configs/models.yaml to adapters."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import httpx
import yaml

from dentassist_bench.adapters.base import ClinicalModelAdapter, ModelSpec
from dentassist_bench.adapters.edge_stub_spec import EdgeStubSpecAdapter
from dentassist_bench.adapters.hf_inference_api import HFInferenceAPIAdapter
from dentassist_bench.adapters.litellm_openai import LiteLLMOpenAIAdapter
from dentassist_bench.adapters.vertex_ai_endpoint import VertexAIEndpointAdapter

ADAPTER_FACTORIES: dict[str, type[ClinicalModelAdapter]] = {
    "litellm_openai": LiteLLMOpenAIAdapter,
    "hf_inference_api": HFInferenceAPIAdapter,
    "vertex_ai_endpoint": VertexAIEndpointAdapter,
    "edge_stub_spec": EdgeStubSpecAdapter,
}


class ModelRegistry:
    """Loads configs/models.yaml and builds ClinicalModelAdapter instances."""

    def __init__(self, default_model: str, specs: dict[str, ModelSpec]) -> None:
        self.default_model = default_model
        self.specs = specs

    def list_models(self) -> list[str]:
        return sorted(self.specs.keys())

    def get_spec(self, name: str | None = None) -> ModelSpec:
        key = name or self.default_model
        if key not in self.specs:
            available = ", ".join(self.list_models())
            raise KeyError(f"Unknown model {key!r}. Available: {available}")
        return self.specs[key]

    def create_adapter(
        self,
        name: str | None = None,
        http_client: httpx.Client | None = None,
    ) -> ClinicalModelAdapter:
        spec = self.get_spec(name)
        factory = ADAPTER_FACTORIES.get(spec.adapter)
        if factory is None:
            supported = ", ".join(sorted(ADAPTER_FACTORIES.keys()))
            raise ValueError(
                f"Unsupported adapter {spec.adapter!r} for model {spec.name!r}. "
                f"Supported: {supported}"
            )
        if spec.adapter == "edge_stub_spec":
            return factory(spec)
        return factory(spec, http_client=http_client)  # type: ignore[call-arg]


def load_registry(config_path: str | Path | None = None) -> ModelRegistry:
    """Load ModelRegistry from YAML config (defaults to configs/models.yaml)."""
    if config_path is None:
        repo_root = Path(__file__).resolve().parents[2]
        config_path = repo_root / "configs" / "models.yaml"
    else:
        config_path = Path(config_path)

    raw: dict[str, Any] = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    models_raw: dict[str, dict[str, Any]] = raw.get("models") or {}
    specs: dict[str, ModelSpec] = {}
    for name, cfg in models_raw.items():
        specs[name] = ModelSpec(
            name=name,
            adapter=str(cfg["adapter"]),
            model_id=str(cfg["model_id"]),
            base_url=os.path.expandvars(str(cfg["base_url"])) if cfg.get("base_url") else None,
            api_key_env=cfg.get("api_key_env"),
            location=cfg.get("location"),
            project_env=cfg.get("project_env"),
            endpoint_id_env=cfg.get("endpoint_id_env"),
            supports_tools=bool(cfg.get("supports_tools", True)),
            supports_vision=bool(cfg.get("supports_vision", False)),
            timeout_seconds=float(cfg.get("timeout_seconds", 60.0)),
            use_job_polling=bool(cfg.get("use_job_polling", False)),
            extra_headers=dict(cfg.get("extra_headers") or {}),
            notes=str(cfg.get("notes") or ""),
        )
    default_model = str(raw.get("default_model") or next(iter(specs), ""))
    return ModelRegistry(default_model=default_model, specs=specs)
