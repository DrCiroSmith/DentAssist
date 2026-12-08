"""Exercise the Kaggle/Colab OpenAI-compatible server cell's message converter without torch or a GPU."""

from __future__ import annotations

import ast
import json
import re
import sys
import uuid
from pathlib import Path
from typing import Any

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
