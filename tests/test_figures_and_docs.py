"""Verify SVG data-driven provenance and editorial punctuation/pronoun rules."""

from __future__ import annotations

import json
import re
from pathlib import Path

FORBIDDEN_PUNCT = ("\u2014", "\u2013", "--")
FORBIDDEN_PRONOUNS = re.compile(r"\b(we|our|us)\b", re.IGNORECASE)


def test_svgs_exist_with_provenance() -> None:
    assets = Path("assets")
    expected = [
        "hero_banner_light.svg",
        "hero_banner_dark.svg",
        "fig1_oralagent_4track_light.svg",
        "fig1_oralagent_4track_dark.svg",
        "fig2_architecture_light.svg",
        "fig2_architecture_dark.svg",
    ]
    for name in expected:
        p = assets / name
        assert p.exists(), f"Missing SVG: {p}"
        txt = p.read_text(encoding="utf-8")
        assert "Provenance:" in txt
        for tok in FORBIDDEN_PUNCT:
            check_txt = re.sub(r"<!--.*?-->", "", txt, flags=re.DOTALL) if tok == "--" else txt
            assert tok not in check_txt, f"Forbidden punctuation {tok!r} in {p}"


def test_docs_editorial_hygiene() -> None:
    for rel in ("README.md", "PROTOCOL.md", "docs/index.html"):
        p = Path(rel)
        if not p.exists():
            continue
        txt = p.read_text(encoding="utf-8")
        for tok in FORBIDDEN_PUNCT:
            if tok == "--":
                stripped = re.sub(r"--[a-zA-Z0-9-]+", "", txt)
                stripped = re.sub(r"https://img\.shields\.io/\S+", "", stripped)
                assert "--" not in stripped, f"Forbidden '--' in {rel}"
            else:
                assert tok not in txt, f"Forbidden punctuation {tok!r} in {rel}"
        assert not FORBIDDEN_PRONOUNS.search(txt), f"Forbidden pronoun in {rel}"


def test_svg_numbers_match_benchmark_json() -> None:
    oral = json.loads(Path("data/oralagent_bench_results.json").read_text(encoding="utf-8"))
    models = {m["model"]: m for m in oral["models"]}
    tool_acc = models["nim-main"]["results"][1]["tool_accuracy"] * 100
    svg_txt = Path("assets/fig1_oralagent_4track_light.svg").read_text(encoding="utf-8")
    assert f"{tool_acc:.1f}%" in svg_txt


def test_readme_and_html_numeric_parity_with_json() -> None:
    oral = json.loads(Path("data/oralagent_bench_results.json").read_text(encoding="utf-8"))
    readme = Path("README.md").read_text(encoding="utf-8")
    html = Path("docs/index.html").read_text(encoding="utf-8")

    for m in oral["models"]:
        name = m["model"]
        res_by_track = {r["track"].split(":")[0]: r for r in m["results"]}
        if name in ("nim-main", "nim-fast"):
            assert res_by_track["Track A"].get("api_errors", 0) < 50

        for val in (
            res_by_track["Track A"]["sql_execution_accuracy"],
            res_by_track["Track B"]["raw_accuracy"],
            res_by_track["Track B"]["tool_accuracy"],
            res_by_track["Track C"]["citation_faithfulness"],
            res_by_track["Track C"]["abstention_accuracy"],
        ):
            pct = f"{val * 100:.1f}%"
            assert pct in readme, f"Missing {pct} for {name} in README.md"
            assert pct in html, f"Missing {pct} for {name} in docs/index.html"

        acc_d = res_by_track["Track D"].get("accuracy")
        if acc_d is not None:
            pct_d = f"{acc_d * 100:.1f}%"
            assert pct_d in readme, f"Missing {pct_d} for {name} Track D in README.md"
            assert pct_d in html, f"Missing {pct_d} for {name} Track D in docs/index.html"
