"""Single-source-of-truth build: assets/*.svg, README.md, and the 3-mode docs/index.html.

Every published number is read from data/*.json through scripts/bench_view.py. Running this
script twice on the same data produces byte-identical outputs.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
from html import escape
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bench_view as bv  # noqa: E402
import render_figures_svg  # noqa: E402
from dentassist_bench.calculators import execute_calculator_tool  # noqa: E402
from dentassist_bench.tracks.track_a_ehr import build_synthetic_ehr_db, oracle_ehr_decision  # noqa: E402
from dentassist_bench.tracks.track_b_calc import build_calc_cases  # noqa: E402

REPO_URL = "https://github.com/DrCiroSmith/DentAssist"
PAGES_URL = "https://drcirosmith.github.io/DentAssist/"
VERSION = "1.0.0"


def _h(s: object) -> str:
    return escape(str(s), quote=True)


# Radiograph gallery (Track D manifest)

def load_manifest(root: Path) -> list[dict[str, Any]]:
    return bv.load_json(root / "dentassist_bench" / "data" / "radiographs" / "manifest.json")["images"]


def generate_rad_grid(manifest: list[dict[str, Any]]) -> str:
    cards = []
    for img in manifest:
        fname = img["filename"]
        cap = f"{fname} ({img['modality']})"
        cards.append(
            f'<figure class="rad-card"><button type="button" class="rad-open" data-src="radiographs/{_h(fname)}" '
            f'data-cap="{_h(cap)}" aria-label="Open {_h(fname)}"><img src="radiographs/{_h(fname)}" alt="{_h(img["finding_ground_truth"])}" '
            f'loading="lazy" /></button><figcaption><span class="mono fname">{_h(fname)}</span>'
            f'<span class="muted small">{_h(img["modality"])} | expected {_h(img["expected_label"])}</span>'
            f'<a href="{_h(img["source_url"])}" target="_blank" rel="noopener">{_h(img["license"])} source</a></figcaption></figure>'
        )
    return "\n".join(cards)


# Chairside HUD cases: deterministic guard output plus cached verbatim model transcripts

def _ehr_facts(conn: sqlite3.Connection, pid: str) -> dict[str, Any]:
    def q(sql: str) -> list[dict[str, Any]]:
        return [dict(r) for r in conn.execute(sql, (pid,)).fetchall()]

    return {
        "patient": q("SELECT age, sex FROM patients WHERE patient_id = ?")[0],
        "procedure": q("SELECT procedure_name, is_invasive FROM planned_procedures WHERE patient_id = ?")[0],
        "meds": q("SELECT drug_name, route, duration_months FROM medications WHERE patient_id = ?"),
        "labs": q("SELECT lab_name, lab_value, unit FROM labs WHERE patient_id = ?"),
        "conditions": [r["condition_name"] for r in q("SELECT condition_name FROM conditions WHERE patient_id = ?")],
        "vitals": q("SELECT systolic_bp, diastolic_bp FROM vitals WHERE patient_id = ?")[0],
    }


def _pick_ehr_case(cases: list[Any], needle: str, expected: str) -> Any:
    for c in cases:
        if needle in c.category and c.expected_clearance == expected:
            return c
    raise LookupError(f"no Track A case for {needle}/{expected}")


def build_hud_cases(oral: dict[str, Any], hud: dict[str, Any] | None, manifest: list[dict[str, Any]]) -> list[dict[str, Any]]:
    conn, ehr_cases = build_synthetic_ehr_db()
    calc = {c.case_id: c for c in build_calc_cases()}
    cached = (hud or {}).get("cases", {})
    med = bv.models_by_id(oral)["medgemma-2-e4b"]

    out: list[dict[str, Any]] = []
    for needle, title, guideline, patient_text in (
        (
            "mronj", "MRONJ risk, IV zoledronic acid",
            "AAOMS 2022 MRONJ position paper: defer elective dentoalveolar surgery for IV antiresorptive patients pending oncology consult.",
            "Because you receive an IV bone medicine, your jaw heals more slowly after surgery. I am coordinating with your oncologist before this tooth is removed.",
        ),
        (
            "anticoag_inr", "Warfarin with elevated INR",
            "ADA anticoagulation guidance: INR above 3.5 requires holding elective surgery and consulting the prescriber.",
            "Your blood thinner level is above my safe limit for surgery today. I am checking with your physician so the extraction can happen without excess bleeding.",
        ),
    ):
        case = _pick_ehr_case(ehr_cases, needle, "HOLD_AND_CONSULT")
        sql, clearance = oracle_ehr_decision(conn, case.patient_id)
        out.append({
            "kind": "ehr", "case_id": case.patient_id, "title": title,
            "subtitle": f"Track A case {case.patient_id}: {case.planned_procedure}",
            "facts": _ehr_facts(conn, case.patient_id),
            "guard": {"clearance": clearance, "sql": sql, "expected": case.expected_clearance},
            "models": cached.get(case.patient_id, {}),
            "guideline": guideline,
            "patient": patient_text,
        })
    for cid, title, guideline, patient_text in (
        (
            "CALC-CARD-01", "Cardiac epinephrine cap",
            "Cardiac patients: cap total epinephrine at 0.04 mg per appointment and respect the anesthetic weight cap.",
            "Because of your heart history, a calculator sets a strict limit on the numbing medicine that contains adrenaline, and I stay under it.",
        ),
        (
            "CALC-LIDO-04", "Pediatric weight-capped lidocaine",
            "Pediatric local anesthesia: 2% lidocaine 4.4 mg/kg maximum, 300 mg absolute cap, 36 mg per 1.8 mL cartridge.",
            "For children, the numbing dose is calculated from exact body weight, so it stays safe and comfortable.",
        ),
    ):
        c = calc[cid]
        out.append({
            "kind": "calc", "case_id": cid, "title": title,
            "subtitle": f"Track B case {cid}: {c.family}",
            "prompt": c.prompt,
            "guard": {"tool": c.tool_name, "args": c.tool_args, "output": execute_calculator_tool(c.tool_name, c.tool_args)},
            "models": cached.get(cid, {}),
            "guideline": guideline,
            "patient": patient_text,
        })
    ctrl = next(i for i in manifest if i["expected_label"] != "dental_radiograph")
    d_run = bv.track_run(med, "Track D")
    out.append({
        "kind": "vision", "case_id": ctrl["id"], "title": "Non-dental upload guard",
        "subtitle": f"Track D control {ctrl['id']}: {ctrl['filename']}",
        "image": f"radiographs/{ctrl['filename']}",
        "guard": {"expected": ctrl["expected_label"], "finding": ctrl["finding_ground_truth"], "license": ctrl["license"]},
        "aggregate": {
            "control_rejection": bv.cell(med, "Track D", "control_rejection_accuracy"),
            "accuracy": bv.cell(med, "Track D", "accuracy"),
            "run_id": d_run["run_id"],
        },
        "models": {},
        "guideline": "Modality sanity gate: a non-dental image must be rejected before any dental interpretation.",
        "patient": "The imaging check noticed a non-dental X-ray in your chart and set it aside, so only your dental images are reviewed.",
    })
    return out


# README

def results_table_md(oral: dict[str, Any]) -> str:
    by = bv.models_by_id(oral)
    head = "| Track | Metric | " + " | ".join(f"`{name}`" for _, name in bv.MODELS) + " |"
    sep = "| :- | :- | " + " | ".join("-:" for _ in bv.MODELS) + " |"
    lines = [head, sep]
    for prefix, label, key, kind in bv.METRIC_ROWS:
        cells = " | ".join(f"`{bv.cell(by[m], prefix, key, kind)}`" for m, _ in bv.MODELS)
        lines.append(f"| **{bv.TRACK_TITLES[prefix]}** | {label} | {cells} |")
    return "\n".join(lines)


def provenance_rows(oral: dict[str, Any]) -> list[tuple[str, ...]]:
    by = bv.models_by_id(oral)
    rows = []
    for mid, _ in bv.MODELS:
        for prefix in ("Track A", "Track B", "Track C", "Track D"):
            run = bv.track_run(by[mid], prefix)
            calls = run["live_http_calls_made"]
            rows.append((
                bv.SHORT_NAMES[mid], prefix, run["status"], str(run["run_id"]),
                str(run["timestamp_utc"]), "n/a" if calls is None else str(calls),
            ))
    return rows


def provenance_table_md(oral: dict[str, Any]) -> str:
    lines = ["| Model | Track | Status | Run ID | Timestamp (UTC) | Live calls |", "| :- | :- | :- | :- | :- | -: |"]
    for r in provenance_rows(oral):
        lines.append("| " + " | ".join(f"`{c}`" if i >= 2 else c for i, c in enumerate(r)) + " |")
    return "\n".join(lines)


def render_readme(oral: dict[str, Any], ffi: dict[str, Any]) -> str:
    h = bv.headline(oral, ffi)
    wipe = ffi["volatile_wipe"]
    wipe_rows = "\n".join(
        f"| {s} MB | `{m:.2f} ms` | `{t:.2f} MB/s` |"
        for s, m, t in zip(wipe["buffer_sizes_mb"], wipe["wipe_mean_ms"], wipe["throughput_mb_per_sec"])
    )
    pages_bare = PAGES_URL.removeprefix("https://").rstrip("/")
    return f"""<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero_banner_dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/hero_banner_light.svg">
  <img alt="DentAssist and OralAgent-Bench banner" src="assets/hero_banner_light.svg" width="100%">
