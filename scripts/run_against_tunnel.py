"""Run OralAgent-Bench against a free Kaggle/Colab cloudflared tunnel URL."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def _run_cli(args: list[str], env: dict[str, str], timeout_s: int) -> dict:
    cmd = [sys.executable, "-m", "dentassist_bench.cli", *args]
    res = subprocess.run(cmd, env=env, timeout=timeout_s, check=True, text=True, capture_output=True)
    print(res.stderr, file=sys.stderr, end="")
    return json.loads(res.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run OralAgent-Bench against a trycloudflare tunnel.")
    parser.add_argument("--api-base", required=True, help="Tunnel base URL (e.g. https://xxxx.trycloudflare.com/v1)")
    parser.add_argument("--skip-preflight", action="store_true", help="Skip --limit 1 preflight.")
    args = parser.parse_args()

    api_base = args.api_base.rstrip("/")
    if not api_base.endswith("/v1"):
        api_base = f"{api_base}/v1"

    env = dict(os.environ)
    env["MEDGEMMA_API_BASE"] = api_base
    env["MEDGEMMA_API_KEY"] = "tunnel-ephemeral"

    if not args.skip_preflight:
        print("=== Running --limit 1 preflight across Tracks A, B, C, D ===")
        pre = _run_cli(
            ["-m", "medgemma-2-e4b", "--mode", "live", "--limit", "1", "--output", "/tmp/tunnel_preflight.json"],
            env=env,
            timeout_s=180,
        )
        print(json.dumps(pre["results"], indent=2))

    track_outputs = {}
    for track, out_file in [
        ("D", "/tmp/tunnel_track_d.json"),
        ("C", "/tmp/tunnel_track_c.json"),
        ("B", "/tmp/tunnel_track_b.json"),
        ("A", "/tmp/tunnel_track_a.json"),
    ]:
        print(f"=== Running full Track {track} ===")
        track_outputs[track] = _run_cli(
            ["-m", "medgemma-2-e4b", "--mode", "live", "-t", track, "--output", out_file],
            env=env,
            timeout_s=600,
        )

    bench_path = Path("data/oralagent_bench_results.json")
    bench = json.loads(bench_path.read_text(encoding="utf-8"))

    def _upsert(model_name: str, new_res: dict) -> None:
        tname = new_res["track"]
        for entry in bench.get("models", []):
            if entry.get("model") == model_name:
                for i, r in enumerate(entry.get("results", [])):
                    if r.get("track") == tname:
                        entry["results"][i] = new_res
                        return
                entry.setdefault("results", []).append(new_res)
                return

    for t in ("A", "B", "C", "D"):
        _upsert("medgemma-2-e4b", track_outputs[t]["results"][0])

    nim_cal_path = Path("/tmp/nim_calibrated_track_a.json")
    if nim_cal_path.exists():
        nim_cal = json.loads(nim_cal_path.read_text(encoding="utf-8"))
        for mname in ("nim-main", "nim-fast"):
            if mname in nim_cal:
                _upsert(mname, nim_cal[mname]["results"][0])

    bench_path.write_text(json.dumps(bench, indent=2) + "\n", encoding="utf-8")
    print(f"Updated {bench_path}")

    subprocess.run([sys.executable, "scripts/build_docs_and_site.py"], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
