"""Render dual-theme SVG figures from data/*.json (called by scripts/build_docs_and_site.py).

Every number drawn here comes from scripts/bench_view.py, which reads the canonical JSON files.
"""

from __future__ import annotations

import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_view as bv  # noqa: E402

THEMES = {
    "light": {
        "bg": "#F6F5F1", "card": "#FFFFFF", "surface": "#F1EFE9", "ink": "#0F172A", "muted": "#475569",
        "line": "#E2DFD6", "grid": "#D6D2C7", "teal": "#0F766E", "blue": "#1D4ED8", "amber": "#B45309",
        "red": "#BE123C", "track_bg": "#F1F5F9",
    },
    "dark": {
        "bg": "#0B111E", "card": "#111A2E", "surface": "#16213A", "ink": "#E8EDF5", "muted": "#A3B0C4",
        "line": "#22304A", "grid": "#31415F", "teal": "#2DD4BF", "blue": "#93C5FD", "amber": "#FBBF24",
        "red": "#FB7185", "track_bg": "#1B2843",
    },
}
MODEL_COLORS = ("teal", "blue", "amber")


def _t(s: object) -> str:
    return escape(str(s), quote=True)


def _header(width: int, height: int, prov: str, theme: dict[str, str], title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-labelledby="t">\n'
        f"<title id=\"t\">{_t(title)}</title>\n"
        f"<!-- Provenance: {prov} -->\n"
        "<style>\n"
        '  .sans { font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }\n'
        '  .mono { font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace; }\n'
        "</style>\n"
        f'<rect width="{width}" height="{height}" fill="{theme["bg"]}" rx="12"/>\n'
    )


def render_hero(oral: dict, ffi: dict, theme_name: str, prov: str) -> str:
    t = THEMES[theme_name]
    h = bv.headline(oral, ffi)
    chips = [
        ("Python tool dosing", f"{h['tool_accuracy']} accuracy", t["teal"]),
        ("Raw LLM dosing", f"{h['raw_accuracy_range']} exact", t["red"]),
        ("Route-table parse", f"{h['airgap_median_us']} µs median", t["blue"]),
        (f"{h['wipe_passes']}-pass {h['wipe_mb']} MB wipe", f"{h['wipe_ms']} ms mean", t["ink"]),
    ]
    svg = _header(1200, 280, prov, t, "DentAssist and OralAgent-Bench banner")
    svg += (
        f'<rect x="24" y="24" width="1152" height="232" rx="10" fill="{t["card"]}" stroke="{t["line"]}" stroke-width="1.5"/>\n'
        f'<text x="56" y="68" class="mono" font-size="13" font-weight="600" fill="{t["teal"]}">DENTASSIST / ORALAGENT-BENCH v1.0.0</text>\n'
        f'<text x="56" y="108" class="sans" font-size="32" font-weight="700" fill="{t["ink"]}">Clinical Safety and Air-Gap Verification for Dental AI</text>\n'
        f'<text x="56" y="140" class="sans" font-size="16" fill="{t["muted"]}">Deterministic tools carry the arithmetic and the EHR gate; language models only draft. Every number below is read from data/*.json.</text>\n'
    )
    x = 56
    for label, value, color in chips:
        svg += (
            f'<rect x="{x}" y="164" width="256" height="68" rx="8" fill="{t["surface"]}" stroke="{t["line"]}"/>\n'
            f'<text x="{x + 16}" y="190" class="sans" font-size="13" fill="{t["muted"]}">{_t(label)}</text>\n'
            f'<text x="{x + 16}" y="218" class="mono" font-size="17" font-weight="700" fill="{color}">{_t(value)}</text>\n'
        )
        x += 272
    return svg + "</svg>\n"


