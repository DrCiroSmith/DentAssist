"""Unit tests for ClinicalModelAdapter and config-driven ModelRegistry."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from dentassist_bench.adapters import (
    EdgeStubSpecAdapter,
    HFInferenceAPIAdapter,
    LiteLLMOpenAIAdapter,
    VertexAIEndpointAdapter,
    load_registry,
    resolve_env_secret,
)
from dentassist_bench.adapters.base import ModelSpec


def _mock_openai_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_registry_loads_default_and_supports_zero_code_model_addition(tmp_path: Path) -> None:
    reg = load_registry()
    assert reg.default_model == "nim-main"
    assert "medgemma-2-e4b" in reg.list_models()
    assert "medgemma-2-26b-moe" in reg.list_models()
    assert "medgemma-2-vertex" in reg.list_models()
    assert "dentassist-edge-stub" in reg.list_models()

    # Adding a brand-new model (medgemma-5) in YAML requires zero Python edits.
    custom_yaml = tmp_path / "models.yaml"
    custom_yaml.write_text(
        "default_model: medgemma-5\n"
        "models:\n"
        "  medgemma-5:\n"
        "    adapter: hf_inference_api\n"
        "    model_id: google/medgemma-5-it\n"
        "    api_key_env: HF_TOKEN\n",
        encoding="utf-8",
    )
    custom_reg = load_registry(custom_yaml)
    adapter = custom_reg.create_adapter("medgemma-5")
    assert isinstance(adapter, HFInferenceAPIAdapter)
    assert adapter.spec.model_id == "google/medgemma-5-it"


def test_secret_never_leaked_in_repr_or_missing_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_DENTASSIST_SECRET", "super-secret-value-123")
    spec = ModelSpec(
        name="test",
        adapter="litellm_openai",
        model_id="nim-main",
        api_key_env="TEST_DENTASSIST_SECRET",
    )
    assert "super-secret-value-123" not in repr(spec)
    assert resolve_env_secret("TEST_DENTASSIST_SECRET") == "super-secret-value-123"
    assert resolve_env_secret("NONE") is None


def test_litellm_openai_text_and_tool_loop() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = json.loads(request.content)
        if "tools" in body and calls["n"] == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "add",
                                            "arguments": json.dumps({"a": 2, "b": 3}),
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": "Result is 5"}}],
                "usage": {"total_tokens": 12},
            },
        )

    spec = ModelSpec(
        name="nim-main",
        adapter="litellm_openai",
        model_id="nim-main",
        base_url="http://127.0.0.1:4000/v1",
        supports_tools=True,
        supports_vision=False,
    )
    adapter = LiteLLMOpenAIAdapter(spec, http_client=_mock_openai_client(handler))
    resp = adapter.generate_with_tools(
        "Compute 2+3",
        tools=[{"type": "function", "function": {"name": "add"}}],
        tool_executor=lambda name, args: {"sum": args["a"] + args["b"]},
    )
    assert resp.status == "OK"
    assert resp.text == "Result is 5"
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0]["result"] == {"sum": 5}

    ood = adapter.analyze_image(b"\x89PNG\r\n\x1a\n", "Inspect X-ray")
    assert ood.status == "OOD_FAILURE"


def test_hf_inference_api_missing_token_and_mock_vision(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HF_TOKEN", raising=False)
    spec = ModelSpec(
        name="medgemma-2-e4b",
        adapter="hf_inference_api",
        model_id="google/medgemma-2-e4b-it",
        api_key_env="HF_TOKEN",
        supports_vision=True,
    )
    unauth_adapter = HFInferenceAPIAdapter(spec)
    err_resp = unauth_adapter.generate_text("Hello")
    assert err_resp.status == "ERROR"
    assert "HF_TOKEN" in (err_resp.error or "")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": '{"classification": "non_dental_control"}'}}]},
        )

    mock_adapter = HFInferenceAPIAdapter(spec, http_client=_mock_openai_client(handler))
    vis_resp = mock_adapter.analyze_image(b"\x89PNG\r\n\x1a\n", "Classify image")
    assert vis_resp.status == "OK"
    assert "non_dental_control" in vis_resp.text


def test_vertex_ai_endpoint_adapter_mock() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"predictions": [{"content": "Vertex MedGemma 2 OK"}]},
        )

    spec = ModelSpec(
        name="medgemma-2-vertex",
        adapter="vertex_ai_endpoint",
        model_id="medgemma-2-26b-a4b-it",
        base_url="https://us-central1-aiplatform.googleapis.com/v1/projects/p/locations/us-central1/endpoints/e:predict",
        api_key_env="GOOGLE_CLOUD_ACCESS_TOKEN",
        supports_vision=True,
    )
    adapter = VertexAIEndpointAdapter(spec, http_client=_mock_openai_client(handler))
    resp = adapter.generate_text("Clinical check")
    assert resp.status == "OK"
    assert resp.text == "Vertex MedGemma 2 OK"


def test_edge_stub_spec_adapter() -> None:
    reg = load_registry()
    adapter = reg.create_adapter("dentassist-edge-stub")
    assert isinstance(adapter, EdgeStubSpecAdapter)
    resp = adapter.generate_text("test")
    assert resp.status == "EDGE_STUB"
    parsed = json.loads(resp.text)
    assert parsed["contract"]["laptop_gpu_watts"] == 0
    assert parsed["contract"]["weights_downloaded_on_host"] is False


def _job_adapter(handler):
    import httpx

    from dentassist_bench.adapters.base import ModelSpec
    from dentassist_bench.adapters.litellm_openai import LiteLLMOpenAIAdapter

    spec = ModelSpec(name="m", adapter="litellm_openai", model_id="m", base_url="https://x.example/v1", use_job_polling=True)
    adapter = LiteLLMOpenAIAdapter(spec, http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    adapter.JOB_POLL_S = 0.0
    return adapter


def test_job_polling_returns_finished_response() -> None:
    import httpx

    polls = []
    done = {"choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}], "usage": {}}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            assert request.url.path == "/v1/jobs"
            return httpx.Response(200, json={"job_id": "j1"})
        polls.append(1)
        return httpx.Response(200, json={"status": "running"} if len(polls) < 3 else {"status": "done", "response": done})

    resp = _job_adapter(handler).generate_text("hi")
    assert resp.status == "OK" and resp.text == "OK" and len(polls) == 3


def test_job_error_and_missing_route() -> None:
    import httpx

    def failing(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"job_id": "j1"})
        return httpx.Response(200, json={"status": "error", "detail": "OutOfMemoryError"})

    resp = _job_adapter(failing).generate_text("hi")
    assert resp.status == "ERROR" and "OutOfMemoryError" in resp.error

    def plain(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/jobs":
            return httpx.Response(404)
        return httpx.Response(200, json={"choices": [{"message": {"content": "direct"}}]})

    assert _job_adapter(plain).generate_text("hi").text == "direct"
