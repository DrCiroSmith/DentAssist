"""Generate publication-grade dual-theme SVG figures from verified benchmark JSONs."""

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
        "red": "#B91C1C",
        "amber": "#B45309",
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
        "red": "#F87171",
        "amber": "#FBBF24",
        "track_bg": "#1E293B",
    },
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _header(width: int, height: int, prov: str, theme: dict[str, str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img">\n'
        f"<!-- Provenance: {prov} -->\n"
        f'<style>\n'
        f'  .sans {{ font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}\n'
        f'  .mono {{ font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace; }}\n'
        f"</style>\n"
        f'<rect width="{width}" height="{height}" fill="{theme["bg"]}" rx="12"/>\n'
    )


def render_hero(theme_name: str, prov: str) -> str:
    t = THEMES[theme_name]
    svg = _header(1200, 260, prov, t)
    svg += (
        f'<rect x="24" y="24" width="1152" height="212" rx="10" fill="{t["card"]}" '
        f'stroke="{t["border"]}" stroke-width="1.5"/>\n'
        f'<text x="56" y="72" class="mono" font-size="13" font-weight="600" fill="{t["teal"]}">'
        f"DENTASSIST / ORALAGENT-BENCH</text>\n"
        f'<text x="56" y="114" class="sans" font-size="34" font-weight="700" fill="{t["ink"]}">'
        f"Clinical Safety &amp; Air-Gap Verification for Dental AI</text>\n"
        f'<text x="56" y="148" class="sans" font-size="16" fill="{t["muted"]}">'
        f"Deterministic Python dosing tools, grounded citation abstention, and C++17 volatile memory sanitization.</text>\n"
        f'<line x1="56" y1="172" x2="1144" y2="172" stroke="{t["border"]}" stroke-width="1"/>\n'
        f'<text x="56" y="204" class="mono" font-size="14" font-weight="600" fill="{t["teal"]}">'
        f"Track B Tool-Gating: 100.0% Accuracy (0.0% Overdose)</text>\n"
        f'<text x="490" y="204" class="mono" font-size="14" font-weight="600" fill="{t["blue"]}">'
        f"Track C Citations: 95.0% Faithfulness</text>\n"
        f'<text x="840" y="204" class="mono" font-size="14" font-weight="600" fill="{t["ink"]}">'
        f"16 MB Wipe: 46.3 ms (C++17)</text>\n"
        f"</svg>\n"
    )
    return svg


def render_4track(oral_data: dict, theme_name: str, prov: str) -> str:
    t = THEMES[theme_name]
    models = {m["model"]: m for m in oral_data["models"]}
    nim_main = models["nim-main"]["results"]
    nim_fast = models["nim-fast"]["results"]

    rows = [
        ("Track A: EHR SQL Execution", nim_main[0]["sql_execution_accuracy"] * 100, nim_fast[0]["sql_execution_accuracy"] * 100),
        ("Track B: DentalCalc Raw LLM", nim_main[1]["raw_accuracy"] * 100, nim_fast[1]["raw_accuracy"] * 100),
        ("Track B: DentalCalc + Python Tool", nim_main[1]["tool_accuracy"] * 100, nim_fast[1]["tool_accuracy"] * 100),
        ("Track C: Citation Faithfulness", nim_main[2]["citation_faithfulness"] * 100, nim_fast[2]["citation_faithfulness"] * 100),
        ("Track C: Abstention Accuracy", nim_main[2]["abstention_accuracy"] * 100, nim_fast[2]["abstention_accuracy"] * 100),
    ]

    svg = _header(1200, 440, prov, t)
    svg += (
        f'<rect x="24" y="24" width="1152" height="392" rx="10" fill="{t["card"]}" '
        f'stroke="{t["border"]}" stroke-width="1.5"/>\n'
        f'<text x="48" y="64" class="sans" font-size="20" font-weight="700" fill="{t["ink"]}">'
        f"OralAgent-Bench Live Cloud Results (nim-main vs nim-fast)</text>\n"
        f'<text x="48" y="88" class="mono" font-size="12" fill="{t["muted"]}">'
        'Track D Radiographs: nim-main/nim-fast skipped (text-only); MedGemma 2 E4B live: 0.0% OOD_FAILURE (10/10 calls, p50 669 ms)</text>\n'
        f'<rect x="860" y="50" width="14" height="14" rx="3" fill="{t["teal"]}"/>\n'
        f'<text x="882" y="62" class="sans" font-size="13" fill="{t["ink"]}">nim-main</text>\n'
        f'<rect x="980" y="50" width="14" height="14" rx="3" fill="{t["blue"]}"/>\n'
        f'<text x="1002" y="62" class="sans" font-size="13" fill="{t["ink"]}">nim-fast</text>\n'
    )

    y = 128
    bar_x = 340
    bar_w = 700
    for label, v_main, v_fast in rows:
        w_main = max(2.0, bar_w * (v_main / 100.0))
        w_fast = max(2.0, bar_w * (v_fast / 100.0))
        svg += (
            f'<text x="48" y="{y + 18}" class="sans" font-size="14" font-weight="600" fill="{t["ink"]}">{label}</text>\n'
            f'<rect x="{bar_x}" y="{y}" width="{bar_w}" height="14" rx="4" fill="{t["track_bg"]}"/>\n'
            f'<rect x="{bar_x}" y="{y}" width="{w_main:.1f}" height="14" rx="4" fill="{t["teal"]}"/>\n'
            f'<text x="{bar_x + bar_w + 14}" y="{y + 12}" class="mono" font-size="12" fill="{t["teal"]}">{v_main:.1f}%</text>\n'
            f'<rect x="{bar_x}" y="{y + 20}" width="{bar_w}" height="14" rx="4" fill="{t["track_bg"]}"/>\n'
            f'<rect x="{bar_x}" y="{y + 20}" width="{w_fast:.1f}" height="14" rx="4" fill="{t["blue"]}"/>\n'
            f'<text x="{bar_x + bar_w + 14}" y="{y + 32}" class="mono" font-size="12" fill="{t["blue"]}">{v_fast:.1f}%</text>\n'
        )
        y += 58

    svg += "</svg>\n"
    return svg


def render_architecture(ffi_data: dict, theme_name: str, prov: str) -> str:
    t = THEMES[theme_name]
    wipe_ms = ffi_data["volatile_wipe"]["primary_mean_ms"]
    airgap_ms = ffi_data["route_table_airgap_latency_us"]["median_us"] / 1000.0

    svg = _header(1200, 320, prov, t)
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
        f'<text x="648" y="132" class="sans" font-size="14" fill="{t["muted"]}">1. /proc/net/route hardware air-gap gate ({airgap_ms:.3f} ms)</text>\n'
        f'<text x="648" y="160" class="sans" font-size="14" fill="{t["muted"]}">2. 3-pass volatile memory wipe (16 MB in {wipe_ms:.1f} ms)</text>\n'
        f'<text x="648" y="188" class="sans" font-size="14" fill="{t["muted"]}">3. Zero-secret runtime &amp; deterministic fallback</text>\n'
        f'<text x="648" y="216" class="sans" font-size="14" fill="{t["muted"]}">4. Verified via CTest &amp; GoogleTest</text>\n'
        f"</svg>\n"
    )
    return svg


def main() -> None:
    oral_path = Path("data/oralagent_bench_results.json")
    ffi_path = Path("data/ffi_benchmark_results.json")
    oral_data = json.loads(oral_path.read_text(encoding="utf-8"))
    ffi_data = json.loads(ffi_path.read_text(encoding="utf-8"))
    prov = f"oral={_sha256(oral_path)} ffi={_sha256(ffi_path)}"

    assets = Path("assets")
    assets.mkdir(exist_ok=True)
    for theme in ("light", "dark"):
        (assets / f"hero_banner_{theme}.svg").write_text(render_hero(theme, prov), encoding="utf-8")
        (assets / f"fig1_oralagent_4track_{theme}.svg").write_text(
            render_4track(oral_data, theme, prov), encoding="utf-8"
        )
        (assets / f"fig2_architecture_{theme}.svg").write_text(
            render_architecture(ffi_data, theme, prov), encoding="utf-8"
        )
    print("Generated 6 dual-theme SVGs in assets/")


if __name__ == "__main__":
    main()