def render_4track(oral: dict, theme_name: str, prov: str) -> str:
    t = THEMES[theme_name]
    by = bv.models_by_id(oral)
    h_row = 58
    top = 132
    height = top + h_row * len(bv.CHART_ROWS) + 92
    bar_x, bar_w = 330, 640
    svg = _header(1200, height, prov, t, "OralAgent-Bench 3-model 4-track results")
    svg += (
        f'<rect x="24" y="24" width="1152" height="{height - 48}" rx="10" fill="{t["card"]}" stroke="{t["line"]}" stroke-width="1.5"/>\n'
        f'<text x="48" y="62" class="sans" font-size="20" font-weight="700" fill="{t["ink"]}">OralAgent-Bench: 3 models across Tracks A to D</text>\n'
        f'<text x="48" y="86" class="sans" font-size="13" fill="{t["muted"]}">Bars show valid results only. Skipped and pre-calibration results are labelled, never drawn as 0.</text>\n'
    )
    lx = 760
    for i, (mid, _) in enumerate(bv.MODELS):
        c = t[MODEL_COLORS[i]]
        svg += (
            f'<rect x="{lx}" y="50" width="14" height="14" rx="3" fill="{c}"/>\n'
            f'<text x="{lx + 20}" y="62" class="sans" font-size="13" fill="{t["ink"]}">{_t(bv.SHORT_NAMES[mid])}</text>\n'
        )
        lx += 136
    # x-axis gridlines and scale
    axis_bottom = top + h_row * len(bv.CHART_ROWS) - 8
    for pct in (0, 25, 50, 75, 100):
        gx = bar_x + bar_w * pct / 100
        svg += (
            f'<line x1="{gx:.1f}" y1="{top - 14}" x2="{gx:.1f}" y2="{axis_bottom}" stroke="{t["grid"]}" stroke-width="1" stroke-dasharray="3 4"/>\n'
            f'<text x="{gx:.1f}" y="{top - 20}" class="mono" font-size="11" text-anchor="middle" fill="{t["muted"]}">{pct}%</text>\n'
        )
    y = top
    for prefix, label, key in bv.CHART_ROWS:
        svg += f'<text x="48" y="{y + 22}" class="sans" font-size="14" font-weight="600" fill="{t["ink"]}">{_t(label)}</text>\n'
        for i, (mid, _) in enumerate(bv.MODELS):
            by_ = y + i * 15
            c = t[MODEL_COLORS[i]]
            v = bv.value_or_none(by[mid], prefix, key)
            if v is None:
                txt = bv.cell(by[mid], prefix, key)
                svg += f'<text x="{bar_x + 4}" y="{by_ + 10}" class="mono" font-size="11" fill="{t["muted"]}">{_t(bv.SHORT_NAMES[mid])}: {_t(txt)}</text>\n'
                continue
            w = bar_w * v
            svg += f'<rect x="{bar_x}" y="{by_}" width="{max(w, 1.5):.1f}" height="11" rx="3" fill="{c}"/>\n'
            svg += f'<text x="{bar_x + bar_w + 12}" y="{by_ + 10}" class="mono" font-size="11" fill="{c}">{bv.fmt_pct(v)}</text>\n'
        y += h_row
    errs = {mid: bv.api_errors(by[mid]) for mid, _ in bv.MODELS}
    err_txt = ", ".join(f"{bv.SHORT_NAMES[m]} {bv.api_errors_text(n)}" for m, n in errs.items())
    med_a = bv.track_run(by["medgemma-2-e4b"], "Track A")
    med_a_res = bv.track_result(by["medgemma-2-e4b"], "Track A")
    total_err = sum(n for n in errs.values() if n is not None)
    note_1 = f"API errors across valid tracks: {err_txt} (total {total_err}). {oral['live_http_calls_made']} canonical live HTTP calls."
    note_2 = (
        "MedGemma 2 E4B Tracks A and B ran before the native Gemma 4 tool-call parser and UNKNOWN scoring fix; "
        "they are marked INVALID (see PROTOCOL.md Section 5)."
        if med_a["status"] != "VALID"
        else f"MedGemma 2 E4B bfloat16 (Kaggle 2x T4, empty_thought=True): {med_a_res['cases']} of {med_a_res.get('cases_planned', 50)} Track A cases (SYNTH-A-049/050 unreached at tunnel close), 40/40 B, 20/20 C, 10/10 D."
    )
    svg += (
        f'<text x="48" y="{height - 64}" class="sans" font-size="12" fill="{t["muted"]}">{_t(note_1)}</text>\n'
        f'<text x="48" y="{height - 44}" class="sans" font-size="12" fill="{t["muted"]}">{_t(note_2)}</text>\n'
    )
    return svg + "</svg>\n"


