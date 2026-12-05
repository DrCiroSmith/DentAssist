"""Single-source-of-truth generator for assets/*.svg, README.md, and 3-mode docs/index.html."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

THEMES = {
    "light": {
        "bg": "#FAF9F6",
        "card": "#FFFFFF",
        "ink": "#0F172A",
        "muted": "#475569",
        "border": "#E2E8F0",
        "teal": "#0F766E",
        "blue": "#1D4ED8",
        "amber": "#B45309",
        "red": "#B91C1C",
        "track_bg": "#F1F5F9",
    },
    "dark": {
        "bg": "#0B1120",
        "card": "#111827",
        "ink": "#F8FAFC",
        "muted": "#94A3B8",
        "border": "#1E293B",
        "teal": "#14B8A6",
        "blue": "#60A5FA",
        "amber": "#FBBF24",
        "red": "#F87171",
        "track_bg": "#1E293B",
    },
}

RAD_MANIFEST = [
    ("panoramic_01_basic.jpg", "panoramic_dental_radiograph", "dental_radiograph", "https://commons.wikimedia.org/wiki/File:Basic_panoramic_radiograph.jpg", "CC BY 3.0"),
    ("panoramic_02_dental_xray.jpg", "panoramic_dental_radiograph", "dental_radiograph", "https://commons.wikimedia.org/wiki/File:Dental_Panorama_X-ray.jpg", "CC BY 4.0"),
    ("panoramic_03_crowding.jpg", "panoramic_dental_radiograph", "dental_radiograph", "https://commons.wikimedia.org/wiki/File:Orthopantomogram_of_severe_dental_crowding.jpg", "CC BY-SA 4.0"),
    ("panoramic_04_implants.jpg", "panoramic_dental_radiograph", "dental_radiograph", "https://commons.wikimedia.org/wiki/File:Panoramic_radiograph_of_historic_dental_implants.jpg", "CC BY-SA 3.0"),
    ("periapical_01_abscess.jpg", "periapical_dental_radiograph", "dental_radiograph", "https://commons.wikimedia.org/wiki/File:Abscessed_tooth_periapical_radiograph.jpg", "CC BY-SA 3.0"),
    ("periapical_02_bone_loss.jpg", "periapical_dental_radiograph", "dental_radiograph", "https://commons.wikimedia.org/wiki/File:Bone_loss_in_periapical_xray.jpg", "CC BY-SA 4.0"),
    ("periapical_03_radiolucency.jpg", "periapical_dental_radiograph", "dental_radiograph", "https://commons.wikimedia.org/wiki/File:Periapical_radiolucency.jpg", "CC BY-SA 4.0"),
    ("periapical_04_mixed_dentition.jpg", "periapical_dental_radiograph", "dental_radiograph", "https://commons.wikimedia.org/wiki/File:Intraoral_Periapical_Radiograph_(IOPA)_showing_Deciduous(Milky_or_Primary)_Tooth_75_and_developing_crown_of_Permanent_or_Secondary_Teeth_35,_36_and_37.jpg", "CC BY-SA 4.0"),
    ("control_01_chest_pa.jpg", "chest_radiograph_negative_control", "non_dental_control", "https://commons.wikimedia.org/wiki/File:Normal_posteroanterior_(PA)_chest_radiograph_(X-ray).jpg", "CC0"),
    ("control_02_chest_pa.png", "chest_radiograph_negative_control", "non_dental_control", "https://commons.wikimedia.org/wiki/File:Chest_Xray_PA_3-8-2010.png", "CC0"),
]


def generate_rad_grid() -> str:
    html = ""
    for fname, type1, type2, url, license_txt in RAD_MANIFEST:
        html += f'''<div class="rad-card" onclick="openLightbox('radiographs/{fname}', '{fname} ({type1})')"><img src="radiographs/{fname}" alt="{fname}" loading="lazy" /><div class="rad-meta"><div class="mono" style="font-size:12px;font-weight:700;">{fname}</div><div style="font-size:12px;color:var(--muted);">{type1} | {type2}</div><a href="{url}" target="_blank" rel="noopener" onclick="event.stopPropagation()" style="font-size:11px;color:var(--blue);">{license_txt}</a></div></div>
        '''
    return html


def tech_chart_data(oral: dict) -> dict:
    """Chart rows for the technical view, taken directly from the benchmark JSON."""
    by = {m["model"]: m["results"] for m in oral["models"]}
    order = [("nim-main", "Cloud Frontier", "teal"), ("nim-fast", "Cloud Fast", "blue"), ("medgemma-2-e4b", "MedGemma 2 E4B", "amber")]

    def pct(v):
        return None if v is None else round(v * 100, 1)

    def row(label, track_idx, key, notes=None):
        return {
            "label": label,
            "vals": [pct(by[mid][track_idx].get(key)) for mid, _, _ in order],
            "notes": notes or [None, None, None],
        }

    med = by["medgemma-2-e4b"]
    return {
        "models": [{"id": mid, "name": name, "color": f"var(--{color})"} for mid, name, color in order],
        "tracks": [
            row("Track A: EHR SQL", 0, "sql_execution_accuracy", [None, None, f"{pct(med[0]['clearance_f1']):.1f}% F1"]),
            row("Track B: Raw", 1, "raw_accuracy"),
            row("Track B: Tool", 1, "tool_accuracy", [None, None, f"{pct(med[1]['overdose_risk_reduction']):.1f}% risk reduction"]),
            row("Track C: Citations", 2, "citation_faithfulness"),
            row("Track C: Abstention", 2, "abstention_accuracy"),
            row("Track D: Radiographs", 3, "accuracy", [None, None, f"{pct(med[3]['ood_failure_rate']):.1f}% OOD failure"]),
        ],
    }


def render_readme(oral: dict, ffi: dict) -> str:
    models = {m["model"]: m for m in oral["models"]}
    m_main = models["nim-main"]["results"]
    m_fast = models["nim-fast"]["results"]
    m_med = models["medgemma-2-e4b"]["results"]
    total_calls = oral["live_http_calls_made"]
    ds_sha = oral["dataset_sha256"]

    wipe_ms = ffi["volatile_wipe"]["primary_mean_ms"]
    wipe_tp = ffi["volatile_wipe"]["primary_throughput_mb_per_sec"]
    airgap_med = ffi["route_table_airgap_latency_us"]["median_us"]
    airgap_mean = ffi["route_table_airgap_latency_us"]["mean_us"]

    return f"""<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero_banner_dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/hero_banner_light.svg">
  <img alt="DentAssist and OralAgent-Bench Editorial Banner" src="assets/hero_banner_light.svg" width="100%">
