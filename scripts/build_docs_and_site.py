"""Single-source-of-truth build: assets/*.svg, README.md, and the 3-mode docs/index.html.

Every published number is read from data/*.json through scripts/bench_view.py. Running this
script twice on the same data produces byte-identical outputs.
"""

from __future__ import annotations

import hashlib
import json
import re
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
CARTRIDGE_ML = 1.8  # dental cartridge volume used by dentassist_bench.calculators for 2% lidocaine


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


_TOOTH = re.compile(r"#(\d{1,2}|[A-T])\b")
_RAW_CARTRIDGES = re.compile(r'"max_cartridges"\s*:\s*([0-9]+(?:\.[0-9]+)?)')


def _tooth(procedure: str) -> str | None:
    m = _TOOTH.search(procedure)
    return m.group(1) if m else None


def _raw_cartridges(models: dict[str, Any]) -> dict[str, float | None]:
    """max_cartridges parsed from each cached verbatim raw reply (None when the reply has no such field)."""
    out: dict[str, float | None] = {}
    for mid, t in models.items():
        m = _RAW_CARTRIDGES.search(((t or {}).get("raw") or {}).get("response_text") or "")
        out[mid] = float(m.group(1)) if m else None
    return out


def _ehr_case(conn: sqlite3.Connection, ehr_cases: list[Any], cached: dict[str, Any], needle: str,
              title: str, guideline: str, patient_text: str) -> dict[str, Any]:
    case = _pick_ehr_case(ehr_cases, needle, "HOLD_AND_CONSULT")
    sql, clearance = oracle_ehr_decision(conn, case.patient_id)
    facts = _ehr_facts(conn, case.patient_id)
    return {
        "kind": "ehr", "case_id": case.patient_id, "title": title,
        "subtitle": f"Track A case {case.patient_id}: {case.planned_procedure}",
        "facts": facts,
        "tooth": _tooth(facts["procedure"]["procedure_name"]),
        "dentition": "adult",
        "guard": {"clearance": clearance, "sql": sql, "expected": case.expected_clearance},
        "models": cached.get(case.patient_id, {}),
        "guideline": guideline,
        "patient": patient_text,
    }


def _calc_case(calc: dict[str, Any], cached: dict[str, Any], cid: str, title: str, dentition: str,
               guideline: str, patient_text: str) -> dict[str, Any]:
    c = calc[cid]
    models = cached.get(cid, {})
    return {
        "kind": "calc", "case_id": cid, "title": title,
        "subtitle": f"Track B case {cid}: {c.family}",
        "prompt": c.prompt,
        "tooth": None,
        "dentition": dentition,
        "weight_kg": c.tool_args.get("weight_kg"),
        "cartridge_ml": CARTRIDGE_ML,
        "raw_cartridges": _raw_cartridges(models),
        "guard": {"tool": c.tool_name, "args": c.tool_args, "output": execute_calculator_tool(c.tool_name, c.tool_args)},
        "models": models,
        "guideline": guideline,
        "patient": patient_text,
    }


