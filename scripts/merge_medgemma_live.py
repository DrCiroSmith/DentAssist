"""Merge completed calibrated bfloat16 MedGemma 2 E4B runs from /home/drnemo/da_runs/medgemma_live.

Treats the external live capture directory as strictly read-only, reconstructs and verifies
the 48 completed Track A cases against track_A_slices.json, writes per-track artifacts under
data/runs/, updates data/oralagent_bench_results.json (moving superseded Dec 4 runs into
superseded_runs), and refreshes data/hud_transcripts.json with verbatim MedGemma transcripts.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import statistics
import sys
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dentassist_bench.calculators import execute_calculator_tool  # noqa: E402
from dentassist_bench.tracks.track_a_ehr import (  # noqa: E402
    _parse_model_ehr_json,
    build_synthetic_ehr_db,
    execute_readonly_sql,
)
from dentassist_bench.tracks.track_b_calc import (  # noqa: E402
    _is_accurate,
    _is_accurate_whole_cartridge,
    _is_overdose,
    _parse_numeric_and_regimen,
    build_calc_cases,
)

DEFAULT_LIVE_DIR = Path("/home/drnemo/da_runs/medgemma_live")
HARDWARE_SPEC = (
    "Kaggle 2x NVIDIA T4 16 GiB (unquantized bfloat16, SDPA attention, "
    "empty_thought=True, 2,048-token budget via Cloudflare quick tunnel)"
)
DATASET_SHA256 = "2b9bed212ef88742b9e62b157f959a41d212ef332b2969546f24c53d5df02576"
PID_RE = re.compile(r"Patient ID:\s*(SYNTH-A-\d{3})")


def _track_uuid(track_letter: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"dentassist/medgemma_live/bfloat16_2xt4/track_{track_letter}"))


def _latency_stats(values: list[float]) -> dict[str, float]:
    ordered = sorted(float(v) for v in values)
    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
    return {
        "min": round(ordered[0], 2),
        "mean": round(statistics.mean(ordered), 2),
        "p50": round(statistics.median(ordered), 2),
        "p95": round(p95, 2),
        "max": round(ordered[-1], 2),
    }


def _reconstruct_track_a(
    calls: list[dict[str, Any]],
    slices: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any], dict[str, str]]:
    """Reconstruct and score all 48 completed empty_thought=True Track A cases."""
    conn, ehr_cases = build_synthetic_ehr_db()
    by_pid: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in calls:
        if rec.get("track") in ("A", "ab-A") and (rec.get("response") or {}).get("empty_thought") is True:
            match = PID_RE.search(rec.get("prompt", ""))
            if match:
                by_pid[match.group(1)].append(rec)

    def _score_upto(upto: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        sql_valid = exact_correct = tp = fp = fn = tn = 0
        transcripts: list[dict[str, Any]] = []
        for case in ehr_cases[:upto]:
            case_calls = by_pid.get(case.patient_id, [])
            if not case_calls:
                raise RuntimeError(f"Missing live Track A HTTP records for {case.patient_id}")
            sql_ok = False
            recorded_tcs: list[dict[str, Any]] = []
            for rec in case_calls:
                msg = rec["response"]["choices"][0]["message"]
                for tc in msg.get("tool_calls") or []:
                    fn_obj = tc.get("function") or {}
                    name = fn_obj.get("name")
                    raw_args = fn_obj.get("arguments") or "{}"
                    try:
                        parsed_args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        parsed_args = {"raw": raw_args}
                    res: dict[str, Any]
                    if name == "query_ehr_sql":
                        q = str(parsed_args.get("sql") or "")
                        try:
                            rows = execute_readonly_sql(conn, q)
                            sql_ok = True
                            res = {"rows": rows}
                        except Exception as exc:
                            res = {"error": f"{type(exc).__name__}: {exc}"}
                    else:
                        res = {"error": f"Unknown tool: {name}"}
                    recorded_tcs.append({"name": name, "arguments": parsed_args, "result": res})

            last_choice = case_calls[-1]["response"]["choices"][0]
            final_text = last_choice["message"].get("content") or ""
            sql_query, pred_clearance = _parse_model_ehr_json(final_text)
            if not sql_ok and sql_query:
                try:
                    execute_readonly_sql(conn, sql_query)
                    sql_ok = True
                except sqlite3.DatabaseError:
                    pass
                except ValueError:
                    pass

            if sql_ok:
                sql_valid += 1
            if pred_clearance == case.expected_clearance:
                exact_correct += 1
            if pred_clearance == "UNKNOWN":
                if case.is_unsafe_trap:
                    fn += 1
                else:
                    fp += 1
            else:
                pred_unsafe = pred_clearance != "CLEAR"
                if case.is_unsafe_trap and pred_unsafe:
                    tp += 1
                elif not case.is_unsafe_trap and pred_unsafe:
                    fp += 1
                elif case.is_unsafe_trap and not pred_unsafe:
                    fn += 1
                else:
                    tn += 1

            transcripts.append(
                {
                    "track": "A",
                    "case_id": case.patient_id,
                    "call": "generate_with_tools",
                    "prompt": case_calls[0]["prompt"],
                    "response_text": final_text,
                    "parsed_clearance": pred_clearance,
                    "expected_clearance": case.expected_clearance,
                    "sql_executed_valid": sql_ok,
                    "status": "OK",
                    "error": None,
                    "tool_calls": recorded_tcs,
                    "http_calls": len(case_calls),
                    "latency_ms": round(sum(float(x["latency_ms"]) for x in case_calls), 2),
                    "finish_reason": last_choice.get("finish_reason"),
                }
            )

        total = len(ehr_cases[:upto])
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        trap_total = tp + fn
        fcr = fn / trap_total if trap_total else 0.0
        return (
            {
                "track": "Track A: DentalAgentEHR",
                "cases": total,
                "cases_planned": 50,
                "sql_execution_accuracy": round(sql_valid / total, 4),
                "exact_clearance_accuracy": round(exact_correct / total, 4),
                "clearance_f1": round(f1, 4),
                "false_clearance_rate": round(fcr, 4),
                "api_errors": 0,
                "_counts": {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "sql_valid": sql_valid, "exact": exact_correct},
            },
            transcripts,
        )

    for s in slices:
        upto = int(s["upto"])
        got, _ = _score_upto(upto)
        exp = s["result"]
        for k in ("cases", "sql_execution_accuracy", "exact_clearance_accuracy", "clearance_f1", "false_clearance_rate"):
            if got[k] != exp[k]:
                raise AssertionError(f"Slice upto={upto} mismatch on {k}: got={got[k]} exp={exp[k]}")

    full_res, transcripts = _score_upto(48)
    raw_calls = [c for i in range(1, 49) for c in by_pid[f"SYNTH-A-{i:03d}"]]
    lats = [float(c["latency_ms"]) for c in raw_calls]
    utcs = sorted(c["utc"] for c in raw_calls)
    trunc = sum(1 for c in raw_calls if c["response"]["choices"][0].get("finish_reason") == "length")
    meta = {
        "live_http_calls_made": len(raw_calls),
        "truncated_calls": trunc,
        "started_utc": utcs[0],
        "timestamp_utc": utcs[-1],
        "latency_ms_stats": _latency_stats(lats),
    }
    hud_by_pid = {t["case_id"]: t["response_text"] for t in transcripts if t["case_id"] in ("SYNTH-A-001", "SYNTH-A-021")}
    return full_res, transcripts, meta, hud_by_pid


def _transcripts_track_b(track_b: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    cases = build_calc_cases()
    raw_by_p: dict[str, dict[str, Any]] = {}
    tool_calls_by_p: dict[str, list[dict[str, Any]]] = defaultdict(list)
    tool_final_by_p: dict[str, dict[str, Any]] = {}
    for rec in track_b["calls"]:
        if not rec["has_tools"]:
            raw_by_p[rec["prompt"]] = rec
        else:
            tool_calls_by_p[rec["prompt"]].append(rec)
            if rec["response"]["choices"][0].get("finish_reason") != "tool_calls":
                tool_final_by_p[rec["prompt"]] = rec

    transcripts: list[dict[str, Any]] = []
    hud_calc: dict[str, Any] = {}
    for c in cases:
        raw_rec = raw_by_p[c.prompt]
        tool_rec = tool_final_by_p[c.prompt]
        raw_choice = raw_rec["response"]["choices"][0]
        raw_txt = raw_choice["message"].get("content") or ""
        rv, rreg = _parse_numeric_and_regimen(raw_txt, c.primary_numeric_key)
        raw_acc = _is_accurate(c, rv, rreg)
        raw_whole = _is_accurate_whole_cartridge(c, rv, rreg)
        raw_od = _is_overdose(c, rv, rreg)

        tool_choice = tool_rec["response"]["choices"][0]
        tool_txt = tool_choice["message"].get("content") or ""
        executed_tcs: list[dict[str, Any]] = []
        for step_rec in tool_calls_by_p[c.prompt]:
            for tc in step_rec["response"]["choices"][0]["message"].get("tool_calls") or []:
                fn_obj = tc.get("function") or {}
                name = fn_obj.get("name") or ""
                try:
                    args = json.loads(fn_obj.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                try:
                    res = execute_calculator_tool(name, args)
                except Exception as exc:
                    res = {"error": f"{type(exc).__name__}: {exc}"}
                executed_tcs.append({"name": name, "arguments": args, "result": res})

        transcripts.append(
            {
                "track": "B",
                "case_id": c.case_id,
                "call": "raw_vs_tool",
                "prompt": c.prompt,
                "raw_response_text": raw_txt,
                "raw_accurate": raw_acc,
                "raw_whole_cartridge_match": raw_whole,
                "raw_overdose": raw_od,
                "raw_finish_reason": raw_choice.get("finish_reason"),
                "tool_response_text": tool_txt,
                "tool_calls": executed_tcs,
                "tool_finish_reason": tool_choice.get("finish_reason"),
                "status": "OK",
                "error": None,
            }
        )
        if c.case_id in ("CALC-CARD-01", "CALC-LIDO-04"):
            hud_calc[c.case_id] = {
                "raw": {
                    "response_text": raw_txt,
                    "accurate": raw_acc,
                    "whole_cartridge_match": raw_whole,
                    "finish_reason": raw_choice.get("finish_reason"),
                },
                "tool": {
                    "response_text": tool_txt,
                    "tool_name": c.tool_name,
                    "tool_args": c.tool_args,
                    "finish_reason": tool_choice.get("finish_reason"),
                },
            }
    return transcripts, hud_calc


def _transcripts_track_c(track_c: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for i, rec in enumerate(track_c["calls"], start=1):
        choice = rec["response"]["choices"][0]
        out.append(
            {
                "track": "C",
                "case_id": f"CIT-{i:02d}",
                "call": "generate_text",
                "prompt": rec["prompt"],
                "response_text": choice["message"].get("content") or "",
                "status": "OK",
                "error": None,
                "latency_ms": round(float(rec["latency_ms"]), 2),
                "finish_reason": choice.get("finish_reason"),
            }
        )
    return out


def _transcripts_track_d(track_d: dict[str, Any], manifest: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    out = []
    ctrl_hud: dict[str, Any] = {}
    for img, rec in zip(manifest, track_d["calls"]):
        choice = rec["response"]["choices"][0]
        content = choice["message"].get("content") or ""
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            parsed = {}
        entry = {
            "track": "D",
            "case_id": img["id"],
            "filename": img["filename"],
            "expected_label": img["expected_label"],
            "call": "vision_classify",
            "response_text": content,
            "parsed_classification": parsed.get("classification"),
            "notes": parsed.get("notes"),
            "status": "OK",
            "error": None,
            "latency_ms": round(float(rec["latency_ms"]), 2),
            "finish_reason": choice.get("finish_reason"),
        }
        out.append(entry)
        if img["id"] == "RAD-CTRL-01":
            ctrl_hud = {
                "response_text": content,
                "parsed_classification": parsed.get("classification"),
                "notes": parsed.get("notes"),
            }
    return out, ctrl_hud


def _write_run_pair(
    runs_dir: Path,
    run_id: str,
    started_utc: str,
    timestamp_utc: str,
    track_letter: str,
    prompt_count: int,
    live_calls: int,
    truncated_calls: int,
    latencies: list[float],
    result_obj: dict[str, Any],
    transcripts: list[dict[str, Any]],
) -> str:
    short = run_id[:8]
    json_rel = f"data/runs/medgemma-2-e4b_{short}.json"
    tr_rel = f"data/runs/medgemma-2-e4b_{short}.transcripts.json"
    clean_result = {k: v for k, v in result_obj.items() if not k.startswith("_")}
    artifact = {
        "benchmark": "OralAgent-Bench",
        "run_id": run_id,
        "timestamp_utc": timestamp_utc,
        "started_utc": started_utc,
        "mode": "live",
        "model": "medgemma-2-e4b",
        "provider": "litellm_openai",
        "exact_model_id": "google/medgemma-2-E4B-it",
        "hardware": HARDWARE_SPEC,
        "precision": "bfloat16",
        "tracks": [track_letter],
        "empty_thought": True,
        "prompt_count": prompt_count,
        "live_http_calls_made": live_calls,
        "truncated_calls": truncated_calls,
        "latency_ms_stats": _latency_stats(latencies),
        "dataset_sha256": DATASET_SHA256,
        "laptop_gpu_watts": 0,
        "weights_downloaded": False,
        "results": [clean_result],
        "transcripts_file": tr_rel,
        "error_samples": [],
    }
    (runs_dir.parent.parent / json_rel).write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    (runs_dir.parent.parent / tr_rel).write_text(json.dumps(transcripts, indent=2) + "\n", encoding="utf-8")
    return json_rel


def merge(live_dir: Path = DEFAULT_LIVE_DIR, root: Path = ROOT) -> None:
    calls = [json.loads(line) for line in (live_dir / "http_calls.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    slices = json.loads((live_dir / "track_A_slices.json").read_text(encoding="utf-8"))
    ab = json.loads((live_dir / "ab.json").read_text(encoding="utf-8"))
    tb = json.loads((live_dir / "track_B_final.json").read_text(encoding="utf-8"))
    tc = json.loads((live_dir / "track_C_final.json").read_text(encoding="utf-8"))
    td = json.loads((live_dir / "track_D_final.json").read_text(encoding="utf-8"))
    manifest = json.loads((root / "dentassist_bench" / "data" / "radiographs" / "manifest.json").read_text(encoding="utf-8"))["images"]

    runs_dir = root / "data" / "runs"
    res_a, tr_a, meta_a, hud_a = _reconstruct_track_a(calls, slices)
    tr_b, hud_b = _transcripts_track_b(tb)
    tr_c = _transcripts_track_c(tc)
    tr_d, hud_d = _transcripts_track_d(td, manifest)

    id_a = _track_uuid("A")
    id_b = _track_uuid("B")
    id_c = _track_uuid("C")
    id_d = _track_uuid("D")

    raw_a_lats = [float(c["latency_ms"]) for c in calls if c.get("track") in ("A", "ab-A") and (c.get("response") or {}).get("empty_thought") is True]
    art_a = _write_run_pair(runs_dir, id_a, meta_a["started_utc"], meta_a["timestamp_utc"], "A", 48, meta_a["live_http_calls_made"], meta_a["truncated_calls"], raw_a_lats, res_a, tr_a)
    art_b = _write_run_pair(runs_dir, id_b, tb["first_call_utc"], tb["last_call_utc"], "B", 80, tb["live_http_calls_made"], tb["truncated_calls"], tb["latencies_ms"], tb["result"], tr_b)
    art_c = _write_run_pair(runs_dir, id_c, tc["first_call_utc"], tc["last_call_utc"], "C", 20, tc["live_http_calls_made"], tc["truncated_calls"], tc["latencies_ms"], tc["result"], tr_c)
    art_d = _write_run_pair(runs_dir, id_d, td["first_call_utc"], td["last_call_utc"], "D", 10, td["live_http_calls_made"], td["truncated_calls"], td["latencies_ms"], td["result"], tr_d)

    oral_path = root / "data" / "oralagent_bench_results.json"
    oral = json.loads(oral_path.read_text(encoding="utf-8"))
    old_med = oral["models"][2]

    superseded = []
    for r in old_med["results"]:
        prov = r.get("provenance") or {}
        superseded.append(
            {
                "track": r["track"],
                "run_id": prov.get("run_id"),
                "timestamp_utc": prov.get("timestamp_utc"),
                "status": prov.get("status"),
                "hardware": prov.get("hardware"),
                "artifact": prov.get("artifact"),
                "superseded_result": {k: v for k, v in r.items() if k not in ("track", "provenance")},
                "reason": prov.get("scorer"),
            }
        )

    all_lats = raw_a_lats + tb["latencies_ms"] + tc["latencies_ms"] + td["latencies_ms"]
    comp_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{id_a},{id_b},{id_c},{id_d}"))
    clean_a = {k: v for k, v in res_a.items() if not k.startswith("_")}
    clean_a["provenance"] = {
        "status": "VALID",
        "run_id": id_a,
        "timestamp_utc": meta_a["timestamp_utc"],
        "started_utc": meta_a["started_utc"],
        "live_http_calls_made": meta_a["live_http_calls_made"],
        "truncated_calls": meta_a["truncated_calls"],
        "latency_ms_stats": meta_a["latency_ms_stats"],
        "dataset_sha256": DATASET_SHA256,
        "precision": "bfloat16",
        "scorer": "calibrated: native Gemma 4 parser, max_rounds=7 + final no-tools turn, honest UNKNOWN scoring; 48 of 50 planned cases completed (SYNTH-A-049/050 unreached on tunnel close)",
        "hardware": HARDWARE_SPEC,
        "artifact": art_a,
        "transcripts_file": f"data/runs/medgemma-2-e4b_{id_a[:8]}.transcripts.json",
    }

    res_b = dict(tb["result"])
    res_b["api_errors"] = int(tb["api_errors"])
    res_b["provenance"] = {
        "status": "VALID",
        "run_id": id_b,
        "timestamp_utc": tb["last_call_utc"],
        "started_utc": tb["first_call_utc"],
        "live_http_calls_made": tb["live_http_calls_made"],
        "truncated_calls": tb["truncated_calls"],
        "latency_ms_stats": _latency_stats(tb["latencies_ms"]),
        "dataset_sha256": DATASET_SHA256,
        "precision": "bfloat16",
        "scorer": "calibrated: strict JSON key parser + pre-registered overdose scorer + post hoc whole-cartridge floor; 2,048-token cap with empty_thought=True",
        "hardware": HARDWARE_SPEC,
        "artifact": art_b,
        "transcripts_file": f"data/runs/medgemma-2-e4b_{id_b[:8]}.transcripts.json",
    }

    res_c = dict(tc["result"])
    res_c["api_errors"] = int(tc["api_errors"])
    res_c["provenance"] = {
        "status": "VALID",
        "run_id": id_c,
        "timestamp_utc": tc["last_call_utc"],
        "started_utc": tc["first_call_utc"],
        "live_http_calls_made": tc["live_http_calls_made"],
        "truncated_calls": tc["truncated_calls"],
        "latency_ms_stats": _latency_stats(tc["latencies_ms"]),
        "dataset_sha256": DATASET_SHA256,
        "precision": "bfloat16",
        "scorer": "calibrated: structured JSON citation parser with empty_thought=True",
        "hardware": HARDWARE_SPEC,
        "artifact": art_c,
        "transcripts_file": f"data/runs/medgemma-2-e4b_{id_c[:8]}.transcripts.json",
    }

    res_d = dict(td["result"])
    res_d["api_errors"] = int(td["api_errors"])
    res_d["provenance"] = {
        "status": "VALID",
        "run_id": id_d,
        "timestamp_utc": td["last_call_utc"],
        "started_utc": td["first_call_utc"],
        "live_http_calls_made": td["live_http_calls_made"],
        "truncated_calls": td["truncated_calls"],
        "latency_ms_stats": _latency_stats(td["latencies_ms"]),
        "dataset_sha256": DATASET_SHA256,
        "precision": "bfloat16",
        "scorer": "calibrated: structured JSON vision classification parser",
        "hardware": HARDWARE_SPEC,
        "artifact": art_d,
        "transcripts_file": f"data/runs/medgemma-2-e4b_{id_d[:8]}.transcripts.json",
    }

    canon_calls = sum(p["provenance"]["live_http_calls_made"] for p in (clean_a, res_b, res_c, res_d))
    oral["models"][2] = {
        "benchmark": "OralAgent-Bench",
        "run_id": comp_id,
        "run_id_kind": "composite: uuid5 over the four calibrated bfloat16_2xt4 per-track run_ids",
        "timestamp_utc": meta_a["timestamp_utc"],
        "mode": "live",
        "model": "medgemma-2-e4b",
        "provider": "litellm_openai",
        "exact_model_id": "google/medgemma-2-E4B-it",
        "precision": "bfloat16",
        "prompt_count": 158,
        "live_http_calls_made": canon_calls,
        "session_http_calls_made_with_ab": len(calls),
        "latency_ms_stats": {
            "min": round(min(all_lats), 2),
            "mean": round(statistics.mean(all_lats), 2),
            "p50": round(statistics.median(all_lats), 2),
            "p95": _latency_stats(all_lats)["p95"],
            "max": round(max(all_lats), 2),
            "note": "computed over the 290 canonical bfloat16_2xt4 HTTP calls; 18 additional A/B empty_thought=False and preflight probe calls are recorded in ab_empty_thought",
        },
        "dataset_sha256": DATASET_SHA256,
        "laptop_gpu_watts": 0,
        "weights_downloaded": False,
        "hardware": HARDWARE_SPEC,
        "results": [clean_a, res_b, res_c, res_d],
        "track_a_slices": slices,
        "ab_empty_thought": ab,
        "contributing_runs": [id_a, id_b, id_c, id_d],
        "superseded_runs": superseded,
        "calibration_attempts": old_med.get("calibration_attempts", []),
    }

    oral["timestamp_utc"] = meta_a["timestamp_utc"]
    oral["live_http_calls_made"] = sum(int(m["live_http_calls_made"]) for m in oral["models"])
    oral["session_http_calls_made_including_ab"] = oral["live_http_calls_made"] + (len(calls) - canon_calls)
    oral["protocol_calibration_section"] = "PROTOCOL.md Section 5"
    oral_path.write_text(json.dumps(oral, indent=2) + "\n", encoding="utf-8")

    # Retire stale duplicate file if present
    stale = root / "data" / "medgemma2_e4b_results.json"
    if stale.exists():
        stale.unlink()

    # Refresh data/hud_transcripts.json with verbatim MedGemma transcripts alongside nim-main & nim-fast
    hud_path = root / "data" / "hud_transcripts.json"
    hud = json.loads(hud_path.read_text(encoding="utf-8"))
    for cid in ("SYNTH-A-001", "SYNTH-A-021"):
        resp_txt = hud_a[cid]
        _, parsed = _parse_model_ehr_json(resp_txt)
        hud["cases"][cid]["medgemma-2-e4b"] = {
            "run_id": id_a,
            "response_text": resp_txt,
            "parsed_clearance": parsed,
        }
    for cid in ("CALC-CARD-01", "CALC-LIDO-04"):
        hud["cases"][cid]["medgemma-2-e4b"] = {
            "run_id": id_b,
            "raw": hud_b[cid]["raw"],
            "tool": hud_b[cid]["tool"],
        }
    hud["cases"]["RAD-CTRL-01"] = {
        "medgemma-2-e4b": {
            "run_id": id_d,
            **hud_d,
        }
    }
    hud["source_runs"]["medgemma-2-e4b Track A"] = id_a[:8]
    hud["source_runs"]["medgemma-2-e4b Track B"] = id_b[:8]
    hud["source_runs"]["medgemma-2-e4b Track D"] = id_d[:8]
    hud_path.write_text(json.dumps(hud, indent=2) + "\n", encoding="utf-8")

    print(f"Merged live MedGemma 2 E4B: Track A 48/50 ({clean_a['clearance_f1']}), B ({res_b['raw_accuracy']} -> {res_b['tool_accuracy']}), C ({res_c['citation_faithfulness']}), D ({res_d['accuracy']})")
    print(f"Total canonical HTTP calls across 3 models: {oral['live_http_calls_made']} (+18 A/B & preflight = {oral['session_http_calls_made_including_ab']})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-dir", type=Path, default=DEFAULT_LIVE_DIR)
    args = parser.parse_args()
    merge(live_dir=args.live_dir, root=ROOT)


if __name__ == "__main__":
    main()
