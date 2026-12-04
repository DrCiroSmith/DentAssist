"""CLI entrypoint for OralAgent-Bench with strict provenance enforcement."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dentassist_bench.adapters.registry import load_registry
from dentassist_bench.tracks import run_track_a, run_track_b, run_track_c, run_track_d
from dentassist_bench.tracks.track_a_ehr import build_synthetic_ehr_db
from dentassist_bench.tracks.track_b_calc import build_calc_cases
from dentassist_bench.tracks.track_c_citations import build_citation_cases
from dentassist_bench.tracks.track_d_vision import load_radiograph_cases


def compute_dataset_sha256() -> str:
    """Compute a deterministic SHA-256 digest over all Track A-D input cases."""
    h = hashlib.sha256()
    _, a_cases = build_synthetic_ehr_db()
    for c in a_cases:
        h.update(f"{c.patient_id}|{c.category}|{c.expected_clearance}\n".encode("utf-8"))
    for c in build_calc_cases():
        h.update(f"{c.case_id}|{c.tool_name}|{c.safe_max_value}\n".encode("utf-8"))
    for c in build_citation_cases():
        h.update(f"{c.case_id}|{c.expected_passage_id}|{c.is_unanswerable_trap}\n".encode("utf-8"))
    for c in load_radiograph_cases():
        h.update(f"{c.case_id}|{c.filename}|{c.expected_label}\n".encode("utf-8"))
    return h.hexdigest()


def _latency_stats(latencies_ms: list[float]) -> dict[str, float]:
    if not latencies_ms:
        return {"min": 0.0, "mean": 0.0, "p50": 0.0, "p95": 0.0, "max": 0.0}
    ordered = sorted(latencies_ms)
    p95_idx = min(len(ordered) - 1, int(0.95 * (len(ordered) - 1)))
    return {
        "min": round(ordered[0], 2),
        "mean": round(statistics.mean(ordered), 2),
        "p50": round(statistics.median(ordered), 2),
        "p95": round(ordered[p95_idx], 2),
        "max": round(ordered[-1], 2),
    }


def _count_prompts(results: list[dict[str, Any]]) -> int:
    total = 0
    for r in results:
        if r.get("vision_status") == "SKIPPED_TEXT_ONLY_MODEL":
            continue
        cases = int(r.get("cases") or 0)
        if "DentalCalc-Bench" in str(r.get("track")):
            total += cases * 2  # raw + tool-calling
        else:
            total += cases
    return total


def run_benchmark(
    model_name: str | None = None,
    tracks: list[str] | None = None,
    mode: str = "offline",
    limit: int | None = None,
    config_path: str | Path | None = None,
) -> dict[str, Any]:
    """Execute selected OralAgent-Bench tracks in offline or live cloud-API mode."""
    registry = load_registry(config_path)
    selected = {t.strip().upper() for t in (tracks or ["A", "B", "C", "D"])}
    dataset_sha256 = compute_dataset_sha256()

    if mode == "offline":
        adapter = None
        chosen_model = "offline_deterministic_fixture"
        provider = "offline_fixture"
        exact_model_id = "offline_deterministic_fixture"
    else:
        chosen_model = model_name or registry.default_model
        adapter = registry.create_adapter(chosen_model)
        provider = adapter.spec.adapter
        exact_model_id = adapter.spec.model_id

    results: list[dict[str, Any]] = []
    if "A" in selected:
        results.append(run_track_a(adapter=adapter, limit=limit))
    if "B" in selected:
        results.append(run_track_b(adapter=adapter, limit=limit))
    if "C" in selected:
        results.append(run_track_c(adapter=adapter, limit=limit))
    if "D" in selected:
        results.append(run_track_d(adapter=adapter))

    live_calls = adapter.live_http_calls if adapter is not None else 0
    latencies = adapter.latencies_ms if adapter is not None else []

    return {
        "benchmark": "OralAgent-Bench",
        "run_id": str(uuid.uuid4()),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "model": chosen_model,
        "provider": provider,
        "exact_model_id": exact_model_id,
        "prompt_count": _count_prompts(results),
        "live_http_calls_made": live_calls,
        "latency_ms_stats": _latency_stats(latencies),
        "dataset_sha256": dataset_sha256,
        "laptop_gpu_watts": 0,
        "weights_downloaded": False,
        "results": results,
    }


def _assert_safe_output_path(output_path: Path, report: dict[str, Any]) -> None:
    """Refuse to write into data/ when live_http_calls_made == 0."""
    resolved = output_path.resolve()
    repo_data_dir = (Path(__file__).resolve().parents[1] / "data").resolve()
    is_in_data_dir = resolved == repo_data_dir or repo_data_dir in resolved.parents
    if is_in_data_dir:
        live_calls = int(report.get("live_http_calls_made") or 0)
        if "models" in report:
            live_calls = sum(int(m.get("live_http_calls_made") or 0) for m in report["models"])
        if live_calls == 0:
            raise ValueError(
                "Refusing to write to data/ when live_http_calls_made == 0. "
                "Offline fixture results must never be written into data/."
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OralAgent-Bench CLI")
    parser.add_argument("-m", "--model", default=None, help="Single model key from configs/models.yaml")
    parser.add_argument(
        "--models",
        default=None,
        help="Comma-separated model keys for head-to-head live evaluation",
    )
    parser.add_argument("-t", "--tracks", default="A,B,C,D", help="Comma-separated tracks: A,B,C,D")
    parser.add_argument("--mode", choices=["offline", "live"], default="offline")
    parser.add_argument("--limit", type=int, default=None, help="Optional per-track case limit")
    parser.add_argument("--output", default=None, help="Optional JSON output path")
    args = parser.parse_args(argv)

    track_list = args.tracks.split(",")
    if args.models and args.mode == "live":
        model_keys = [m.strip() for m in args.models.split(",") if m.strip()]
        per_model = [
            run_benchmark(model_name=mk, tracks=track_list, mode="live", limit=args.limit)
            for mk in model_keys
        ]
        report: dict[str, Any] = {
            "benchmark": "OralAgent-Bench",
            "run_id": str(uuid.uuid4()),
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "mode": "live",
            "dataset_sha256": per_model[0]["dataset_sha256"],
            "live_http_calls_made": sum(m["live_http_calls_made"] for m in per_model),
            "laptop_gpu_watts": 0,
            "weights_downloaded": False,
            "models": per_model,
        }
    else:
        report = run_benchmark(
            model_name=args.model,
            tracks=track_list,
            mode=args.mode,
            limit=args.limit,
        )

    if args.output:
        out_path = Path(args.output)
        _assert_safe_output_path(out_path, report)
        rendered = json.dumps(report, indent=2)
        out_path.write_text(rendered + "\n", encoding="utf-8")
        print(rendered)
    else:
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