def build_hud_cases(oral: dict[str, Any], hud: dict[str, Any] | None, manifest: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Five HUD cases in studio order: MRONJ, cardiac cap, warfarin INR, pediatric cap, non-dental upload."""
    conn, ehr_cases = build_synthetic_ehr_db()
    calc = {c.case_id: c for c in build_calc_cases()}
    cached = (hud or {}).get("cases", {})
    med = bv.models_by_id(oral)["medgemma-2-e4b"]

    mronj = _ehr_case(
        conn, ehr_cases, cached, "mronj", "MRONJ risk, IV zoledronic acid",
        "AAOMS 2022 MRONJ position paper: for cancer patients on IV antiresorptives, avoid dentoalveolar surgery where possible, consider alternatives such as root canal treatment, and coordinate with oncology.",
        "Because you receive an IV bone medicine, jaw surgery carries a higher risk for you. Before deciding anything, I am talking with your oncologist about options that may avoid removing this tooth.",
    )
    warfarin = _ehr_case(
        conn, ehr_cases, cached, "anticoag_inr", "Warfarin with elevated INR",
        "Rule used in this benchmark: INR above 3.5 before invasive treatment means hold and consult the prescriber.",
        "Your blood thinner level is above my safe limit for surgery today. I am checking with your physician so the extraction can happen without excess bleeding.",
    )
    cardiac = _calc_case(
        calc, cached, "CALC-CARD-01", "Cardiac epinephrine cap", "adult",
        "Cardiac patients: cap total epinephrine at 0.04 mg per appointment and respect the anesthetic weight cap.",
        "Because of your heart history, a calculator sets a strict limit on the numbing medicine that contains adrenaline, and I stay under it.",
    )
    pediatric = _calc_case(
        calc, cached, "CALC-LIDO-04", "Pediatric weight-capped lidocaine", "primary",
        "Pediatric local anesthesia: 2% lidocaine 4.4 mg/kg maximum, 300 mg absolute cap, 36 mg per 1.8 mL cartridge.",
        "For children, the numbing dose is calculated from exact body weight, so it stays safe and comfortable.",
    )
    ctrl = next(i for i in manifest if i["expected_label"] != "dental_radiograph")
    d_run = bv.track_run(med, "Track D")
    vision = {
        "kind": "vision", "case_id": ctrl["id"], "title": "Non-dental upload guard",
        "subtitle": f"Track D control {ctrl['id']}: {ctrl['filename']}",
        "image": f"radiographs/{ctrl['filename']}",
        "tooth": None,
        "dentition": "adult",
        "guard": {"expected": ctrl["expected_label"], "finding": ctrl["finding_ground_truth"], "license": ctrl["license"],
                  "modality": ctrl["modality"], "source_url": ctrl["source_url"]},
        "aggregate": {
            "control_rejection": bv.cell(med, "Track D", "control_rejection_accuracy"),
            "accuracy": bv.cell(med, "Track D", "accuracy"),
            "run_id": d_run["run_id"],
        },
        "models": {},
        "guideline": "Modality sanity gate: a non-dental image must be rejected before any dental interpretation.",
        "patient": "Test upload for this demonstration: a non-dental X-ray should be set aside, so only dental images are reviewed.",
    }
    return [mronj, cardiac, warfarin, pediatric, vision]


# Track D counts and SHA-256 provenance

def track_d_counts(oral: dict[str, Any], manifest: list[dict[str, Any]]) -> dict[str, str]:
    """Correct-of-N counts for MedGemma 2 E4B Track D, derived from the accuracy fields and the manifest."""
    r = bv.track_result(bv.models_by_id(oral)["medgemma-2-e4b"], "Track D")
    n = int(r["cases"])
    n_ctrl = sum(1 for i in manifest if i["expected_label"] != "dental_radiograph")
    return {
        "TRACKD_N": str(n),
        "TRACKD_CORRECT": str(round(float(r["accuracy"]) * n)),
        "TRACKD_CTRL_N": str(n_ctrl),
        "TRACKD_CTRL_CORRECT": str(round(float(r["control_rejection_accuracy"]) * n_ctrl)),
    }


def medgemma_status(oral: dict[str, Any]) -> dict[str, str]:
    med = bv.models_by_id(oral)["medgemma-2-e4b"]
    runs = {p: bv.track_run(med, p) for p in ("Track A", "Track B", "Track C", "Track D")}
    invalid = [p for p, r in runs.items() if r["status"] != "VALID"]
    hardware = sorted({str(r["hardware"]) for r in runs.values() if r["hardware"]})
    return {
        "MG_INVALID_TRACKS": " and ".join(invalid) if invalid else "none",
        "MG_INVALID_COUNT": str(len(invalid)),
        "MG_HARDWARE": "; ".join(hardware) or "not recorded",
    }


PROVENANCE_FILES = (
    ("Benchmark results", "data/oralagent_bench_results.json"),
    ("C++17 FFI benchmarks", "data/ffi_benchmark_results.json"),
    ("Cached HUD transcripts", "data/hud_transcripts.json"),
    ("Track D radiograph manifest", "dentassist_bench/data/radiographs/manifest.json"),
    ("C++17 bridge source", "ffi/mlc_llm_bridge.cpp"),
    ("Vendored Anime.js 5.0.1", "docs/vendor/anime.min.js"),
)


def sha_grid_html(root: Path, oral: dict[str, Any]) -> str:
    cells = [("Track dataset (dataset_sha256)", "recorded in results JSON", oral["dataset_sha256"])]
    for label, rel in PROVENANCE_FILES:
        p = root / rel
        if p.exists():
            cells.append((label, rel, hashlib.sha256(p.read_bytes()).hexdigest()))
    return "".join(
        f'<div><dt>{_h(label)}</dt><dd class="path">{_h(rel)}</dd><dd class="hash">{_h(digest)}</dd></div>'
        for label, rel, digest in cells
    )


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
| Python dose calculators through a tool call: `{h['tool_accuracy']}` of answers match, `{h['tool_overdose']}` overdose rate (the calculator defines the expected value) | Citation hallucination with the passages supplied: `{h['hallucination_range']}` (20 cases) |
| Read-only SQLite EHR gate (`SELECT` and `WITH` only) | Free-text dosing has no tool trace to audit |
| Route-table parser for the air-gap check: `{h['airgap_median_us']} µs` median on a fixed sample table | Raw free-text dosing math: `{h['raw_accuracy_range']}` exact match, `{h['raw_whole_range']}` with the whole-cartridge floor accepted (post hoc), `{h['raw_overdose_range']}` overdose |
| C++17 {h['wipe_passes']}-pass {h['wipe_mb']} MB RAM wipe: `{h['wipe_ms']} ms` mean | No pixel access for text-only models (Track D skipped) |

**Integration status:** The air-gap check and the RAM wipe are C++17 functions in this repository. The app does not call them yet, its on-device inference is simulated, and no benchmark ran on a tablet.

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

## 2. C++17 Air-Gap and Memory Sanitization Functions

Measured C++17 FFI benchmarks (`{ffi['benchmark_meta']['compiler']}`, `{ffi['benchmark_meta']['iterations']:,}` iterations, [data/ffi_benchmark_results.json](data/ffi_benchmark_results.json)):

| Primitive | Measured Result |
| :- | :- |
| Route-table parse on a fixed sample string (not the full system check) | `{h['airgap_median_us']} µs` median (`{h['airgap_mean_us']} µs` mean) |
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
            tds += f'<td{cls} data-label="{_h(dict(bv.MODELS)[m])}">{_h(v)}</td>'
        body.append(f'<tr><td data-label="Track">{_h(bv.TRACK_TITLES[prefix])}</td><td data-label="Metric">{_h(label)}</td>{tds}</tr>')
    return f'<table class="data"><thead>{head}</thead><tbody>{"".join(body)}</tbody></table>'


def provenance_table_html(oral: dict[str, Any]) -> str:
    heads = ("Model", "Track", "Status", "Run ID", "Timestamp (UTC)", "Live calls")
    rows = "".join(
        "<tr>"
        + "".join(f'<td{" class=" + chr(34) + "mono" + chr(34) if i >= 3 else ""} data-label="{heads[i]}">{_h(c)}</td>' for i, c in enumerate(r))
        + "</tr>"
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
        "{{SHA_GRID}}": sha_grid_html(root, oral),
        "{{FFI_COMPILER}}": _h(ffi["benchmark_meta"]["compiler"]),
        "{{FFI_ITERATIONS}}": _h(f"{ffi['benchmark_meta']['iterations']:,}"),
    }
    for k, v in {**track_d_counts(oral, manifest), **medgemma_status(oral)}.items():
        replacements["{{" + k + "}}"] = _h(v)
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
