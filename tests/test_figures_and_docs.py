"""Verify data-driven figures and docs: JSON to README/HTML/SVG parity, build reproducibility, editorial rules."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bench_view as bv  # noqa: E402

FORBIDDEN_PRONOUNS = re.compile(r"\b(we|our|us)\b", re.IGNORECASE)
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF]")
EDITORIAL_FILES = ("README.md", "PROTOCOL.md", "CHANGELOG.md", "CITATION.cff", "docs/index.html")
SVG_NAMES = [
    f"{stem}_{theme}.svg"
    for stem in ("hero_banner", "fig1_oralagent_4track", "fig2_architecture", "fig3_wipe_throughput")
    for theme in ("light", "dark")
]


def _oral() -> dict:
    return bv.load_json(ROOT / "data" / "oralagent_bench_results.json")


def _ffi() -> dict:
    return bv.load_json(ROOT / "data" / "ffi_benchmark_results.json")


def _text(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _strip_allowed_double_hyphen(txt: str) -> str:
    txt = re.sub(r"--[a-zA-Z][a-zA-Z0-9-]*", "", txt)  # CSS custom properties and CLI flags
    return re.sub(r"https://img\.shields\.io/\S+", "", txt)


@pytest.mark.parametrize("name", SVG_NAMES)
def test_svgs_exist_with_provenance(name: str) -> None:
    for folder in ("assets", "docs/assets"):
        p = ROOT / folder / name
        assert p.exists(), f"Missing SVG: {p}"
        txt = p.read_text(encoding="utf-8")
        assert "Provenance:" in txt
        assert "—" not in txt and "–" not in txt
        assert "--" not in re.sub(r"<!--.*?-->", "", txt, flags=re.DOTALL)
    assert (ROOT / "assets" / name).read_bytes() == (ROOT / "docs" / "assets" / name).read_bytes()


@pytest.mark.parametrize("rel", EDITORIAL_FILES)
def test_docs_editorial_hygiene(rel: str) -> None:
    txt = _text(rel)
    assert "—" not in txt and "–" not in txt, f"Forbidden dash in {rel}"
    assert "--" not in _strip_allowed_double_hyphen(txt), f"Forbidden '--' in {rel}"
    assert not EMOJI.search(txt), f"Emoji in {rel}"
    if rel != "CITATION.cff":  # reference titles are quoted verbatim
        m = FORBIDDEN_PRONOUNS.search(txt)
        assert not m, f"Forbidden pronoun {m.group(0)!r} in {rel}"


def test_svg_numbers_match_benchmark_json() -> None:
    by = bv.models_by_id(_oral())
    svg = _text("assets/fig1_oralagent_4track_light.svg")
    for mid, _ in bv.MODELS:
        for prefix, _label, key in bv.CHART_ROWS:
            r = bv.track_result(by[mid], prefix)
            if bv.result_status(r) == "VALID" and r.get(key) is not None:
                assert bv.fmt_pct(r[key]) in svg, f"{mid} {prefix} {key} missing from fig1"


def test_readme_and_html_numeric_parity_with_json() -> None:
    readme, html = _text("README.md"), _text("docs/index.html")
    for m in _oral()["models"]:
        for prefix, _label, key, kind in bv.METRIC_ROWS:
            expected = bv.cell(m, prefix, key, kind)
            assert expected in readme, f"README missing {m['model']} {prefix} {key} = {expected}"
            assert expected in html, f"HTML missing {m['model']} {prefix} {key} = {expected}"


def test_api_errors_are_reported_exactly() -> None:
    oral = _oral()
    readme, html = _text("README.md"), _text("docs/index.html")
    h = bv.headline(oral, _ffi())
    for m in oral["models"]:
        assert f"{bv.SHORT_NAMES[m['model']]} {bv.api_errors_text(bv.api_errors(m))}" in h["api_errors_by_model"]
    assert h["api_errors_by_model"] in readme
    assert h["api_errors_by_model"] in html
    assert h["api_errors_by_model"] in _text("assets/fig1_oralagent_4track_light.svg")
    if sum(bv.api_errors(m) or 0 for m in oral["models"]) > 0:
        assert "0 API errors" not in readme and "0 API errors" not in html


def test_invalid_results_never_headline() -> None:
    fake_model = {
        "model": "fake-invalid",
        "results": [
            {"track": "Track A: DentalAgentEHR", "clearance_f1": 0.78, "provenance": {"status": "INVALID_PRE_CALIBRATION"}},
            {"track": "Track B: DentalCalc-Bench", "tool_accuracy": 0.99, "provenance": {"status": "INVALID_PRE_CALIBRATION"}},
        ],
    }
    for prefix, key in (("Track A", "clearance_f1"), ("Track B", "tool_accuracy")):
        assert bv.value_or_none(fake_model, prefix, key) is None
        assert bv.cell(fake_model, prefix, key) == bv.INVALID

    med = bv.models_by_id(_oral())["medgemma-2-e4b"]
    for prefix in ("Track A", "Track B", "Track C", "Track D"):
        assert bv.result_status(bv.track_result(med, prefix)) == "VALID"
    track_a = bv.track_result(med, "Track A")
    assert track_a["cases"] == 48 and track_a["cases_planned"] == 50
    superseded_ids = {s["run_id"][:8] for s in med.get("superseded_runs", [])}
    assert {"03004a61", "ce62ce63"}.issubset(superseded_ids)


def test_hud_includes_medgemma_transcripts() -> None:
    hud = bv.load_json(ROOT / "data" / "hud_transcripts.json")
    for cid in ("SYNTH-A-001", "SYNTH-A-021", "CALC-CARD-01", "CALC-LIDO-04", "RAD-CTRL-01"):
        assert "medgemma-2-e4b" in hud["cases"][cid], f"Missing medgemma-2-e4b transcript for {cid}"
    html = _text("docs/index.html")
    for mid in ("medgemma-2-e4b", "nim-main", "nim-fast"):
        assert f'value="{mid}"' in html


def test_provenance_table_lists_every_track_run() -> None:
    readme = _text("README.md")
    for m in _oral()["models"]:
        for prefix in ("Track A", "Track B", "Track C", "Track D"):
            run = bv.track_run(m, prefix)
            assert str(run["run_id"]) in readme, f"{m['model']} {prefix} run id missing"
            artifact = (bv.track_result(m, prefix).get("provenance") or {}).get("artifact")
            if artifact:
                assert (ROOT / artifact).exists(), artifact


def test_stale_medgemma_json_retired() -> None:
    assert not (ROOT / "data" / "medgemma2_e4b_results.json").exists()


def test_build_is_reproducible() -> None:
    import build_docs_and_site as b

    rels = ("README.md", "docs/index.html", *[f"assets/{n}" for n in SVG_NAMES])
    before = {rel: (ROOT / rel).read_bytes() for rel in rels}
    b.build(ROOT)
    changed = [rel for rel in rels if (ROOT / rel).read_bytes() != before[rel]]
    assert not changed, f"Committed outputs differ from a fresh build: {changed}"


def test_version_is_consistent() -> None:
    import build_docs_and_site as b

    assert 'version = "1.0.0"' in _text("pyproject.toml")
    assert "version: 1.0.0" in _text("CITATION.cff")
    assert "## [1.0.0]" in _text("CHANGELOG.md")
    assert b.VERSION == "1.0.0"
    assert "v1.0.0" in _text("docs/index.html").lower()


def test_html_has_no_unresolved_placeholders() -> None:
    assert "{{" not in _text("docs/index.html")


def test_motion_library_is_vendored_offline():
    vendor = ROOT / "docs" / "vendor" / "anime.min.js"
    assert vendor.stat().st_size > 50_000
    head = vendor.read_text(encoding="utf-8")[:300]
    assert "Anime.js" in head and "@license MIT" in head
    assert "Julian Garnier" in (ROOT / "docs" / "vendor" / "anime.LICENSE.md").read_text(encoding="utf-8")
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert re.findall(r'<script[^>]+src="([^"]+)"', html) == ["vendor/anime.min.js"]
    assert "prefers-reduced-motion: reduce" in html and "get('motion') !== 'off'" in html


def test_wipe_visualizer_matches_cpp_passes():
    cpp = (ROOT / "ffi" / "mlc_llm_bridge.cpp").read_text(encoding="utf-8")
    body = cpp.split("void dentassist_secure_wipe_buffer", 1)[1].split("static bool", 1)[0]
    writes = re.findall(r"p\[i\] = ([^;]+);", body)
    assert writes == ["0x00", "0xFF", "static_cast<uint8_t>(xorshift64star_next())", "0x00"]
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    labels = re.findall(r"label: '(Pass \d[^']*)'", html)
    assert [("0x00" in x, "0xFF" in x, "xorshift64*" in x) for x in labels] == [
        (True, False, False), (False, True, False), (False, False, True), (True, False, False)]
    assert "0xAA" not in html


def test_every_table_cell_carries_a_mobile_label():
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    for table in re.findall(r'<table class="data">.*?</table>', html, re.S):
        assert re.findall(r"<td[^>]*>", table)
        assert all("data-label=" in td for td in re.findall(r"<td[^>]*>", table))


def test_architecture_stages_stay_inside_the_air_gap_container():
    for theme in ("light", "dark"):
        svg = (ROOT / "assets" / f"fig2_architecture_{theme}.svg").read_text(encoding="utf-8")
        rects = [(int(x), int(w)) for x, w in re.findall(r'<rect x="(\d+)" y="112" width="(\d+)"', svg)]
        assert len(rects) == 5 and max(x + w for x, w in rects) <= 28 + 1144


def test_no_deprecated_create_spring_calls():
    for rel in ("docs/index.html", "scripts/studio_template.html"):
        assert "createSpring(" not in _text(rel), f"deprecated createSpring( call in {rel}"


def test_html_loads_no_external_assets():
    html = _text("docs/index.html")
    tags = re.findall(r"<(?:script|link|img)\b[^>]*>", html, re.I)
    assert tags, "expected script, link or img tags in docs/index.html"
    for tag in tags:
        for url in re.findall(r"\b(?:src|href)\s*=\s*[\"']([^\"']*)", tag, re.I):
            low = url.strip().lower()
            assert not low.startswith(("http://", "https://", "//")), f"external asset load: {tag}"


def test_showpiece_svgs_render_and_html_matches_fresh_render():
    import build_docs_and_site as b

    html = _text("docs/index.html")
    for sid in ("carpulesSvg", "schemSvg", "techChart"):
        assert len(re.findall(rf'<svg\b[^>]*\bid="{sid}"', html)) == 1, f"missing showpiece #{sid}"
    assert len(re.findall(r'<canvas\b[^>]*\bid="wipeCanvas"', html)) == 1, "missing #wipeCanvas"
    hud_path = ROOT / "data" / "hud_transcripts.json"
    hud = bv.load_json(hud_path) if hud_path.exists() else None
    assert b.render_html(ROOT, _oral(), _ffi(), hud) == html


def test_studio_fonts_are_vendored_woff2_with_ofl():
    fonts = ROOT / "docs" / "vendor" / "fonts"
    for rel in ("docs/index.html", "scripts/studio_template.html"):
        html = _text(rel)
        assert "fonts.googleapis.com" not in html and "fonts.gstatic.com" not in html
        urls = re.findall(r'url\("(vendor/fonts/[^"]+\.woff2)"\)', html)
        assert len(urls) == 4, f"{rel} font sources: {urls}"
        for u in urls:
            assert (ROOT / "docs" / u).read_bytes()[:4] == b"wOF2", f"{u} is not a woff2 file"
    for fam in ("instrumentsans", "instrumentserif", "jetbrainsmono"):
        assert "SIL OPEN FONT LICENSE" in (fonts / f"OFL-{fam}.txt").read_text(encoding="utf-8").upper()


def test_hero_draws_the_operatory_instrument_once():
    html = _text("docs/index.html")
    console = html[html.index('<section class="act-console"'):html.index("</section>", html.index('<section class="act-console"'))]
    assert 'id="carpulesSvg"' in console and html.count('id="carpulesSvg"') == 1
    assert 'id="wipeCanvas"' in console and html.count('id="wipeCanvas"') == 1


def test_hero_scanner_shows_a_measured_reference_radiograph_when_the_case_has_none():
    """Cases without an image show a Track D dental upload with MedGemma's verbatim classification."""
    import json
    html = _text("docs/index.html")
    m = re.search(r'<script id="hud-data" type="application/json">(.*?)</script>', html, re.S)
    assert m
    data = json.loads(m.group(1))
    tx = {t["case_id"]: t for t in bv.load_json(ROOT / "data" / "runs" / "medgemma-2-e4b_172a232b.transcripts.json")}
    refs = [c["scan_ref"] for c in data if c["kind"] != "vision"]
    assert len(refs) == 4
    for r in refs:
        assert r["classification"] == tx[r["id"]]["parsed_classification"]
        assert (ROOT / "docs" / r["image"]).exists()