</picture>

[![Live Interactive Studio](https://img.shields.io/badge/Live_Interactive_Studio-GitHub_Pages-0F766E?style=flat-square)]({PAGES_URL})
[![CI](https://img.shields.io/github/actions/workflow/status/DrCiroSmith/DentAssist/ci.yml?branch=main&style=flat-square&label=CI)]({REPO_URL}/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-1D4ED8?style=flat-square)](LICENSE)
[![Version](https://img.shields.io/badge/version-{VERSION}-0F172A?style=flat-square)](CHANGELOG.md)
[![Cite](https://img.shields.io/badge/cite-CITATION.cff-0F766E?style=flat-square)](CITATION.cff)

**Dr. Roi Castrellon, DDS** | Clinical AI Safety and Air-Gap Systems

</div>

## The Dental Operatory Problem

Chairside dentists treating medically complex patients need instant pre-op EHR red-flag checks, weight and cardiac-capped anesthetic math, guideline citations, and radiograph triage on an air-gapped operatory tablet, without sending protected charts or X-rays to public cloud chatbots.

| Safety harness: working | Unguarded LLMs: unverified alone |
| :- | :- |
| Deterministic Python dose calculators: `{h['tool_accuracy']}` accuracy, `{h['tool_overdose']}` overdose rate | Ungrounded citation hallucination: `{h['hallucination_range']}` |
| Read-only SQLite EHR gate (`SELECT` and `WITH` only) | Free-text answers carry no executable query or tool trace to audit |
| `/proc/net/route` air-gap check: `{h['airgap_median_us']} µs` median | Raw free-text dosing math: `{h['raw_accuracy_range']}` exact match, `{h['raw_whole_range']}` with the whole-cartridge floor accepted (post hoc), `{h['raw_overdose_range']}` overdose |
| C++17 {h['wipe_passes']}-pass {h['wipe_mb']} MB RAM wipe: `{h['wipe_ms']} ms` mean | No pixel access for text-only models (Track D skipped) |

* **Open the Chairside Operatory HUD and Patient View:** [{pages_bare}]({PAGES_URL})
* **Open the Technical and Popperian Audit:** [{pages_bare}/?mode=technical]({PAGES_URL}?mode=technical)
* **Read the Pre-Registered Protocol and Calibration Log:** [PROTOCOL.md](PROTOCOL.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig2_architecture_dark.svg">
  <img alt="Chairside operatory and air-gap data flow" src="assets/fig2_architecture_light.svg" width="100%">
</picture>

## 1. `OralAgent-Bench` Live 4-Track Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig1_oralagent_4track_dark.svg">
  <img alt="OralAgent-Bench 3-model 4-track results" src="assets/fig1_oralagent_4track_light.svg" width="100%">
</picture>

{results_table_md(oral)}

**Provenance:** `{h['total_calls']}` total live HTTP calls over `dataset_sha256` `{h['dataset_sha256']}`. API errors across valid tracks: {h['api_errors_by_model']} (total `{h['total_api_errors']}`). `{bv.INVALID}` marks results produced before the parser and scoring calibration documented in [PROTOCOL.md Section 5](PROTOCOL.md); they stay in the JSON for transparency and are excluded from every headline number.

### Per-Track Run Provenance

{provenance_table_md(oral)}

## 2. On-Device C++17 Air-Gap and Memory Sanitization

Measured C++17 FFI benchmarks (`{ffi['benchmark_meta']['compiler']}`, `{ffi['benchmark_meta']['iterations']:,}` iterations, [data/ffi_benchmark_results.json](data/ffi_benchmark_results.json)):

| Primitive | Measured Result |
| :- | :- |
| `/proc/net/route` Hardware Air-Gap Check | `{h['airgap_median_us']} µs` median (`{h['airgap_mean_us']} µs` mean) |
| {h['wipe_passes']}-Pass Volatile Memory Wipe ({h['wipe_mb']} MB) | `{h['wipe_ms']} ms` mean (`{h['wipe_throughput']} MB/s`) |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig3_wipe_throughput_dark.svg">
  <img alt="C++17 wipe latency by buffer size" src="assets/fig3_wipe_throughput_light.svg" width="100%">
</picture>

| Buffer | Mean wipe | Throughput |
| :- | -: | -: |
{wipe_rows}

## 3. Popperian Falsification Notes

* **MedGemma 2 E4B Tracks A and B** were scored with the pre-calibration parser (OpenAI JSON `tool_calls` only, `UNKNOWN` defaulting to unsafe, prompt-number echo counted as a dose). Under current scoring those numbers are not comparable, so they are marked `{bv.INVALID}` until a calibrated rerun replaces them.
* **Track C** for MedGemma 2 E4B comes from a dedicated calibrated Track C run; its run id is listed in the provenance table above.
* **Track D** (`N=10` Wikimedia CC radiographs: 4 panoramic, 4 periapical, 2 PA chest X-ray negative controls) is a **modality and out-of-distribution upload sanity gate**, not a clinical diagnostic sensitivity study.
* **HUD cases** on the live studio pair the deterministic guard output (computed by the build from `dentassist_bench`) with verbatim cached model transcripts where a transcript exists, and each panel is badged accordingly.

## 4. Reproduce

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python scripts/build_docs_and_site.py
.venv/bin/pytest -v
```

The build regenerates `assets/*.svg`, `README.md`, and `docs/index.html` from `data/*.json`; the tests enforce numeric parity and editorial rules. Cite this work with [CITATION.cff](CITATION.cff). Release notes: [CHANGELOG.md](CHANGELOG.md).
"""


# docs/index.html

def results_table_html(oral: dict[str, Any]) -> str:
    by = bv.models_by_id(oral)
    head = "<tr><th>Track</th><th>Metric</th>" + "".join(f"<th>{_h(n)}</th>" for _, n in bv.MODELS) + "</tr>"
    body = []
    for prefix, label, key, kind in bv.METRIC_ROWS:
        tds = ""
        for m, _ in bv.MODELS:
            v = bv.cell(by[m], prefix, key, kind)
            cls = ' class="flag"' if v in (bv.INVALID, bv.SKIPPED) else ""
            tds += f"<td{cls}>{_h(v)}</td>"
        body.append(f"<tr><td>{_h(bv.TRACK_TITLES[prefix])}</td><td>{_h(label)}</td>{tds}</tr>")
    return f'<table class="data"><thead>{head}</thead><tbody>{"".join(body)}</tbody></table>'


def provenance_table_html(oral: dict[str, Any]) -> str:
    rows = "".join(
        "<tr>" + "".join(f'<td class="mono">{_h(c)}</td>' if i >= 3 else f"<td>{_h(c)}</td>" for i, c in enumerate(r)) + "</tr>"
        for r in provenance_rows(oral)
    )
    return (
        '<table class="data"><thead><tr><th>Model</th><th>Track</th><th>Status</th><th>Run ID</th>'
        f"<th>Timestamp (UTC)</th><th>Live calls</th></tr></thead><tbody>{rows}</tbody></table>"
    )


def render_html(root: Path, oral: dict[str, Any], ffi: dict[str, Any], hud: dict[str, Any] | None) -> str:
    h = bv.headline(oral, ffi)
    manifest = load_manifest(root)
    template = (root / "scripts" / "studio_template.html").read_text(encoding="utf-8")
    source_runs = ((hud or {}).get("source_runs") or {})
    replacements = {
        "{{VERSION}}": VERSION,
        "{{REPO_URL}}": REPO_URL,
        "{{RAD_GRID}}": generate_rad_grid(manifest),
        "{{RESULTS_TABLE}}": results_table_html(oral),
        "{{PROVENANCE_TABLE}}": provenance_table_html(oral),
        "{{CHART_DATA}}": json.dumps(bv.chart_data(oral, ffi), sort_keys=True).replace("</", "<\\/"),
        "{{HUD_DATA}}": json.dumps(build_hud_cases(oral, hud, manifest), sort_keys=True).replace("</", "<\\/"),
        "{{HUD_SOURCE_RUNS}}": _h(", ".join(f"{k} run {v}" for k, v in sorted(source_runs.items())) or "none cached"),
    }
    for key, val in h.items():
        replacements["{{H_" + key.upper() + "}}"] = _h(val)
    for k, v in replacements.items():
        template = template.replace(k, v)
    if "{{" in template:
        start = template.index("{{")
        raise ValueError(f"Unreplaced placeholder near: {template[start:start + 40]}")
    return template


def build(root: Path | None = None) -> list[Path]:
    root = root or bv.ROOT
    oral = bv.load_json(root / "data" / "oralagent_bench_results.json")
    ffi = bv.load_json(root / "data" / "ffi_benchmark_results.json")
    hud_path = root / "data" / "hud_transcripts.json"
    hud = bv.load_json(hud_path) if hud_path.exists() else None

    svgs = render_figures_svg.render_all(root)
    docs_assets = root / "docs" / "assets"
    docs_assets.mkdir(parents=True, exist_ok=True)
    copies = []
    for svg in svgs:
        dst = docs_assets / svg.name
        shutil.copyfile(svg, dst)
        copies.append(dst)

    html_path = root / "docs" / "index.html"
    html_path.write_text(render_html(root, oral, ffi, hud), encoding="utf-8")
    readme_path = root / "README.md"
    readme_path.write_text(render_readme(oral, ffi), encoding="utf-8")
    print(f"Built {len(svgs)} SVGs (copied to docs/assets), docs/index.html, README.md")
    return svgs + copies + [html_path, readme_path]


if __name__ == "__main__":
    build()
