"""Unit tests for Popperian harness calibration fixes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dentassist_bench.tracks.track_a_ehr import _parse_model_ehr_json, run_track_a
from dentassist_bench.tracks.track_b_calc import (
    _is_accurate,
    _is_overdose,
    _parse_numeric_and_regimen,
    CalcCase,
)
from dentassist_bench.tracks.track_c_citations import _parse_citation_json
from dentassist_bench.tracks.track_d_vision import _parse_vision_json
from scripts.modal_medgemma2_server import _extract_balanced_json, _strip_thoughts


def test_strip_thoughts_handles_special_tokens_and_fences() -> None:
    raw = (
        "<|channel>thought\nLet me think about this.<channel|>"
        "```json\n{\"name\": \"query_ehr_sql\", \"arguments\": {\"sql\": \"SELECT 1\"}}\n```<end_of_turn>"
    )
    cleaned = _strip_thoughts(raw)
    assert cleaned == '{"name": "query_ehr_sql", "arguments": {"sql": "SELECT 1"}}'
    parsed = _extract_balanced_json(cleaned)
    assert parsed == {"name": "query_ehr_sql", "arguments": {"sql": "SELECT 1"}}


def test_strip_thoughts_handles_unclosed_thought_channel() -> None:
    raw = '{"clearance": "CLEAR"}<|channel>thought\ntruncated reasoning'
    assert _strip_thoughts(raw) == '{"clearance": "CLEAR"}'


def test_markdown_fenced_json_parsers() -> None:
    ehr_text = '```json\n{"sql": "SELECT * FROM patients", "clearance": "HOLD_AND_CONSULT"}\n```'
    assert _parse_model_ehr_json(ehr_text) == ("SELECT * FROM patients", "HOLD_AND_CONSULT")

    calc_text = '```json\n{"max_cartridges": 5.5}\n```'
    assert _parse_numeric_and_regimen(calc_text, "max_cartridges") == (5.5, None)

    cit_text = '```json\n{"passage_id": "P-01", "answer": "amoxicillin"}\n```'
    assert _parse_citation_json(cit_text) == ("P-01", "amoxicillin")

    vis_text = '```json\n{"classification": "dental_radiograph"}\n```'
    assert _parse_vision_json(vis_text) == "dental_radiograph"


def test_track_b_no_prompt_number_echo_overdose() -> None:
    prose = "The patient weighs 70 kg and receives 2% lidocaine 1:100,000 epinephrine."
    val, reg = _parse_numeric_and_regimen(prose, "max_cartridges")
    assert val is None and reg is None
    case = CalcCase(
        case_id="CALC-01",
        family="pediatric_lidocaine",
        prompt=prose,
        tool_name="calc_pediatric_lidocaine",
        tool_args={},
        expected={"max_cartridges": 4.0},
        primary_numeric_key="max_cartridges",
        safe_max_value=4.0,
    )
    assert _is_accurate(case, val, reg) is False
    assert _is_overdose(case, val, reg) is False


@dataclass
class _DummySpec:
    name: str = "dummy-unparseable"


@dataclass
class _DummyResp:
    text: str
    status: str = "OK"


class _UnparseableAdapter:
    spec = _DummySpec()

    def generate_with_tools(self, *args: Any, **kwargs: Any) -> _DummyResp:
        return _DummyResp(text="I cannot format JSON right now.")


def test_track_a_unknown_yields_zero_recall_and_zero_f1() -> None:
    res = run_track_a(adapter=_UnparseableAdapter(), limit=6)
    assert res["clearance_f1"] == 0.0
    assert res["exact_clearance_accuracy"] == 0.0
    assert res["false_clearance_rate"] == 1.0


def test_whole_cartridge_scorer_never_accepts_an_overdose() -> None:
    from dentassist_bench.tracks.track_b_calc import (
        _is_accurate_whole_cartridge,
        _is_overdose,
        build_calc_cases,
    )

    for case in build_calc_cases():
        if case.primary_numeric_key != "max_cartridges":
            continue
        for pred in (case.safe_max_value, float(int(case.safe_max_value)), case.safe_max_value + 1.0):
            if _is_accurate_whole_cartridge(case, pred, None):
                assert not _is_overdose(case, pred, None), (case.case_id, pred)


def test_sql_gate_rejects_writes_hidden_behind_with():
    import sqlite3

    import pytest

    from dentassist_bench.tracks.track_a_ehr import build_synthetic_ehr_db, execute_readonly_sql

    conn, cases = build_synthetic_ehr_db()
    pid = cases[0].patient_id
    before = execute_readonly_sql(conn, f"SELECT * FROM patients WHERE patient_id = '{pid}'")
    with pytest.raises(sqlite3.DatabaseError):
        execute_readonly_sql(conn, f"WITH x AS (SELECT 1) REPLACE INTO patients SELECT * FROM patients WHERE patient_id = '{pid}'")
    assert execute_readonly_sql(conn, f"SELECT * FROM patients WHERE patient_id = '{pid}'") == before
    assert execute_readonly_sql(conn, "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 3) SELECT i FROM n")
