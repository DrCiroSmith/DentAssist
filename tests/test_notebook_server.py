"""Exercise the Kaggle/Colab OpenAI-compatible server cell's message converter without torch or a GPU."""

from __future__ import annotations

import ast
import json
import re
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_notebooks  # noqa: E402

WANTED = {"_extract_balanced_json", "_serialize_tool_calls", "_parse_native_gemma_calls", "_convert_openai_messages"}


def _server_namespace() -> dict[str, Any]:
    tree = ast.parse(build_notebooks.SERVER_CELL)
    keep = [
        n for n in tree.body
        if (isinstance(n, ast.FunctionDef) and n.name in WANTED)
        or (isinstance(n, ast.Assign) and all(isinstance(t, ast.Name) and t.id.startswith("_") for t in n.targets))
    ]
    ns: dict[str, Any] = {"json": json, "re": re, "uuid": uuid, "Any": Any}
    for node in keep:
        try:
            exec(compile(ast.Module(body=[node], type_ignores=[]), "SERVER_CELL", "exec"), ns)  # noqa: S102
        except NameError:
            if isinstance(node, ast.FunctionDef):
                raise  # module state such as GPU locks is not needed by the pure helpers
    return ns


def test_multi_turn_tool_call_history_alternates_roles() -> None:
    ns = _server_namespace()
    messages = [
        {"role": "system", "content": "Use tools."},
        {"role": "user", "content": "Patient ID: SYNTH-A-001"},
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "query_ehr_sql", "arguments": json.dumps({"sql": "SELECT 1"})}},
        ]},
        {"role": "tool", "tool_call_id": "c1", "content": json.dumps({"rows": [{"x": 1}]})},
        {"role": "tool", "tool_call_id": "c2", "content": json.dumps({"rows": []})},
        {"role": "user", "content": "Now return the final JSON."},
    ]
    out = ns["_convert_openai_messages"](messages)
    roles = [m["role"] for m in out]
    assert roles[0] == "system"
    body = roles[1:]
    assert all(a != b for a, b in zip(body, body[1:])), f"roles must alternate: {roles}"
    flat = json.dumps(out)
    assert "query_ehr_sql" in flat
    assert "Tool result: " in flat


def test_native_gemma_tool_call_is_parsed() -> None:
    ns = _server_namespace()
    text = '<|tool_call>call:query_ehr_sql{sql:"SELECT * FROM labs"}<tool_call|>'
    calls = ns["_parse_native_gemma_calls"](text)
    assert calls and calls[0]["name"] == "query_ehr_sql"
    assert "SELECT * FROM labs" in json.dumps(calls[0]["arguments"])


def _cells(builder) -> list[str]:
    return ["".join(c["source"]) for c in builder()["cells"] if c["cell_type"] == "code"]


@pytest.mark.parametrize("builder", [build_notebooks.build_kaggle_notebook, build_notebooks.build_colab_notebook])
def test_generated_cells_are_valid_python(builder) -> None:
    for src in _cells(builder):
        ast.parse(src)


@pytest.mark.parametrize("builder", [build_notebooks.build_kaggle_notebook, build_notebooks.build_colab_notebook])
def test_tunnel_cell_is_http2_unbuffered_and_idempotent(builder) -> None:
    cell = _cells(builder)[-1]
    assert '"--protocol", "http2"' in cell
    assert '"--no-autoupdate"' in cell
    assert "subprocess.PIPE" not in cell and "stdout=cf_log" in cell
    assert "pkill" not in cell
    # the uvicorn thread starts only in the branch where :8000 is not already serving
    assert cell.index("if _local_ok():") < cell.index("threading.Thread(target=_run_uvicorn")
    assert "/v1/chat/completions" in cell
    assert "READY_API_BASE=" in cell


def test_kaggle_load_keeps_vision_headroom_and_request_log() -> None:
    load, server = _cells(build_notebooks.build_kaggle_notebook)[1:3]
    assert 'max_memory={0: "8.5GiB", 1: "13.5GiB"}' in load
    assert "low_cpu_mem_usage=True" in load
    assert "caching_allocator_warmup" in load
    assert "/tmp/medgemma_requests.log" in server and "fh.flush()" in server


def test_published_notebooks_match_builder() -> None:
    for name, builder in (
        ("kaggle_free_2xt4_cloud_server.ipynb", build_notebooks.build_kaggle_notebook),
        ("colab_free_t4_nf4_fallback.ipynb", build_notebooks.build_colab_notebook),
    ):
        assert json.loads((ROOT / "notebooks" / name).read_text(encoding="utf-8")) == builder(), name


def test_server_runs_background_jobs() -> None:
    server = _cells(build_notebooks.build_kaggle_notebook)[2]
    tree = ast.parse(server)
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_run_job"]
    ns: dict[str, Any] = {"Any": Any, "_JOBS": {}, "chat_completions": lambda req: {"ok": req["n"]}}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), "SERVER_CELL", "exec"), ns)  # noqa: S102
    ns["_run_job"]("a", {"n": 1})
    ns["_run_job"]("b", {})
    assert ns["_JOBS"]["a"] == {"status": "done", "response": {"ok": 1}}
    assert ns["_JOBS"]["b"]["status"] == "error"
    assert '@api.post("/v1/jobs")' in server and '@api.get("/v1/jobs/{job_id}")' in server


@pytest.mark.parametrize("builder", [build_notebooks.build_kaggle_notebook, build_notebooks.build_colab_notebook])
def test_load_is_unattended_and_never_forces_global_sdpa(builder) -> None:
    cells = _cells(builder)
    assert not any("getpass" in c for c in cells)
    load = cells[1]
    assert 'attn_implementation="sdpa"' not in load and "attn_impl =" not in load
    assert 'attn_implementation="eager"' in load  # fallback only
    assert "del model.model.audio_tower" in load and "mem_get_info" in load
    tunnel = cells[-1]
    assert "(768, 768)" in tunnel and tunnel.index("vision smoke") < tunnel.index('"--protocol", "http2"')


def test_empty_thought_prefill_is_opt_in_and_raw_text_is_returned() -> None:
    server = _cells(build_notebooks.build_kaggle_notebook)[2]
    assert 'if req.get("empty_thought"):' in server
    assert '"raw_text": raw_text' in server