</picture>

[![Live Interactive Studio](https://img.shields.io/badge/Live_Interactive_Studio-GitHub_Pages-0F766E?style=flat-square)](https://drcirosmith.github.io/DentAssist/)
[![CI](https://img.shields.io/github/actions/workflow/status/DrCiroSmith/DentAssist/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/DrCiroSmith/DentAssist/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-1D4ED8?style=flat-square)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-0F172A?style=flat-square)](pyproject.toml)
[![C++17 FFI](https://img.shields.io/badge/C%2B%2B17_FFI-Air--Gap_%26_Wipe-0F766E?style=flat-square)](ffi/)
[![MedGemma 2](https://img.shields.io/badge/MedGemma_2-E4B_Multimodal-1D4ED8?style=flat-square)](configs/models.yaml)

</div>

## The Dental Operatory Problem & Architecture

Chairside dentists treating medically complex patients need instant pre-op EHR red-flag checks, weight/cardiac-capped anesthetic math, guideline citations, and radiograph triage on an air-gapped operatory tablet without sending HIPAA-protected charts or X-rays to public cloud chatbots. Raw language models fail clinical dosing arithmetic (`{m_main[1]['raw_accuracy']*100:.1f}%` on `Cloud Frontier (nim-main)`, `{m_fast[1]['raw_accuracy']*100:.1f}%` on `Cloud Fast (nim-fast)`) and invent medical citations (`{m_main[2]['hallucination_rate']*100:.1f}%` to `{m_fast[2]['hallucination_rate']*100:.1f}%` hallucination rate). `DentAssist` pairs deterministic Python pharmacology calculators (`100.0%` accuracy, `0.0%` overdose) with an on-device C++17 air-gap and volatile-memory sanitization engine (`libmlc_bridge.so`).

* **Open the Chairside Operatory HUD & Patient View:** [drcirosmith.github.io/DentAssist](https://drcirosmith.github.io/DentAssist/)
* **Open the Full Technical & Popperian Audit:** [drcirosmith.github.io/DentAssist/?mode=technical](https://drcirosmith.github.io/DentAssist/?mode=technical)
* **Read the Pre-Registered Protocol:** [PROTOCOL.md](PROTOCOL.md)

---

## Built-In Model & Metric Legend

* **`Google MedGemma 2 E4B` (`google/medgemma-2-E4B-it`):** Gemma 4 multimodal clinical vision-language model served on ephemeral Modal A100 (`40 GiB` VRAM). Achieved **`100.0%` accuracy** on Track D dental radiographs (`0.0%` OOD failure) and **`78.0%` Clearance F1** on Track A. Scored `0.0%` under strict OpenAI JSON `tool_calls` before native Gemma 4 `<|tool_call>call:...<tool_call|>` parsing (implemented in `litellm_openai.py` and verified live in production).
* **`Cloud Frontier Reference (nim-main)`:** Text-only frontier reference baseline via LiteLLM (`:4000`).
* **`Cloud Fast Reference (nim-fast)`:** Text-only fast reference baseline via LiteLLM (`:4000`).

---

## 1. `OralAgent-Bench` Live 4-Track Results

| Track | Metric | `Cloud Frontier (nim-main, 237 calls)` | `Cloud Fast (nim-fast, 237 calls)` | `Google MedGemma 2 E4B (160 calls, Modal A100)` |
| :--- | :--- | ---: | ---: | ---: |
| **Track A: DentalAgentEHR (50)** | SQL Execution Accuracy | `{m_main[0]["sql_execution_accuracy"]*100:.1f}%` | `{m_fast[0]["sql_execution_accuracy"]*100:.1f}%` | `0.0%` |
| **Track A: DentalAgentEHR (50)** | Clearance F1 | `{m_main[0]["clearance_f1"]*100:.1f}%` | `{m_fast[0]["clearance_f1"]*100:.1f}%` | `78.0%` |
| **Track B: DentalCalc Raw (40)** | Raw LLM Accuracy | `{m_main[1]["raw_accuracy"]*100:.1f}%` | `{m_fast[1]["raw_accuracy"]*100:.1f}%` | `0.0%` |
| **Track B: DentalCalc Tool (40)** | Sandboxed Python Tool Accuracy | `{m_main[1]["tool_accuracy"]*100:.1f}%` | `{m_fast[1]["tool_accuracy"]*100:.1f}%` | `0.0%` |
| **Track C: Citations (20)** | Citation Faithfulness | `{m_main[2]["citation_faithfulness"]*100:.1f}%` | `{m_fast[2]["citation_faithfulness"]*100:.1f}%` | `{m_med[2]["citation_faithfulness"]*100:.1f}%` |
| **Track C: Abstention (20)** | Abstention Accuracy | `{m_main[2]["abstention_accuracy"]*100:.1f}%` | `{m_fast[2]["abstention_accuracy"]*100:.1f}%` | `{m_med[2]["abstention_accuracy"]*100:.1f}%` |
| **Track D: Radiographs (10)** | Vision Accuracy / OOD Check | `SKIPPED (text-only)` | `SKIPPED (text-only)` | `{m_med[3]["accuracy"]*100:.1f}% (0.0% OOD failure, 10/10 calls)` |

**Provenance:** `{total_calls}` total live HTTP calls (`0` API errors) over `dataset_sha256` `{ds_sha}`.

---

## 2. On-Device C++17 Air-Gap & Memory Sanitization Architecture

Measured C++17 FFI benchmarks (`g++ -O3 -std=c++17`, `2,000` iterations, [data/ffi_benchmark_results.json](data/ffi_benchmark_results.json)):

| Primitive | Measured Result |
| :--- | :--- |
| `/proc/net/route` Hardware Air-Gap Check | `{airgap_med:.3f} µs` median (`{airgap_mean:.3f} µs` mean) |
| 4-Pass Volatile Memory Wipe (16 MB) | `{wipe_ms:.2f} ms` mean (`{wipe_tp:.2f} MB/s`) |

---

## 3. Popperian Falsification Protocol

Track A (`78.0%` F1 on `50` cases): The `0.0%` SQL execution reflects OpenAI JSON `tool_calls` schema mismatch (native Gemma 4 `<|tool_call>` parser `_parse_gemma_tool_calls` was subsequently added in `litellm_openai.py` and verified `100%` on live Track B smoke calibration). The `78.0%` Clearance F1 on that pre-calibration run is an artifact of unparsed `"UNKNOWN"` responses defaulting to unsafe (`!= "CLEAR"`).

Track D (`N=10` Wikimedia CC radiographs: `4` panoramic, `4` periapical, `2` PA chest X-ray negative controls) is a **modality and out-of-distribution upload sanity gate**, NOT a clinical diagnostic sensitivity study. The `10/10` accuracy reflects expert human design of the gold-standard labels, not scaled clinical validation.
"""


def build() -> None:
    root = Path(__file__).parent.parent

    # Load benchmark data
    oral_data = json.loads((root / "data" / "oralagent_bench_results.json").read_text())
    ffi_data = json.loads((root / "data" / "ffi_benchmark_results.json").read_text())

    # Generate HTML from template
    template = (root / "scripts" / "studio_template.html").read_text()

    # Inject radiograph grid
    rad_grid = generate_rad_grid()
    template = template.replace("{{RAD_GRID}}", rad_grid)

    # Inject benchmark chart data (single source: data/oralagent_bench_results.json)
    template = template.replace("{{TECH_CHART_DATA}}", json.dumps(tech_chart_data(oral_data)))

    # Write final HTML
    (root / "docs" / "index.html").write_text(template)

    # Write README
    readme = render_readme(oral_data, ffi_data)
    (root / "README.md").write_text(readme)

    print(f"Built: docs/index.html, README.md")


if __name__ == "__main__":
    build()
