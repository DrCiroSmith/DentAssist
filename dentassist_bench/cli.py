"""CLI entrypoint for OralAgent-Bench."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from dentassist_bench.adapters.registry import load_registry
from dentassist_bench.tracks import run_track_a, run_track_b, run_track_c, run_track_d


def run_benchmark(
    model_name: str | None = None,
    tracks: list[str] | None = None,
    mode: str = "offline",
    limit: int | None = None,
    config_path: str | Path | None = None,
) -> dict[str, Any]:
    """Execute selected OralAgent-Bench tracks in offline or live cloud-API mode."""
    registry = load_registry(config_path)
    chosen_model = model_name or registry.default_model
    adapter = None if mode == "offline" else registry.create_adapter(chosen_model)

    selected = {t.strip().upper() for t in (tracks or ["A", "B", "C", "D"])}
    results: list[dict[str, Any]] = []
    if "A" in selected:
        results.append(run_track_a(adapter=adapter, limit=limit))
    if "B" in selected:
        results.append(run_track_b(adapter=adapter, limit=limit))
    if "C" in selected:
        results.append(run_track_c(adapter=adapter, limit=limit))
    if "D" in selected:
        results.append(run_track_d(adapter=adapter))

    return {
        "benchmark": "OralAgent-Bench",
        "mode": mode,
        "model": chosen_model,
        "laptop_gpu_watts": 0,
        "weights_downloaded": False,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OralAgent-Bench CLI")
    parser.add_argument("-m", "--model", default=None, help="Model key from configs/models.yaml")
    parser.add_argument("-t", "--tracks", default="A,B,C,D", help="Comma-separated tracks: A,B,C,D")
    parser.add_argument("--mode", choices=["offline", "live"], default="offline")
    parser.add_argument("--limit", type=int, default=None, help="Optional per-track case limit")
    parser.add_argument("--output", default=None, help="Optional JSON output path")
    args = parser.parse_args(argv)

    report = run_benchmark(
        model_name=args.model,
        tracks=args.tracks.split(","),
        mode=args.mode,
        limit=args.limit,
    )
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
