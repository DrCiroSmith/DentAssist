# Changelog

All notable changes to DentAssist and OralAgent-Bench are documented here. The format follows Keep a Changelog, and the project uses Semantic Versioning.

## [Unreleased]

### Changed
- Hero radiograph scanner: cases without an image now show a measured Track D dental reference upload, labelled as not the patient's, with MedGemma 2 E4B's verbatim classification from run 172a232b.
- Studio redesigned on the shared Castrellon Lab system: sterile alabaster and operatory slate palette with oscilloscope cyan, amber, and vermilion; Instrument Serif headings, Instrument Sans text, and JetBrains Mono data; a hairline grid with registration reticles and tick rulers in place of rounded shadow cards; sentence-case labels.
- The first screen now carries a one-line finding, three figures from the cached results, and the live operatory instrument (arch chart, cartridge gauge, radiograph scanner) with a guarded and unguarded switch, case controls, and a readout of the gate decision and verbatim transcript. The instrument is drawn once; the workbench keeps the control rail, the transcript inspector, telemetry, and the wipe matrix. The verdicts sit in a hairline ledger below the instrument, and the five-stage circuit and KPI figures move below the workbench.

### Added
- Fonts vendored as woff2 under `docs/vendor/fonts/` with their SIL Open Font License files.
- Ambient phosphor scan across the instrument, a scroll-drawn overlay on the circuit bus, and spring feedback on button presses. Each is a decorative overlay and none runs with `prefers-reduced-motion: reduce`, `?motion=off`, printing, or no Anime.js.
- Tests that the fonts are local woff2 files with OFL licenses and that the hero draws the instrument exactly once.

## [1.0.0] - 2026-12-08

### Corrected before release

- The air-gap check and the RAM wipe are described as C++17 library functions that the app does not call yet; on-device inference in the app is simulated.
- The `0.750 µs` figure is labelled as a route-table parse of a fixed sample string, not the full system check.
- Track C hallucination is described as measured with the passages supplied, and tool accuracy is described as agreement with the calculator that defines the expected value.
- The studio no longer calls Track A model transcripts unguarded: those runs were given the SQL tool and the decision rules.
- The read-only SQL gate is now enforced by an SQLite authorizer; a `WITH ... REPLACE INTO` statement passed the earlier keyword checks.
- Chairside wording for the antiresorptive and anticoagulation cases was narrowed.

### Studio

- Offline Anime.js 5.0.1 (MIT) in `docs/vendor/`, with data-flow, memory-wipe, HUD and chart motion. `prefers-reduced-motion` and `?motion=off` show final values immediately.

### Added

- Per-track provenance on every result in `data/oralagent_bench_results.json`: status (`VALID`, `INVALID_PRE_CALIBRATION`, `SKIPPED`), run id, UTC timestamp, live HTTP call count, latency, and the artifact path under `data/runs/`.
- Calibrated homogeneous `bfloat16` live runs (`Kaggle 2x T4`, `empty_thought=True`, `2,048`-token cap) for `medgemma-2-e4b` (`google/medgemma-2-E4B-it`): Track D `10/10` (`100.0%`), Track C `20/20` (`95.0%` faithfulness, `100.0%` abstention), Track B `40/40` (`25.0%` raw with `7.5%` overdose to `97.5%` tool-gated with `0.0%` overdose), and Track A `48/50` (`81.2%` SQL exec, `75.0%` F1, `34.4%` raw false clearance before quick-tunnel close; `SYNTH-A-049`/`050` controls unreached). Total `1,476` canonical live calls (`1,494` including `18` A/B and preflight calls), `0` API errors across all 3 models.
- Pre-calibration Modal A100 Dec 4 attempts (`03004a61`, `ce62ce63`, `e925a319`, `08540d72`) archived in `superseded_runs` inside `data/oralagent_bench_results.json` alongside `empty_thought` A/B calibration logs in `PROTOCOL.md` Section 5.
- Calibrated cloud reruns of Tracks A to C for `nim-main` and `nim-fast` with a 7-round tool loop, a final no-tools JSON turn, honest `UNKNOWN` scoring, and zero API errors. Verbatim per-call transcripts are stored next to each run.
- `PROTOCOL.md` Section 5: pre-registration versus executed scope, the calibration log, and the reasoning-budget correction for no-tool text arms.
- `scripts/bench_view.py`, a single view model shared by the README, the studio, and every SVG, so no number is typed by hand.
- Studio: segmented tabs, theme toggle that swaps every themed SVG, executive callout, five-stage architecture figure, KPI micro-bars, wipe throughput chart, responsive results chart redrawn on tab switch and resize, and a chairside HUD fed by real cached model transcripts with badges for measured, verbatim, deterministic, and illustrative content.
- A secondary, post hoc Track B raw scorer (`raw_accuracy_whole_cartridge`) that also accepts the whole-cartridge floor of a fractional limit, reported next to the pre-registered exact-match metric.
- `CITATION.cff` with the AHA 2021, AAOMS 2022, and ADA 2019 guideline references.
- Tests for JSON to README, HTML, and SVG parity (including exact API error counts), build reproducibility, version consistency, editorial rules, and the notebook server message converter.

### Changed

- The build regenerates all eight SVG figures from JSON on every run and copies them to `docs/assets/`.
- No-tool text arms (Track B raw dosing, Track C citations) use a 16,384-token output budget and record truncation, because reasoning models returned empty content at 1,024 tokens.
- MedGemma serving fixes found by the live preflight: per-submodel default attention and lighter use of GPU 0 (global eager attention ran out of memory on a radiograph, and global SDPA is rejected by the audio encoder), 2,048-token budget for tool and final turns, and background jobs so long generations survive the tunnel's request limit.
- One-click Kaggle and Colab serving: HTTP/2 tunnel logged to a file, idempotent server start, local and end-to-end checks, live request log, vision headroom on 2x T4, and honest `finish_reason` on truncated answers (output cap 2,048 tokens).
- Kaggle and Colab notebook server: multi-turn tool-call history is serialized into alternating Gemma turns, and native Gemma tool calls are parsed before JSON fallbacks.
- Package version 1.0.0. Local triad and autorun state in `.autorun/` is ignored by git.

### Removed

- `data/medgemma2_e4b_results.json`, a stale duplicate that showed a pre-calibration Track C score. The canonical MedGemma record lives in `data/oralagent_bench_results.json` with its source runs in `data/runs/`.
