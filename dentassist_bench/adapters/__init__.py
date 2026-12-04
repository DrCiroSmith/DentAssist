"""Clinical model adapters for DentAssist and OralAgent-Bench."""

from dentassist_bench.adapters.base import (
    AdapterResponse,
    ClinicalModelAdapter,
    ModelSpec,
    resolve_env_secret,
)
from dentassist_bench.adapters.edge_stub_spec import EdgeStubSpecAdapter
from dentassist_bench.adapters.hf_inference_api import HFInferenceAPIAdapter
from dentassist_bench.adapters.litellm_openai import LiteLLMOpenAIAdapter
from dentassist_bench.adapters.registry import ADAPTER_FACTORIES, ModelRegistry, load_registry
from dentassist_bench.adapters.vertex_ai_endpoint import VertexAIEndpointAdapter

__all__ = [
    "ADAPTER_FACTORIES",
    "AdapterResponse",
    "ClinicalModelAdapter",
    "EdgeStubSpecAdapter",
    "HFInferenceAPIAdapter",
    "LiteLLMOpenAIAdapter",
    "ModelRegistry",
    "ModelSpec",
    "VertexAIEndpointAdapter",
    "load_registry",
    "resolve_env_secret",
]
