"""Idempotent end-to-end Modal L4 runner for DentAssist 4-track MedGemma 2 benchmark."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import certifi
import httpx

APP_NAME = "dentassist-medgemma2"
MODAL_BIN = ".venv/bin/modal"


def ensure_certifi_trusts_host_ca() -> None:
    host_ca = os.environ.get("SSL_CERT_FILE")
    if host_ca and Path(host_ca).exists():
        cert_path = Path(certifi.where())
        host_pem = Path(host_ca).read_text(encoding="utf-8")
        if host_pem.strip() not in cert_path.read_text(encoding="utf-8"):
            with cert_path.open("a", encoding="utf-8") as fh:
                fh.write("\n" + host_pem + "\n")


def _run(cmd: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, env=env, check=True)


def _warmup_endpoint(api_base: str) -> None:
    print("Warming up Modal L4 container (/v1/models + 1 smoke completion)...", flush=True)
    with httpx.Client(timeout=300.0, follow_redirects=True) as client:
        for attempt in range(3):
            try:
                r_models = client.get(f"{api_base}/models")
                r_models.raise_for_status()
                break
            except httpx.ConnectError:
                if attempt == 2:
                    raise
                time.sleep(5.0)
        r_chat = client.post(
            f"{api_base}/chat/completions",
            json={
                "model": "google/medgemma-2-E4B-it",
                "messages": [{"role": "user", "content": "Reply with OK."}],
                "temperature": 0.0,
                "max_tokens": 16,
            },
        )
        r_chat.raise_for_status()
        print("Warmup HTTP 200:", r_chat.json()["choices"][0]["message"]["content"], flush=True)


def _run_cli(env: dict[str, str], limit: int | None = None) -> dict:
    cmd = [
        sys.executable,
        "-m",
        "dentassist_bench.cli",
        "--mode",
        "live",
        "--model",
        "medgemma-2-e4b",
        "--tracks",
        "A,B,C,D",
    ]
    if limit is not None:
        cmd.extend(["--limit", str(limit)])
    proc = subprocess.run(cmd, env=env, text=True, capture_output=True, check=True)
    print(proc.stdout, flush=True)
    if proc.stderr:
        print(proc.stderr, file=sys.stderr, flush=True)
    json_start = proc.stdout.find("{")
    if json_start == -1:
        raise RuntimeError("No JSON output from dentassist_bench.cli")
    return json.loads(proc.stdout[json_start:])


def _merge_results(medgemma_run: dict) -> None:
    """Replace the medgemma-2-e4b record in the canonical results list, stamping per-track provenance."""
    path = Path("data/oralagent_bench_results.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    record = dict(medgemma_run)
    for res in record["results"]:
        res["provenance"] = {
            "status": "VALID",
            "run_id": medgemma_run["run_id"],
            "timestamp_utc": medgemma_run["timestamp_utc"],
            "live_http_calls_made": medgemma_run["live_http_calls_made"],
            "artifact": f"data/runs/medgemma-2-e4b_{medgemma_run['run_id'][:8]}.json",
        }
    data["models"] = [m for m in data["models"] if m.get("model") != "medgemma-2-e4b"] + [record]
    data["live_http_calls_made"] = sum(int(m.get("live_http_calls_made") or 0) for m in data["models"])
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ensure_certifi_trusts_host_ca()
    t_start = time.perf_counter()
    prof = subprocess.run([MODAL_BIN, "profile", "current"], text=True, capture_output=True)
    if prof.returncode != 0:
        raise RuntimeError(
            "Modal CLI is not authenticated. Run .venv/bin/modal token new first."
        )

    try:
        print("Deploying ephemeral Modal L4 server...", flush=True)
        deploy = _run([MODAL_BIN, "deploy", "scripts/modal_medgemma2_server.py"])
        compact_out = re.sub(r"\s+", "", deploy.stdout + deploy.stderr)
        m = re.search(r"https://[a-zA-Z0-9.-]+\.modal\.run", compact_out)
        if not m:
            raise RuntimeError("Could not parse .modal.run URL from modal deploy output.")
        modal_url = m.group(0).rstrip("/")
        api_base = f"{modal_url}/v1"
        print(f"Live endpoint: {api_base}", flush=True)

        _warmup_endpoint(api_base)

        env = dict(os.environ)
        env["MEDGEMMA_API_BASE"] = api_base
        env.setdefault("MEDGEMMA_API_KEY", "modal-ephemeral")

        print("=== STEP 2.1: --limit 2 SMOKE GATE ===", flush=True)
        smoke = _run_cli(env, limit=2)
        if smoke.get("live_http_calls_made", 0) <= 0:
            raise RuntimeError("Smoke gate failed: live_http_calls_made == 0")

        print("=== STEP 2.2: FULL 4-TRACK LIVE BENCHMARK ===", flush=True)
        full_run = _run_cli(env, limit=None)
        runs_dir = Path("data/runs")
        runs_dir.mkdir(parents=True, exist_ok=True)
        (runs_dir / f"medgemma-2-e4b_{full_run['run_id'][:8]}.json").write_text(
            json.dumps(full_run, indent=2) + "\n", encoding="utf-8"
        )
        _merge_results(full_run)
    finally:
        print(f"Stopping Modal app {APP_NAME} unconditionally...", flush=True)
        subprocess.run([MODAL_BIN, "app", "stop", "-y", APP_NAME], check=False)
        subprocess.run([MODAL_BIN, "app", "list"], check=False)
        elapsed_min = (time.perf_counter() - t_start) / 60.0
        print(f"Total elapsed wall-clock: {elapsed_min:.2f} min", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
