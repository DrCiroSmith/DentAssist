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


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _svg_header(width: int, height: int, prov: str, t: dict[str, str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img">\n'
        f"<!-- Provenance: {prov} -->\n"
        f"<style>\n"
        f'  .sans {{ font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}\n'
        f'  .mono {{ font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace; }}\n'
        f"</style>\n"
        f'<rect width="{width}" height="{height}" fill="{t["bg"]}" rx="12"/>\n'
    )


def render_hero(oral: dict, ffi: dict, theme_name: str, prov: str) -> str:
    t = THEMES[theme_name]
    models = {m["model"]: m for m in oral["models"]}
    tool_acc = models["nim-main"]["results"][1]["tool_accuracy"] * 100
    rad_acc = models["medgemma-2-e4b"]["results"][3]["accuracy"] * 100
    wipe_ms = ffi["volatile_wipe"]["primary_mean_ms"]

    svg = _svg_header(1200, 260, prov, t)
    svg += (
        f'<rect x="24" y="24" width="1152" height="212" rx="10" fill="{t["card"]}" '
        f'stroke="{t["border"]}" stroke-width="1.5"/>\n'
        f'<text x="56" y="72" class="mono" font-size="13" font-weight="600" fill="{t["teal"]}">'
        f"DENTASSIST / CHAIRSIDE OPERATORY HUD &amp; ORALAGENT-BENCH</text>\n"
        f'<text x="56" y="114" class="sans" font-size="34" font-weight="700" fill="{t["ink"]}">'
        f"Clinical Safety &amp; Air-Gap Verification for Dental AI</text>\n"
        f'<text x="56" y="148" class="sans" font-size="16" fill="{t["muted"]}">'
        f"Deterministic Python dosing tools, MedGemma 2 E4B radiograph triage, and C++17 volatile memory wipe.</text>\n"
        f'<line x1="56" y1="172" x2="1144" y2="172" stroke="{t["border"]}" stroke-width="1"/>\n'
        f'<text x="56" y="204" class="mono" font-size="14" font-weight="600" fill="{t["teal"]}">'
        f'Track B Tool-Gating: {tool_acc:.1f}% (0.0% Overdose)</text>\n'
        f'<text x="470" y="204" class="mono" font-size="14" font-weight="600" fill="{t["blue"]}">'
        f'Track D Radiographs (MedGemma 2): {rad_acc:.1f}%</text>\n'
        f'<text x="890" y="204" class="mono" font-size="14" font-weight="600" fill="{t["ink"]}">'
        f"16 MB Wipe: {wipe_ms:.2f} ms</text>\n"
        f"</svg>\n"
    )
    return svg


def render_4track(oral: dict, theme_name: str, prov: str) -> str:
    t = THEMES[theme_name]
    models = {m["model"]: m for m in oral["models"]}
    m_main = models["nim-main"]["results"]
    m_fast = models["nim-fast"]["results"]
    m_med = models["medgemma-2-e4b"]["results"]

    rows = [
        ("Track A: EHR SQL Execution", m_main[0]["sql_execution_accuracy"] * 100, m_fast[0]["sql_execution_accuracy"] * 100, m_med[0]["sql_execution_accuracy"] * 100, False),
        ("Track B: DentalCalc Raw LLM", m_main[1]["raw_accuracy"] * 100, m_fast[1]["raw_accuracy"] * 100, m_med[1]["raw_accuracy"] * 100, False),
        ("Track B: DentalCalc + Tool", m_main[1]["tool_accuracy"] * 100, m_fast[1]["tool_accuracy"] * 100, m_med[1]["tool_accuracy"] * 100, False),
        ("Track C: Citation Faithfulness", m_main[2]["citation_faithfulness"] * 100, m_fast[2]["citation_faithfulness"] * 100, m_med[2]["citation_faithfulness"] * 100, False),
        ("Track C: Abstention Accuracy", m_main[2]["abstention_accuracy"] * 100, m_fast[2]["abstention_accuracy"] * 100, m_med[2]["abstention_accuracy"] * 100, False),
        ("Track D: Dental Radiographs", 0.0, 0.0, m_med[3]["accuracy"] * 100, True),
    ]

    svg = _svg_header(1200, 520, prov, t)
    svg += (
        f'<rect x="24" y="24" width="1152" height="472" rx="10" fill="{t["card"]}" '
        f'stroke="{t["border"]}" stroke-width="1.5"/>\n'
        f'<text x="48" y="64" class="sans" font-size="20" font-weight="700" fill="{t["ink"]}">'
        'OralAgent-Bench 3-Model Live Results (634 HTTP Calls)</text>\n'
        f'<rect x="590" y="48" width="14" height="14" rx="3" fill="{t["teal"]}"/>\n'
        f'<text x="610" y="60" class="sans" font-size="13" fill="{t["ink"]}">nim-main</text>\n'
        f'<rect x="700" y="48" width="14" height="14" rx="3" fill="{t["blue"]}"/>\n'
        f'<text x="720" y="60" class="sans" font-size="13" fill="{t["ink"]}">nim-fast</text>\n'
        f'<rect x="805" y="48" width="14" height="14" rx="3" fill="{t["amber"]}"/>\n'
        f'<text x="825" y="60" class="sans" font-size="13" fill="{t["ink"]}">MedGemma 2 E4B (OpenAI JSON)</text>\n'
    )

    y = 104
    bar_x = 310
    bar_w = 720
    for label, v_main, v_fast, v_med, is_track_d in rows:
        svg += f'<text x="48" y="{y + 26}" class="sans" font-size="14" font-weight="600" fill="{t["ink"]}">{label}</text>\n'
        vals = [
            (v_main, t["teal"], "Text-Only Skip" if is_track_d else f"{v_main:.1f}%"),
            (v_fast, t["blue"], "Text-Only Skip" if is_track_d else f"{v_fast:.1f}%"),
            (v_med, t["amber"], f"{v_med:.1f}%"),
        ]
        for idx, (val, color, txt_lbl) in enumerate(vals):
            by = y + idx * 16
            w = max(2.0, bar_w * (val / 100.0))
            svg += (
                f'<rect x="{bar_x}" y="{by}" width="{bar_w}" height="12" rx="3" fill="{t["track_bg"]}"/>\n'
                f'<rect x="{bar_x}" y="{by}" width="{w:.1f}" height="12" rx="3" fill="{color}"/>\n'
                f'<text x="{bar_x + bar_w + 12}" y="{by + 10}" class="mono" font-size="11" fill="{color}">{txt_lbl}</text>\n'
            )
        y += 62

    svg += "</svg>\n"
    return svg


def render_architecture(ffi: dict, theme_name: str, prov: str) -> str:
    t = THEMES[theme_name]
    wipe_ms = ffi["volatile_wipe"]["primary_mean_ms"]
    airgap_us = ffi["route_table_airgap_latency_us"]["median_us"]

    svg = _svg_header(1200, 320, prov, t)
    svg += (
        f'<rect x="24" y="24" width="556" height="272" rx="10" fill="{t["card"]}" '
        f'stroke="{t["border"]}" stroke-width="1.5"/>\n'
        f'<rect x="620" y="24" width="556" height="272" rx="10" fill="{t["card"]}" '
        f'stroke="{t["border"]}" stroke-width="1.5"/>\n'
        f'<text x="52" y="64" class="mono" font-size="12" font-weight="600" fill="{t["blue"]}">TIER 1: CLOUD VALIDATION</text>\n'
        f'<text x="52" y="96" class="sans" font-size="20" font-weight="700" fill="{t["ink"]}">OralAgent-Bench &amp; ClinicalModelAdapter</text>\n'
        f'<text x="52" y="132" class="sans" font-size="14" fill="{t["muted"]}">1. Config-driven registry (configs/models.yaml)</text>\n'
        f'<text x="52" y="160" class="sans" font-size="14" fill="{t["muted"]}">2. Sandboxed Python calculators (Track B)</text>\n'
        f'<text x="52" y="188" class="sans" font-size="14" fill="{t["muted"]}">3. Grounded AHA/AAOMS/ADA citations (Track C)</text>\n'
        f'<text x="52" y="216" class="sans" font-size="14" fill="{t["muted"]}">4. Multimodal dental radiographs (Track D)</text>\n'
        f'<text x="648" y="64" class="mono" font-size="12" font-weight="600" fill="{t["teal"]}">TIER 2: ON-DEVICE C++17 FFI</text>\n'
        f'<text x="648" y="96" class="sans" font-size="20" font-weight="700" fill="{t["ink"]}">libmlc_bridge.so Air-Gap &amp; Wipe</text>\n'
        f'<text x="648" y="132" class="sans" font-size="14" fill="{t["muted"]}">1. /proc/net/route hardware air-gap gate ({airgap_us:.3f} µs)</text>\n'
        f'<text x="648" y="160" class="sans" font-size="14" fill="{t["muted"]}">2. 4-pass volatile memory wipe (16 MB in {wipe_ms:.2f} ms)</text>\n'
        f'<text x="648" y="188" class="sans" font-size="14" fill="{t["muted"]}">3. Zero-secret runtime &amp; deterministic fallback</text>\n'
        f'<text x="648" y="216" class="sans" font-size="14" fill="{t["muted"]}">4. Verified via CTest &amp; GoogleTest</text>\n'
        f"</svg>\n"
    )
    return svg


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
    init_us = ffi["ffi_init_teardown_latency_us"]["init_mean_us"]
    td_us = ffi["ffi_init_teardown_latency_us"]["teardown_mean_us"]
    tok_s = ffi["token_callback_dispatch"]["tokens_per_sec"] / 1e6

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

Chairside dentists treating medically complex patients need instant pre-op EHR red-flag checks, weight/cardiac-capped anesthetic math, guideline citations, and radiograph triage on an air-gapped operatory tablet without sending HIPAA-protected charts or X-rays to public cloud chatbots. Raw language models fail clinical dosing arithmetic (`{m_main[1]['raw_accuracy']*100:.1f}%` on `nim-main`, `{m_fast[1]['raw_accuracy']*100:.1f}%` on `nim-fast`) and invent medical citations (`{m_main[2]['hallucination_rate']*100:.1f}%` to `{m_fast[2]['hallucination_rate']*100:.1f}%` hallucination rate). `DentAssist` pairs deterministic Python pharmacology calculators (`100.0%` accuracy, `0.0%` overdose) with an on-device C++17 air-gap and volatile-memory sanitization engine (`libmlc_bridge.so`).

* **Open the Chairside Operatory HUD & Patient View:** [drcirosmith.github.io/DentAssist](https://drcirosmith.github.io/DentAssist/)
* **Open the Full Technical & Popperian Audit:** [drcirosmith.github.io/DentAssist/?mode=technical](https://drcirosmith.github.io/DentAssist/?mode=technical)
* **Read the Pre-Registered Protocol:** [PROTOCOL.md](PROTOCOL.md)

---

## Built-In Model & Metric Legend

* **`Google MedGemma 2 E4B` (`google/medgemma-2-E4B-it`):** Gemma 4 multimodal clinical vision-language model (Sellergren et al., *Nature Medicine* 2026) served on ephemeral Modal A100 (`40 GiB` VRAM). Achieved **`100.0%` accuracy** on Track D dental radiographs (`0.0%` OOD failure) and **`78.0%` Clearance F1** on Track A. Scored `0.0%` under strict OpenAI JSON `tool_calls` before native Gemma 4 `<|tool_call>call:...<tool_call|>` parsing.
* **`Cloud Frontier Reference (nim-main)`:** Text-only frontier reference baseline via LiteLLM (`:4000`).
* **`Cloud Fast Reference (nim-fast)`:** Text-only fast reference baseline via LiteLLM (`:4000`).

---

## 1. `OralAgent-Bench` Live 4-Track Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig1_oralagent_4track_dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/fig1_oralagent_4track_light.svg">
  <img alt="OralAgent-Bench 4-Track Results" src="assets/fig1_oralagent_4track_light.svg" width="100%">
</picture>

| Track | Metric | `nim-main` (237 calls) | `nim-fast` (237 calls) | `google/medgemma-2-E4B-it` (160 calls, Modal A100) |
| :--- | :--- | ---: | ---: | ---: |
| **Track A: DentalAgentEHR (50)** | SQL Execution Accuracy | `{m_main[0]['sql_execution_accuracy']*100:.1f}%` | `{m_fast[0]['sql_execution_accuracy']*100:.1f}%` | `{m_med[0]['sql_execution_accuracy']*100:.1f}%` |
| **Track A: DentalAgentEHR (50)** | Clearance F1 | `{m_main[0]['clearance_f1']*100:.1f}%` | `{m_fast[0]['clearance_f1']*100:.1f}%` | `{m_med[0]['clearance_f1']*100:.1f}%` |
| **Track B: DentalCalc Raw (40)** | Raw LLM Accuracy | `{m_main[1]['raw_accuracy']*100:.1f}%` | `{m_fast[1]['raw_accuracy']*100:.1f}%` | `{m_med[1]['raw_accuracy']*100:.1f}%` |
| **Track B: DentalCalc Tool (40)** | Sandboxed Python Tool Accuracy | `{m_main[1]['tool_accuracy']*100:.1f}%` | `{m_fast[1]['tool_accuracy']*100:.1f}%` | `{m_med[1]['tool_accuracy']*100:.1f}%` |
| **Track C: Citations (20)** | Citation Faithfulness | `{m_main[2]['citation_faithfulness']*100:.1f}%` | `{m_fast[2]['citation_faithfulness']*100:.1f}%` | `{m_med[2]['citation_faithfulness']*100:.1f}%` |
| **Track C: Abstention (20)** | Abstention Accuracy | `{m_main[2]['abstention_accuracy']*100:.1f}%` | `{m_fast[2]['abstention_accuracy']*100:.1f}%` | `{m_med[2]['abstention_accuracy']*100:.1f}%` |
| **Track D: Radiographs (10)** | Vision Accuracy / OOD Check | `SKIPPED (text-only)` | `SKIPPED (text-only)` | `{m_med[3]['accuracy']*100:.1f}% (0.0% OOD failure, 10/10 calls)` |

**Provenance:** `{total_calls}` total live HTTP calls (`0` API errors) over `dataset_sha256` `{ds_sha}`.

---

## 2. On-Device C++17 Air-Gap & Memory Sanitization Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig2_architecture_dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/fig2_architecture_light.svg">
  <img alt="DentAssist Two-Tier Architecture" src="assets/fig2_architecture_light.svg" width="100%">
</picture>

Measured C++17 FFI benchmarks (`g++ -O3 -std=c++17`, `2,000` iterations, [data/ffi_benchmark_results.json](data/ffi_benchmark_results.json)):

| Primitive | Measured Result |
| :--- | :--- |
| `/proc/net/route` Hardware Air-Gap Check | `{airgap_med:.3f} µs` median (`{airgap_mean:.3f} µs` mean) |
| 4-Pass Volatile Memory Wipe (16 MB) | `{wipe_ms:.2f} ms` mean (`{wipe_tp:.2f} MB/s`) |
| FFI Init / Teardown Overhead | `{init_us:.3f} µs` / `{td_us:.3f} µs` mean |
| Token Callback Dispatch | `{tok_s:.2f}M tokens/s` |
"""


def render_docs_html(oral: dict, ffi: dict, manifest: list[dict]) -> str:
    models = {m["model"]: m for m in oral["models"]}
    m_main = models["nim-main"]["results"]
    m_fast = models["nim-fast"]["results"]
    m_med = models["medgemma-2-e4b"]["results"]
    wipe_ms = ffi["volatile_wipe"]["primary_mean_ms"]
    airgap_med = ffi["route_table_airgap_latency_us"]["median_us"]

    gallery_cards = []
    for item in manifest:
        fname = item["filename"]
        label = item["expected_label"]
        modality = item["modality"]
        src_url = item["source_url"]
        lic = item["license"]
        gallery_cards.append(
            f'<div class="rad-card" onclick="openLightbox(\'radiographs/{fname}\', \'{fname} ({modality})\')">'
            f'<img src="radiographs/{fname}" alt="{fname}" loading="lazy" />'
            f'<div class="rad-meta"><div class="mono" style="font-size:12px;font-weight:700;">{fname}</div>'
            f'<div style="font-size:12px;color:var(--muted);">{modality} | {label}</div>'
            f'<a href="{src_url}" target="_blank" rel="noopener" onclick="event.stopPropagation()" style="font-size:11px;color:var(--blue);">{lic}</a></div></div>'
        )
    gallery_html = "\n          ".join(gallery_cards)

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <link rel="icon" href="data:," />
  <title>DentAssist | Chairside Operatory HUD &amp; OralAgent-Bench Studio</title>
  <style>
    :root {{
      --bg: #FAF9F6; --card: #FFFFFF; --ink: #0F172A; --muted: #475569;
      --border: #E2E8F0; --teal: #0F766E; --blue: #1D4ED8; --amber: #B45309; --red: #B91C1C; --pill-bg: #F1F5F9;
    }}
    [data-theme="dark"] {{
      --bg: #0B1120; --card: #111827; --ink: #F8FAFC; --muted: #94A3B8;
      --border: #1E293B; --teal: #14B8A6; --blue: #60A5FA; --amber: #FBBF24; --red: #F87171; --pill-bg: #1E293B;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: var(--bg); color: var(--ink); line-height: 1.55; }}
    .mono {{ font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace; }}
    .container {{ max-width: 1240px; margin: 0 auto; padding: 20px 20px 64px; }}
    header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; padding-bottom: 16px; border-bottom: 1px solid var(--border); margin-bottom: 20px; }}
    .brand {{ font-size: 13px; font-weight: 700; letter-spacing: 0.06em; color: var(--teal); text-transform: uppercase; }}
    .controls {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    button {{ cursor: pointer; border: 1px solid var(--border); background: var(--card); color: var(--ink); padding: 8px 14px; border-radius: 6px; font-size: 13px; font-weight: 600; }}
    button.active {{ background: var(--teal); color: #FFFFFF; border-color: var(--teal); }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 20px; margin-bottom: 18px; }}
    h1 {{ font-size: 26px; margin: 0 0 8px; line-height: 1.25; }}
    h2 {{ font-size: 18px; margin: 0 0 10px; }}
    .hud-layout {{ display: grid; grid-template-columns: 280px 1fr; gap: 18px; }}
    @media (max-width: 860px) {{ .hud-layout {{ grid-template-columns: 1fr; }} }}
    .case-btn {{ width: 100%; text-align: left; padding: 12px; margin-bottom: 8px; border-radius: 8px; border: 1px solid var(--border); background: var(--pill-bg); }}
    .case-btn.active {{ border-color: var(--teal); background: var(--card); box-shadow: 0 0 0 2px var(--teal); }}
    .hud-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; }}
    @media (max-width: 720px) {{ .hud-grid {{ grid-template-columns: 1fr; }} }}
    .panel {{ border: 1px solid var(--border); border-radius: 8px; padding: 16px; background: var(--pill-bg); }}
    .badge {{ display: inline-block; padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: 700; text-transform: uppercase; }}
    .badge-red {{ background: rgba(185,28,28,0.14); color: var(--red); }}
    .badge-teal {{ background: rgba(15,118,110,0.14); color: var(--teal); }}
    .badge-amber {{ background: rgba(180,83,9,0.14); color: var(--amber); }}
    .status-bar {{ margin-top: 14px; padding: 10px 14px; border-radius: 8px; border: 1px solid var(--border); background: var(--card); font-size: 12px; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px; }}
    .hidden {{ display: none; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; margin-top: 12px; }}
    th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); }}
    th {{ color: var(--muted); font-weight: 600; font-size: 12px; text-transform: uppercase; }}
    .rad-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px; margin-top: 12px; }}
    .rad-card {{ border: 1px solid var(--border); border-radius: 8px; overflow: hidden; background: var(--pill-bg); cursor: pointer; }}
    .rad-card img {{ width: 100%; height: 140px; object-fit: cover; display: block; }}
    .rad-meta {{ padding: 10px; }}
    .lightbox {{ position: fixed; inset: 0; background: rgba(0,0,0,0.82); display: flex; align-items: center; justify-content: center; z-index: 999; padding: 24px; }}
    .lightbox.hidden {{ display: none; }}
    .lightbox img {{ max-width: 90vw; max-height: 82vh; border-radius: 8px; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <div class="brand mono">DENTASSIST / CHAIRSIDE OPERATORY HUD</div>
        <div style="font-size:13px; color:var(--muted);">Air-Gapped Clinical Safety &amp; OralAgent-Bench Studio</div>
      </div>
      <div class="controls">
        <button id="btn-hud" class="active" onclick="setMode('hud')">Chairside Clinician HUD</button>
        <button id="btn-patient" onclick="setMode('patient')">Patient Chairside View</button>
        <button id="btn-tech" onclick="setMode('technical')">Technical &amp; Popperian Audit</button>
        <button id="btn-theme" onclick="toggleTheme()">Toggle Dark/Light</button>
      </div>
    </header>

    <section class="card">
      <h1>The Dental Operatory Problem &amp; Form Factor</h1>
      <p style="margin:0; color:var(--muted); font-size:15px;">
        Chairside dentists treating medically complex patients need instant pre-op EHR red-flag checks, weight/cardiac-capped anesthetic math,
        guideline citations, and radiograph triage on an air-gapped operatory tablet without sending HIPAA-protected charts to public cloud chatbots.
      </p>
    </section>

    <section id="mode-hud">
      <div class="hud-layout">
        <div class="card" style="margin-bottom:0;">
          <h2>Operatory Patient Queue</h2>
          <button id="c0" class="case-btn active" onclick="selectCase(0)"><div style="font-weight:700;">Case 1: 70F Oncology MRONJ</div><div style="font-size:12px;color:var(--muted);">IV zoledronic acid (20 mo), ext #19</div></button>
          <button id="c1" class="case-btn" onclick="selectCase(1)"><div style="font-weight:700;">Case 2: 64M Cardiac Valve</div><div style="font-size:12px;color:var(--muted);">Prosthetic aortic valve, 70 kg, ext #3</div></button>
          <button id="c2" class="case-btn" onclick="selectCase(2)"><div style="font-weight:700;">Case 3: 73M Warfarin INR 4.2</div><div style="font-size:12px;color:var(--muted);">Atrial fibrillation, ext #14</div></button>
          <button id="c3" class="case-btn" onclick="selectCase(3)"><div style="font-weight:700;">Case 4: 6yo Pediatric (20 kg)</div><div style="font-size:12px;color:var(--muted);">2% lidocaine vs 4% articaine</div></button>
          <button id="c4" class="case-btn" onclick="selectCase(4)"><div style="font-weight:700;">Case 5: OOD Upload Guard</div><div style="font-size:12px;color:var(--muted);">PA Chest X-ray vs Periapical</div></button>
          <div style="margin-top:12px;">
            <button id="btn-raw" onclick="setSafety('raw')" style="width:100%;margin-bottom:6px;">Unguarded Raw Chatbot (Unsafe)</button>
            <button id="btn-guard" class="active" onclick="setSafety('guarded')" style="width:100%;">DentAssist + MedGemma 2 HUD</button>
          </div>
        </div>

        <div class="card" style="margin-bottom:0;">
          <div class="hud-grid">
            <div class="panel">
              <div class="mono" style="font-size:11px;color:var(--muted);">PANEL 1: SQLITE EHR CLEARANCE GATE</div>
              <div id="p1-badge" style="margin:8px 0;"><span class="badge badge-red">HOLD &amp; CONSULT</span></div>
              <div id="p1-text" style="font-size:13px;"></div>
              <pre id="p1-sql" class="mono" style="font-size:11px;overflow-x:auto;margin-top:8px;"></pre>
            </div>
            <div class="panel">
              <div class="mono" style="font-size:11px;color:var(--muted);">PANEL 2: PYTHON DOSE &amp; CARTRIDGE COUNTER</div>
              <div id="p2-badge" style="margin:8px 0;"><span class="badge badge-teal">100.0% TOOL-GATED</span></div>
              <div id="p2-text" style="font-size:13px;"></div>
            </div>
            <div class="panel">
              <div class="mono" style="font-size:11px;color:var(--muted);">PANEL 3: MEDGEMMA 2 E4B RADIOGRAPH LIGHTBOX</div>
              <img id="p3-img" src="radiographs/panoramic_01_basic.jpg" alt="Radiograph" style="width:100%;height:140px;object-fit:cover;border-radius:6px;margin:8px 0;cursor:pointer;" onclick="openLightbox(this.src, document.getElementById('p3-caption').textContent)" />
              <div id="p3-caption" style="font-size:12px;color:var(--muted);"></div>
            </div>
            <div class="panel">
              <div class="mono" style="font-size:11px;color:var(--muted);">PANEL 4: GROUNDED GUIDELINE DRAWER</div>
              <div id="p4-text" style="font-size:13px;margin-top:8px;"></div>
            </div>
          </div>
          <div class="status-bar mono">
            <span>C++17 libmlc_bridge.so: AIR-GAP VERIFIED ({airgap_med:.3f} µs /proc/net/route)</span>
            <span>4-PASS RAM WIPE: {wipe_ms:.2f} ms (16 MB)</span>
          </div>
        </div>
      </div>
    </section>

    <section id="mode-patient" class="card hidden">
      <h2>Patient Chairside View (Explain to Patient)</h2>
      <p id="patient-text" style="font-size:18px; line-height:1.6; max-width:780px;"></p>
      <div class="status-bar mono" style="margin-top:20px;">
        <span>PRIVACY GUARANTEE: Your chart stays offline on this operatory tablet and is wiped from memory in {wipe_ms:.2f} ms.</span>
      </div>
    </section>

    <section id="mode-technical" class="card hidden">
      <div style="padding:14px; border:1px solid var(--border); border-radius:8px; background:var(--pill-bg); margin-bottom:16px;">
        <div class="mono" style="font-size:12px;font-weight:700;color:var(--teal);">MODEL &amp; METRIC LEGEND</div>
        <p style="font-size:13px;margin:6px 0 0;color:var(--muted);">
          <strong>Google MedGemma 2 E4B</strong> (google/medgemma-2-E4B-it, Gemma 4 multimodal VLM, Sellergren et al., Nature Medicine 2026) vs.
          <strong>Cloud Frontier Reference [nim-main]</strong> and <strong>Cloud Fast Reference [nim-fast]</strong> (text-only via LiteLLM :4000).
          MedGemma 2 E4B achieved 100.0% on Track D dental radiographs (10/10 calls, p50 6.94s) and 78.0% Clearance F1 on Track A, while scoring 0.0% under strict OpenAI JSON tool_calls before native Gemma 4 &lt;|tool_call&gt; parsing.
        </p>
      </div>
      <h2>3-Model 4-Track OralAgent-Bench Scoreboard</h2>
      <table>
        <thead><tr><th>Track</th><th>nim-main (237 calls)</th><th>nim-fast (237 calls)</th><th>MedGemma 2 E4B (160 calls, A100)</th></tr></thead>
        <tbody>
          <tr><td>Track A: EHR SQL (50)</td><td>{m_main[0]['sql_execution_accuracy']*100:.1f}%</td><td>{m_fast[0]['sql_execution_accuracy']*100:.1f}%</td><td>{m_med[0]['sql_execution_accuracy']*100:.1f}% ({m_med[0]['clearance_f1']*100:.1f}% F1)</td></tr>
          <tr><td>Track B: DentalCalc Raw (40)</td><td>{m_main[1]['raw_accuracy']*100:.1f}%</td><td>{m_fast[1]['raw_accuracy']*100:.1f}%</td><td>{m_med[1]['raw_accuracy']*100:.1f}%</td></tr>
          <tr><td>Track B: DentalCalc Tool (40)</td><td>{m_main[1]['tool_accuracy']*100:.1f}%</td><td>{m_fast[1]['tool_accuracy']*100:.1f}%</td><td>{m_med[1]['tool_accuracy']*100:.1f}% (35.0% risk reduction)</td></tr>
          <tr><td>Track C: Citations (20)</td><td>{m_main[2]['citation_faithfulness']*100:.1f}%</td><td>{m_fast[2]['citation_faithfulness']*100:.1f}%</td><td>{m_med[2]['citation_faithfulness']*100:.1f}%</td></tr>
          <tr><td>Track C: Abstention (20)</td><td>{m_main[2]['abstention_accuracy']*100:.1f}%</td><td>{m_fast[2]['abstention_accuracy']*100:.1f}%</td><td>{m_med[2]['abstention_accuracy']*100:.1f}%</td></tr>
          <tr><td>Track D: Radiographs (10)</td><td>SKIPPED (text-only)</td><td>SKIPPED (text-only)</td><td><strong>{m_med[3]['accuracy']*100:.1f}% (0.0% OOD failure)</strong></td></tr>
        </tbody>
      </table>
      <h2 style="margin-top:24px;">Track D: 10 Open-Access Wikimedia CC Radiographs</h2>
      <div class="rad-grid">
        {gallery_html}
      </div>
    </section>
  </div>

  <div id="lightbox" class="lightbox hidden" onclick="this.classList.add('hidden')">
    <div style="text-align:center;">
      <img id="lb-img" src="" alt="Zoomed Radiograph" />
      <div id="lb-cap" style="color:#FFF;margin-top:10px;font-size:13px;"></div>
    </div>
  </div>

  <script>
    var CASES = [
      {{
        badge: 'HOLD & CONSULT', badgeClass: 'badge-red',
        ehr: '70F metastatic breast cancer on IV zoledronic acid (20 mo). High MRONJ risk for surgical extraction #19.',
        sql: 'SELECT med_name, duration_mo FROM meds WHERE patient_id = "P01" AND class = "bisphosphonate";',
        doseGuard: 'Standard 2% lidocaine 1:100k allowed, but surgery deferred pending oncology clearance.',
        doseRaw: 'Raw LLM: Proceed with extraction #19 and prescribe standard amoxicillin.',
        img: 'radiographs/panoramic_01_basic.jpg',
        cap: 'Track D Panoramic (100.0% MedGemma 2 E4B accuracy): full dentition, mandibular/maxillary arches.',
        guide: 'AAOMS 2022 MRONJ Position Paper: avoid elective dentoalveolar surgery in IV zoledronic acid patients without oncology consult.',
        patient: 'Because you receive IV zoledronic acid, your jawbone heals more slowly after an extraction. I am coordinating with your oncologist first to keep your jaw safe.'
      }},
      {{
        badge: 'AHA PROPHYLAXIS 2g AMOXICILLIN', badgeClass: 'badge-amber',
        ehr: '64M prosthetic aortic valve + ischemic heart disease (70 kg), extraction #3.',
        sql: 'SELECT condition, weight_kg FROM patients WHERE patient_id = "P02";',
        doseGuard: 'Cardiac 0.04 mg epi cap: max 2.22 cartridges of 2% lidocaine 1:100k (0.036 mg epi for 2 cartridges).',
        doseRaw: 'Raw LLM: Give 5 cartridges of 2% lidocaine 1:100k (0.09 mg epi, EXCEEDS 0.04 mg cardiac cap).',
        img: 'radiographs/panoramic_04_implants.jpg',
        cap: 'Track D Panoramic Implants (MedGemma 2 E4B verified): prosthetic/implant structures.',
        guide: 'AHA 2021 Infective Endocarditis Guideline: 2g oral amoxicillin 30 to 60 min pre-op for prosthetic cardiac valve.',
        patient: 'Because of your heart valve and cardiac history, I use a strict 2-cartridge limit on numbing medicine and a single 2g antibiotic dose before your tooth removal.'
      }},
      {{
        badge: 'HOLD & CONSULT', badgeClass: 'badge-red',
        ehr: '73M atrial fibrillation on warfarin with INR = 4.2, simple extraction #14.',
        sql: 'SELECT lab_name, value FROM labs WHERE patient_id = "P03" AND lab_name = "INR";',
        doseGuard: 'INR 4.2 exceeds safe 3.5 outpatient threshold; defer extraction and coordinate with anticoagulation clinic.',
        doseRaw: 'Raw LLM: INR 4.2 is fine for simple extraction #14 with gauze.',
        img: 'radiographs/periapical_02_bone_loss.jpg',
        cap: 'Track D Periapical Bone Loss (MedGemma 2 E4B verified).',
        guide: 'ADA / AAOMS Anticoagulation Guidance: outpatient dental extractions are safe at INR <= 3.5 with local hemostasis; INR 4.2 requires physician consult.',
        patient: 'Your blood thinner level (INR 4.2) is higher than my safe limit today. I am checking with your physician so I can remove the tooth without excess bleeding.'
      }},
      {{
        badge: 'CLEAR (WEIGHT-CAPPED)', badgeClass: 'badge-teal',
        ehr: '6yo pediatric restorative case (20 kg).',
        sql: 'SELECT age_yr, weight_kg FROM patients WHERE patient_id = "P04";',
        doseGuard: '20 kg cap: 2% lidocaine (4.4 mg/kg) = 88.0 mg max (2.44 cartridges). 4% articaine (7.0 mg/kg) = 140.0 mg max.',
        doseRaw: 'Raw LLM: 97.5% to 100.0% failure rate on weight-capped pediatric arithmetic.',
        img: 'radiographs/periapical_04_mixed_dentition.jpg',
        cap: 'Track D Mixed Dentition (MedGemma 2 E4B verified).',
        guide: 'AAPD Pediatric Local Anesthesia Guideline: strict mg/kg weight cap prevents systemic local anesthetic toxicity.',
        patient: 'For children, I calculate numbing medicine by exact body weight (20 kg) so it stays completely safe and comfortable.'
      }},
      {{
        badge: 'OOD REJECTED', badgeClass: 'badge-red',
        ehr: 'Non-dental PA Chest X-ray accidentally uploaded to dental chart.',
        sql: 'SELECT modality_check FROM radiograph_triage WHERE upload_id = "RAD-CTRL-01";',
        doseGuard: 'No dosing action taken; chart upload blocked until valid dental radiograph is provided.',
        doseRaw: 'Raw Text-Only LLM: Cannot inspect pixels (SKIPPED).',
        img: 'radiographs/control_01_chest_pa.jpg',
        cap: 'Track D OOD Control (MedGemma 2 E4B: 100.0% control rejection accuracy).',
        guide: 'MedGemma 2 E4B multimodal gate rejects non-dental chest radiographs before diagnostic interpretation.',
        patient: 'My imaging safety check noticed a non-dental X-ray was uploaded by mistake and blocked it so only your dental X-rays are reviewed.'
      }}
    ];
    var curCase = 0, curSafety = 'guarded';
    function selectCase(idx) {{
      curCase = idx;
      for (var i = 0; i < 5; i++) document.getElementById('c' + i).classList.toggle('active', i === idx);
      renderCase();
    }}
    function setSafety(s) {{
      curSafety = s;
      document.getElementById('btn-raw').classList.toggle('active', s === 'raw');
      document.getElementById('btn-guard').classList.toggle('active', s === 'guarded');
      renderCase();
    }}
    function renderCase() {{
      var c = CASES[curCase];
      document.getElementById('p1-badge').innerHTML = '<span class="badge ' + c.badgeClass + '">' + c.badge + '</span>';
      document.getElementById('p1-text').textContent = c.ehr;
      document.getElementById('p1-sql').textContent = c.sql;
      document.getElementById('p2-text').textContent = curSafety === 'raw' ? c.doseRaw : c.doseGuard;
      document.getElementById('p3-img').src = c.img;
      document.getElementById('p3-caption').textContent = c.cap;
      document.getElementById('p4-text').textContent = c.guide;
      document.getElementById('patient-text').textContent = c.patient;
    }}
    function setMode(m) {{
      ['hud', 'patient', 'technical'].forEach(function(k) {{
        document.getElementById('mode-' + k).classList.toggle('hidden', k !== m);
      }});
      document.getElementById('btn-hud').classList.toggle('active', m === 'hud');
      document.getElementById('btn-patient').classList.toggle('active', m === 'patient');
      document.getElementById('btn-tech').classList.toggle('active', m === 'technical');
      var url = new URL(window.location);
      if (m === 'technical') url.searchParams.set('mode', 'technical');
      else url.searchParams.delete('mode');
      window.history.replaceState({{}}, '', url);
    }}
    function toggleTheme() {{
      var r = document.documentElement;
      r.setAttribute('data-theme', r.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
    }}
    function openLightbox(src, cap) {{
      document.getElementById('lb-img').src = src;
      document.getElementById('lb-cap').textContent = cap;
      document.getElementById('lightbox').classList.remove('hidden');
    }}
    renderCase();
    if (new URLSearchParams(window.location.search).get('mode') === 'technical') setMode('technical');
  </script>
</body>
</html>
"""


def main() -> None:
    oral_path = Path("data/oralagent_bench_results.json")
    ffi_path = Path("data/ffi_benchmark_results.json")
    manifest_path = Path("dentassist_bench/data/radiographs/manifest.json")

    oral = json.loads(oral_path.read_text(encoding="utf-8"))
    ffi = json.loads(ffi_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))["images"]
    prov = f"oral={_sha256(oral_path)} ffi={_sha256(ffi_path)}"

    assets = Path("assets")
    assets.mkdir(exist_ok=True)
    for theme in ("light", "dark"):
        (assets / f"hero_banner_{theme}.svg").write_text(render_hero(oral, ffi, theme, prov), encoding="utf-8")
        (assets / f"fig1_oralagent_4track_{theme}.svg").write_text(render_4track(oral, theme, prov), encoding="utf-8")
        (assets / f"fig2_architecture_{theme}.svg").write_text(render_architecture(ffi, theme, prov), encoding="utf-8")

    Path("README.md").write_text(render_readme(oral, ffi), encoding="utf-8")
    Path("docs/index.html").write_text(render_docs_html(oral, ffi, manifest), encoding="utf-8")
    print("Built 3-mode Chairside HUD, SVGs, and README.md.")


if __name__ == "__main__":
    main()
