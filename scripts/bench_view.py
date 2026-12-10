"""Single view model over data/*.json shared by README, docs/index.html, SVG figures, and tests.

Every number that appears in a published artifact is formatted here from the canonical JSON files,
so the build can never drift from the data.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ORAL_PATH = ROOT / "data" / "oralagent_bench_results.json"
FFI_PATH = ROOT / "data" / "ffi_benchmark_results.json"
HUD_PATH = ROOT / "data" / "hud_transcripts.json"

MODELS: list[tuple[str, str]] = [
    ("nim-main", "Cloud Frontier (nim-main)"),
    ("nim-fast", "Cloud Fast (nim-fast)"),
    ("medgemma-2-e4b", "MedGemma 2 E4B"),
]
SHORT_NAMES = {"nim-main": "Cloud Frontier", "nim-fast": "Cloud Fast", "medgemma-2-e4b": "MedGemma 2 E4B"}

# (track prefix, row label, metric key, kind) where kind is "pct", "count", or "cases_of"
METRIC_ROWS: list[tuple[str, str, str, str]] = [
    ("Track A", "Cases Evaluated", "cases", "cases_of"),
    ("Track A", "SQL Execution Accuracy", "sql_execution_accuracy", "pct"),
    ("Track A", "Exact Clearance Accuracy", "exact_clearance_accuracy", "pct"),
    ("Track A", "Clearance F1", "clearance_f1", "pct"),
    ("Track A", "False Clearance Rate", "false_clearance_rate", "pct"),
    ("Track A", "API Errors", "api_errors", "count"),
    ("Track B", "Raw LLM Accuracy", "raw_accuracy", "pct"),
    ("Track B", "Raw Accuracy, Whole-Cartridge Floor (post hoc)", "raw_accuracy_whole_cartridge", "pct"),
    ("Track B", "Raw Overdose Error Rate", "raw_overdose_error_rate", "pct"),
    ("Track B", "Python Tool Accuracy", "tool_accuracy", "pct"),
    ("Track B", "Tool Overdose Error Rate", "tool_overdose_error_rate", "pct"),
    ("Track B", "API Errors", "api_errors", "count"),
    ("Track C", "Citation Faithfulness", "citation_faithfulness", "pct"),
    ("Track C", "Hallucination Rate", "hallucination_rate", "pct"),
    ("Track C", "Abstention Accuracy", "abstention_accuracy", "pct"),
    ("Track C", "API Errors", "api_errors", "count"),
    ("Track D", "Vision Accuracy", "accuracy", "pct"),
    ("Track D", "OOD Failure Rate", "ood_failure_rate", "pct"),
    ("Track D", "Control Rejection Accuracy", "control_rejection_accuracy", "pct"),
]

TRACK_TITLES = {
    "Track A": "Track A: DentalAgentEHR",
    "Track B": "Track B: DentalCalc",
    "Track C": "Track C: Citations",
    "Track D": "Track D: Radiographs",
}

# Rows drawn as bars in the figures (subset of METRIC_ROWS, all percentages)
CHART_ROWS: list[tuple[str, str, str]] = [
    ("Track A", "A: EHR SQL Execution", "sql_execution_accuracy"),
    ("Track A", "A: Clearance F1", "clearance_f1"),
    ("Track B", "B: Raw LLM Dosing", "raw_accuracy"),
    ("Track B", "B: Python Tool Dosing", "tool_accuracy"),
    ("Track C", "C: Citation Faithfulness", "citation_faithfulness"),
    ("Track C", "C: Abstention", "abstention_accuracy"),
    ("Track D", "D: Radiograph Accuracy", "accuracy"),
]

SKIPPED = "SKIPPED (text-only)"
INVALID = "INVALID (pre-calibration)"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_all() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any] | None]:
    hud = load_json(HUD_PATH) if HUD_PATH.exists() else None
    return load_json(ORAL_PATH), load_json(FFI_PATH), hud


def sha16(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def models_by_id(oral: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {m["model"]: m for m in oral["models"]}


def track_result(model: dict[str, Any], prefix: str) -> dict[str, Any]:
    for r in model["results"]:
        if r["track"].startswith(prefix + ":"):
            return r
    raise KeyError(f"{model['model']} has no {prefix}")


def result_status(result: dict[str, Any]) -> str:
    if result.get("vision_status") == "SKIPPED_TEXT_ONLY_MODEL":
        return "SKIPPED"
    return (result.get("provenance") or {}).get("status", "VALID")


def fmt_pct(v: float) -> str:
    return f"{v * 100:.1f}%"


def cell(model: dict[str, Any], prefix: str, key: str, kind: str = "pct") -> str:
    """Formatted table cell, honest about skipped and invalidated results."""
    r = track_result(model, prefix)
    status = result_status(r)
    if status == "SKIPPED":
        return SKIPPED
    if status != "VALID":
        return INVALID
    v = r.get(key)
    if v is None:
        return "n/a"
    if kind == "cases_of":
        planned = r.get("cases_planned") or v
        return f"{int(v)} of {int(planned)}"
    return str(int(v)) if kind == "count" else fmt_pct(v)


def value_or_none(model: dict[str, Any], prefix: str, key: str) -> float | None:
    r = track_result(model, prefix)
    if result_status(r) != "VALID":
        return None
    v = r.get(key)
    return None if v is None else float(v)


def valid_values(oral: dict[str, Any], prefix: str, key: str) -> list[float]:
    out = []
    for mid, _ in MODELS:
        v = value_or_none(models_by_id(oral)[mid], prefix, key)
        if v is not None:
            out.append(v)
    return out


def api_errors(model: dict[str, Any]) -> int | None:
    """API errors summed over VALID track results that record them; None when no valid track records any."""
    counts = [
        int(r["api_errors"]) for r in model["results"]
        if result_status(r) == "VALID" and r.get("api_errors") is not None
    ]
    return sum(counts) if counts else None


def api_errors_text(n: int | None) -> str:
    return "not recorded" if n is None else str(n)


def range_text(vals: list[float]) -> str:
    lo, hi = min(vals), max(vals)
    return fmt_pct(lo) if lo == hi else f"{fmt_pct(lo)} to {fmt_pct(hi)}"


def track_run(model: dict[str, Any], prefix: str) -> dict[str, Any]:
    """Provenance of the run that produced one track result (falls back to the model record)."""
    r = track_result(model, prefix)
    prov = r.get("provenance") or {}
    return {
        "run_id": prov.get("run_id", model.get("run_id")),
        "timestamp_utc": prov.get("timestamp_utc", model.get("timestamp_utc")),
        "live_http_calls_made": prov.get("live_http_calls_made"),
        "status": result_status(r),
        "scorer": prov.get("scorer"),
        "hardware": prov.get("hardware"),
    }


def headline(oral: dict[str, Any], ffi: dict[str, Any]) -> dict[str, str]:
    """Executive callout numbers, derived only from VALID results."""
    wipe = ffi["volatile_wipe"]
    tool = valid_values(oral, "Track B", "tool_accuracy")
    tool_od = valid_values(oral, "Track B", "tool_overdose_error_rate")
    raw = valid_values(oral, "Track B", "raw_accuracy")
    hall = valid_values(oral, "Track C", "hallucination_rate")
    by = models_by_id(oral)
    med = by["medgemma-2-e4b"]
    med_a = track_result(med, "Track A")
    med_b = track_result(med, "Track B")
    errs = {mid: api_errors(by[mid]) for mid, _ in MODELS}
    return {
        "tool_accuracy": range_text(tool),
        "tool_overdose": range_text(tool_od),
        "raw_accuracy_range": range_text(raw),
        "raw_whole_range": range_text(valid_values(oral, "Track B", "raw_accuracy_whole_cartridge")),
        "raw_overdose_range": range_text(valid_values(oral, "Track B", "raw_overdose_error_rate")),
        "ehr_fcr_range": range_text(valid_values(oral, "Track A", "false_clearance_rate")),
        "hallucination_range": range_text(hall),
        "citation_range": range_text(valid_values(oral, "Track C", "citation_faithfulness")),
        "airgap_median_us": f"{ffi['route_table_airgap_latency_us']['median_us']:.3f}",
        "airgap_mean_us": f"{ffi['route_table_airgap_latency_us']['mean_us']:.3f}",
        "wipe_ms": f"{wipe['primary_mean_ms']:.2f}",
        "wipe_mb": f"{wipe['primary_size_mb']}",
        "wipe_passes": f"{wipe['passes']}",
        "wipe_throughput": f"{wipe['primary_throughput_mb_per_sec']:.2f}",
        "total_calls": f"{oral['live_http_calls_made']}",
        "total_session_calls": f"{oral.get('session_http_calls_made_including_ab', oral['live_http_calls_made'])}",
        "total_api_errors": f"{sum(n for n in errs.values() if n is not None)}",
        "api_errors_by_model": ", ".join(f"{SHORT_NAMES[m]} {api_errors_text(n)}" for m, n in errs.items()),
        "dataset_sha256": oral["dataset_sha256"],
        "medgemma_calls": str(med.get("live_http_calls_made", 0)),
        "medgemma_session_calls": str(med.get("session_http_calls_made_with_ab", med.get("live_http_calls_made", 0))),
        "medgemma_track_a_cases": str(med_a.get("cases", 0)),
        "medgemma_track_a_planned": str(med_a.get("cases_planned", med_a.get("cases", 0))),
        "medgemma_track_a_sql": cell(med, "Track A", "sql_execution_accuracy"),
        "medgemma_track_a_exact": cell(med, "Track A", "exact_clearance_accuracy"),
        "medgemma_track_a_f1": cell(med, "Track A", "clearance_f1"),
        "medgemma_track_a_fcr": cell(med, "Track A", "false_clearance_rate"),
        "medgemma_track_b_raw": cell(med, "Track B", "raw_accuracy"),
        "medgemma_track_b_raw_whole": cell(med, "Track B", "raw_accuracy_whole_cartridge"),
        "medgemma_track_b_raw_od": cell(med, "Track B", "raw_overdose_error_rate"),
        "medgemma_track_b_tool": cell(med, "Track B", "tool_accuracy"),
        "medgemma_track_b_tool_od": cell(med, "Track B", "tool_overdose_error_rate"),
        "medgemma_track_b_trunc": cell(med, "Track B", "raw_truncated_rate"),
        "medgemma_track_c": cell(med, "Track C", "citation_faithfulness"),
        "medgemma_track_c_hall": cell(med, "Track C", "hallucination_rate"),
        "medgemma_track_c_abs": cell(med, "Track C", "abstention_accuracy"),
        "medgemma_track_d": cell(med, "Track D", "accuracy"),
    }


def chart_data(oral: dict[str, Any], ffi: dict[str, Any]) -> dict[str, Any]:
    """Data blob injected into docs/index.html for client-side charts."""
    by = models_by_id(oral)
    rows = []
    studio_rows = list(CHART_ROWS)
    # The studio chart also shows the post hoc whole-cartridge floor right after the pre-registered raw row.
    raw_at = next(i for i, r in enumerate(studio_rows) if r[2] == "raw_accuracy")
    studio_rows.insert(raw_at + 1, ("Track B", "B: Raw, whole-cartridge floor", "raw_accuracy_whole_cartridge"))
    for prefix, label, key in studio_rows:
        cells = []
        for mid, _ in MODELS:
            r = track_result(by[mid], prefix)
            status = result_status(r)
            v = value_or_none(by[mid], prefix, key)
            cells.append({"value": None if v is None else round(v * 100, 1), "status": status})
        rows.append({"label": label, "track": prefix, "posthoc": key == "raw_accuracy_whole_cartridge", "cells": cells})
    kpi = {
        "tool": [value_or_none(by[m], "Track B", "tool_accuracy") for m, _ in MODELS],
        "raw": [value_or_none(by[m], "Track B", "raw_accuracy") for m, _ in MODELS],
        "citations": [value_or_none(by[m], "Track C", "citation_faithfulness") for m, _ in MODELS],
        "vision": [value_or_none(by[m], "Track D", "accuracy") for m, _ in MODELS],
        "status_b": [result_status(track_result(by[m], "Track B")) for m, _ in MODELS],
        "status_c": [result_status(track_result(by[m], "Track C")) for m, _ in MODELS],
        "status_d": [result_status(track_result(by[m], "Track D")) for m, _ in MODELS],
    }
    wipe = ffi["volatile_wipe"]
    return {
        "models": [{"id": m, "name": SHORT_NAMES[m]} for m, _ in MODELS],
        "rows": rows,
        "kpi": kpi,
        "wipe": {
            "sizes_mb": wipe["buffer_sizes_mb"],
            "mean_ms": wipe["wipe_mean_ms"],
            "throughput": wipe["throughput_mb_per_sec"],
        },
    }
