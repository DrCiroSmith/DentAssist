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
    med = bv.models_by_id(_oral())["medgemma-2-e4b"]
    for prefix, key in (("Track A", "clearance_f1"), ("Track B", "tool_accuracy")):
        assert bv.result_status(bv.track_result(med, prefix)) == "INVALID_PRE_CALIBRATION"
        assert bv.cell(med, prefix, key) == bv.INVALID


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