def _box(x: int, y: int, w: int, h: int, t: dict, stroke: str, kicker: str, title: str, lines: list[str]) -> str:
    out = (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{t["card"]}" stroke="{stroke}" stroke-width="2"/>\n'
        f'<text x="{x + 14}" y="{y + 24}" class="mono" font-size="11" font-weight="700" fill="{stroke}">{_t(kicker)}</text>\n'
        f'<text x="{x + 14}" y="{y + 48}" class="sans" font-size="15" font-weight="700" fill="{t["ink"]}">{_t(title)}</text>\n'
    )
    for i, ln in enumerate(lines):
        out += f'<text x="{x + 14}" y="{y + 72 + i * 19}" class="sans" font-size="12" fill="{t["muted"]}">{_t(ln)}</text>\n'
    return out


def _arrow(x1: int, y: int, x2: int, color: str) -> str:
    return (
        f'<line x1="{x1}" y1="{y}" x2="{x2 - 8}" y2="{y}" stroke="{color}" stroke-width="2"/>\n'
        f'<path d="M{x2 - 9},{y - 6} L{x2},{y} L{x2 - 9},{y + 6} Z" fill="{color}"/>\n'
    )


def render_architecture(oral: dict, ffi: dict, theme_name: str, prov: str) -> str:
    """5-stage chairside data-flow diagram with the air-gap boundary."""
    t = THEMES[theme_name]
    h = bv.headline(oral, ffi)
    svg = _header(1200, 380, prov, t, "Chairside operatory and air-gap architecture")
    svg += (
        f'<text x="40" y="52" class="sans" font-size="20" font-weight="700" fill="{t["ink"]}">Chairside operatory data flow: deterministic gates around a probabilistic model</text>\n'
        f'<rect x="28" y="74" width="1144" height="250" rx="14" fill="none" stroke="{t["teal"]}" stroke-width="1.5" stroke-dasharray="7 6"/>\n'
        f'<text x="44" y="96" class="mono" font-size="11" font-weight="700" fill="{t["teal"]}">DESIGN: AIR-GAPPED OPERATORY TABLET (not yet integrated into the app)</text>\n'
    )
    w, gap, y, bh = 204, 23, 112, 190  # 44 + 5*204 + 4*23 = 1156, inside the 28..1172 container
    stages = [
        ("1. INPUT", "Chart + X-ray", ["Patient ID, planned", "procedure, radiograph", "upload (0 PHI in bench)"], t["muted"]),
        ("2. AIR-GAP GATE", "/proc/net/route", [f"parse: {h['airgap_median_us']} µs median", "reports offline only with", "no default route"], t["blue"]),
        ("3. DETERMINISTIC", "SQLite + Python", ["Read-only EHR SQL gate", f"DentalCalc tools: {h['tool_accuracy']}", "weight and cardiac caps"], t["teal"]),
        ("4. PROBABILISTIC", "MedGemma 2 E4B", ["Drafts grounded citations", "and radiograph triage;", "never does dose math"], t["amber"]),
        ("5. SESSION END", "C++17 RAM wipe", [f"{h['wipe_passes']}-pass volatile wipe", f"{h['wipe_mb']} MB in {h['wipe_ms']} ms", f"({h['wipe_throughput']} MB/s)"], t["red"]),
    ]
    x = 44
    for i, (kicker, title, lines, color) in enumerate(stages):
        svg += _box(x, y, w, bh, t, color, kicker, title, lines)
        if i < len(stages) - 1:
            svg += _arrow(x + w + 2, y + bh // 2, x + w + gap - 2, t["ink"])
        x += w + gap
    svg += (
        f'<text x="40" y="354" class="sans" font-size="12" fill="{t["muted"]}">'
        f'Stage 2 and stage 5 timings are measured C++17 benchmarks (g++ -O3, data/ffi_benchmark_results.json); stage 3 accuracy is OralAgent-Bench Track B.</text>\n'
    )
    return svg + "</svg>\n"


def render_wipe(ffi: dict, theme_name: str, prov: str) -> str:
    """Measured 4-pass wipe latency and throughput across the 4 buffer sizes."""
    t = THEMES[theme_name]
    wipe = ffi["volatile_wipe"]
    sizes, ms, tp = wipe["buffer_sizes_mb"], wipe["wipe_mean_ms"], wipe["throughput_mb_per_sec"]
    svg = _header(1200, 300, prov, t, "C++17 volatile wipe latency by buffer size")
    svg += (
        f'<rect x="24" y="24" width="1152" height="252" rx="10" fill="{t["card"]}" stroke="{t["line"]}" stroke-width="1.5"/>\n'
        f'<text x="48" y="62" class="sans" font-size="20" font-weight="700" fill="{t["ink"]}">C++17 {wipe["passes"]}-pass volatile wipe: measured latency by buffer size</text>\n'
        f'<text x="48" y="86" class="sans" font-size="13" fill="{t["muted"]}">{ffi["benchmark_meta"]["compiler"]}, {ffi["benchmark_meta"]["iterations"]} iterations. Bar length is mean wipe time; label adds throughput.</text>\n'
    )
    bar_x, bar_w = 190, 760
    max_ms = max(ms)
    for pct in (0, 25, 50, 75, 100):
        gx = bar_x + bar_w * pct / 100
        svg += (
            f'<line x1="{gx:.1f}" y1="104" x2="{gx:.1f}" y2="258" stroke="{t["grid"]}" stroke-dasharray="3 4"/>\n'
            f'<text x="{gx:.1f}" y="270" class="mono" font-size="11" text-anchor="middle" fill="{t["muted"]}">{max_ms * pct / 100:.0f} ms</text>\n'
        )
    y = 112
    for s, m, thr in zip(sizes, ms, tp):
        w = bar_w * m / max_ms
        color = t["teal"] if s == wipe["primary_size_mb"] else t["blue"]
        svg += (
            f'<text x="48" y="{y + 17}" class="mono" font-size="14" font-weight="600" fill="{t["ink"]}">{s} MB</text>\n'
            f'<rect x="{bar_x}" y="{y + 4}" width="{max(w, 2):.1f}" height="18" rx="4" fill="{color}"/>\n'
            f'<text x="{bar_x + max(w, 2) + 10:.1f}" y="{y + 18}" class="mono" font-size="12" fill="{color}">{m:.2f} ms ({thr:.2f} MB/s)</text>\n'
        )
        y += 36
    return svg + "</svg>\n"


def render_all(root: Path | None = None) -> list[Path]:
    root = root or bv.ROOT
    oral = bv.load_json(root / "data" / "oralagent_bench_results.json")
    ffi = bv.load_json(root / "data" / "ffi_benchmark_results.json")
    prov = f"oral={bv.sha16(root / 'data' / 'oralagent_bench_results.json')} ffi={bv.sha16(root / 'data' / 'ffi_benchmark_results.json')}"
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    written: list[Path] = []
    for theme in ("light", "dark"):
        for name, svg in (
            (f"hero_banner_{theme}.svg", render_hero(oral, ffi, theme, prov)),
            (f"fig1_oralagent_4track_{theme}.svg", render_4track(oral, theme, prov)),
            (f"fig2_architecture_{theme}.svg", render_architecture(oral, ffi, theme, prov)),
            (f"fig3_wipe_throughput_{theme}.svg", render_wipe(ffi, theme, prov)),
        ):
            p = assets / name
            p.write_text(svg, encoding="utf-8")
            written.append(p)
    return written


def main() -> None:
    paths = render_all()
    print(f"Generated {len(paths)} dual-theme SVGs in assets/")


if __name__ == "__main__":
    main()
