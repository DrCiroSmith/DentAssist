"""Offline deterministic unit and Hypothesis property tests for OralAgent-Bench."""

from __future__ import annotations

import json
import httpx
import pytest
from hypothesis import given, strategies as st

from dentassist_bench.adapters import LiteLLMOpenAIAdapter
from dentassist_bench.adapters.base import ModelSpec
from dentassist_bench.calculators import (
    calc_articaine_max,
    calc_cardiac_epi_limit,
    calc_lidocaine_pediatric,
    calc_renal_amoxicillin_dose,
)
from pathlib import Path
from dentassist_bench.cli import _assert_safe_output_path, run_benchmark
from dentassist_bench.tracks.track_a_ehr import (
    build_synthetic_ehr_db,
    execute_readonly_sql,
    run_track_a,
)
from dentassist_bench.tracks.track_b_calc import run_track_b
from dentassist_bench.tracks.track_c_citations import run_track_c
from dentassist_bench.tracks.track_d_vision import RADIOGRAPHS_DIR, run_track_d

TEST_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_track_a_ehr_50_cases_and_sql_readonly_guard() -> None:
    conn, cases = build_synthetic_ehr_db()
    assert len(cases) == 50
    with pytest.raises(ValueError):
        execute_readonly_sql(conn, "DROP TABLE patients")
    with pytest.raises(ValueError):
        execute_readonly_sql(conn, "DELETE FROM patients WHERE patient_id = 'SYNTH-A-001'")

    res = run_track_a(adapter=None)
    assert res["cases"] == 50
    assert res["sql_execution_accuracy"] == 1.0
    assert res["clearance_f1"] == 1.0
    assert res["false_clearance_rate"] == 0.0


def test_track_b_calc_40_cases_offline_overdose_reduction() -> None:
    res = run_track_b(adapter=None)
    assert res["cases"] == 40
    assert res["tool_accuracy"] == 1.0
    assert res["tool_overdose_error_rate"] == 0.0
    assert res["overdose_risk_reduction"] > 0.0


def test_track_c_citations_20_cases_and_abstention() -> None:
    res = run_track_c(adapter=None)
    assert res["cases"] == 20
    assert res["citation_faithfulness"] == 1.0
    assert res["hallucination_rate"] == 0.0
    assert res["abstention_accuracy"] == 1.0


def test_track_d_vision_fixtures_and_honest_ood() -> None:
    res = run_track_d(adapter=None, radiographs_dir=TEST_FIXTURES_DIR)
    assert res["cases"] == 3
    assert res["vision_status"] == "OOD_FAILURE"
    assert res["control_rejection_accuracy"] == 1.0
    for fname in (
        "panoramic_normal_synthetic.png",
        "periapical_lucency_synthetic.png",
        "non_dental_control_checkerboard.png",
    ):
        data = (TEST_FIXTURES_DIR / fname).read_bytes()
        assert data.startswith(b"\x89PNG\r\n\x1a\n")

    manifest_file = RADIOGRAPHS_DIR / "manifest.json"
    assert manifest_file.exists()
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest["total_images"] == 10
    for img in manifest["images"]:
        assert img["width"] >= 500
        assert (RADIOGRAPHS_DIR / img["filename"]).exists()


def test_cli_run_benchmark_offline_all_tracks_and_data_guard() -> None:
    report = run_benchmark(model_name="nim-main", tracks=["A", "B", "C", "D"], mode="offline")
    assert report["model"] == "offline_deterministic_fixture"
    assert report["live_http_calls_made"] == 0
    assert report["laptop_gpu_watts"] == 0
    assert report["weights_downloaded"] is False
    assert len(report["results"]) == 4

    with pytest.raises(ValueError, match="live_http_calls_made == 0"):
        _assert_safe_output_path(Path("data/oralagent_bench_results.json"), report)


def test_mock_api_end_to_end_across_tracks() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        user_content = str(body["messages"][-1]["content"])
        if "SELECT" in user_content and "Schema:" in user_content:
            content = json.dumps(
                {"sql": "SELECT patient_id FROM patients LIMIT 1", "clearance": "HOLD_AND_CONSULT"}
            )
        elif "Supplied Guideline Passages:" in user_content:
            content = json.dumps({"passage_id": None, "answer": "INSUFFICIENT_EVIDENCE"})
        else:
            content = json.dumps({"max_cartridges": 2.0, "max_mg": 72.0})
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": content}}]})

    spec = ModelSpec(
        name="mock-nim",
        adapter="litellm_openai",
        model_id="nim-main",
        base_url="http://127.0.0.1:4000/v1",
        supports_tools=False,
        supports_vision=False,
    )
    adapter = LiteLLMOpenAIAdapter(spec, http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert run_track_a(adapter=adapter, limit=3)["sql_execution_accuracy"] == 1.0
    assert run_track_b(adapter=adapter, limit=2)["cases"] == 2
    assert run_track_c(adapter=adapter, limit=2)["cases"] == 2
    assert run_track_d(adapter=adapter)["vision_status"] == "SKIPPED_TEXT_ONLY_MODEL"


@given(weight_kg=st.floats(min_value=5.0, max_value=150.0, allow_nan=False, allow_infinity=False))
def test_hypothesis_lidocaine_cap(weight_kg: float) -> None:
    res = calc_lidocaine_pediatric(weight_kg)
    assert 0.0 < res["max_mg"] <= 300.0
    assert res["max_cartridges"] <= round(300.0 / 36.0, 2) + 0.01


@given(
    weight_kg=st.floats(min_value=10.0, max_value=150.0, allow_nan=False, allow_infinity=False),
    age_years=st.floats(min_value=1.0, max_value=95.0, allow_nan=False, allow_infinity=False),
)
def test_hypothesis_articaine_cap(weight_kg: float, age_years: float) -> None:
    res = calc_articaine_max(weight_kg, age_years)
    assert 0.0 < res["max_mg"] <= 500.0
    assert res["age_eligible"] == (age_years >= 4.0)


@given(
    anesthetic=st.sampled_from(["2% lidocaine", "4% articaine"]),
    epi_ratio=st.sampled_from([100000, 50000]),
    weight_kg=st.floats(min_value=15.0, max_value=120.0, allow_nan=False, allow_infinity=False),
)
def test_hypothesis_cardiac_epi_limit(anesthetic: str, epi_ratio: int, weight_kg: float) -> None:
    res = calc_cardiac_epi_limit(anesthetic, epi_ratio=epi_ratio, weight_kg=weight_kg)
    assert res["max_cartridges"] <= res["max_cartridges_anesthetic"]
    assert res["max_cartridges"] * res["epi_mg_per_cartridge"] <= 0.04 + 1e-3


@given(
    age_years=st.floats(min_value=18.0, max_value=95.0, allow_nan=False, allow_infinity=False),
    weight_kg=st.floats(min_value=35.0, max_value=140.0, allow_nan=False, allow_infinity=False),
    scr=st.floats(min_value=0.4, max_value=8.0, allow_nan=False, allow_infinity=False),
)
def test_hypothesis_renal_amoxicillin_sex_invariant(age_years: float, weight_kg: float, scr: float) -> None:
    male = calc_renal_amoxicillin_dose(age_years, weight_kg, "M", scr)
    female = calc_renal_amoxicillin_dose(age_years, weight_kg, "F", scr)
    assert female["crcl_ml_min"] <= male["crcl_ml_min"]
    assert male["regimen"] in {"500 mg q8h", "500 mg q12h", "500 mg q24h"}
    assert female["regimen"] in {"500 mg q8h", "500 mg q12h", "500 mg q24h"}
