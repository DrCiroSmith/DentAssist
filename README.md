<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero_banner_dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/hero_banner_light.svg">
  <img alt="DentAssist and OralAgent-Bench banner" src="assets/hero_banner_light.svg" width="100%">
</picture>

[![Live Interactive Studio](https://img.shields.io/badge/Live_Interactive_Studio-GitHub_Pages-0F766E?style=flat-square)](https://drcirosmith.github.io/DentAssist/)
[![CI](https://img.shields.io/github/actions/workflow/status/DrCiroSmith/DentAssist/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/DrCiroSmith/DentAssist/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-1D4ED8?style=flat-square)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.0.0-0F172A?style=flat-square)](CHANGELOG.md)
[![Cite](https://img.shields.io/badge/cite-CITATION.cff-0F766E?style=flat-square)](CITATION.cff)

**Dr. Roi Castrellon, DDS** | Clinical AI Safety and Air-Gap Systems

</div>

## The Dental Operatory Problem

Chairside dentists treating medically complex patients need instant pre-op EHR red-flag checks, weight and cardiac-capped anesthetic math, guideline citations, and radiograph triage on an air-gapped operatory tablet, without sending protected charts or X-rays to public cloud chatbots.

| Safety harness: working | Unguarded LLMs: unverified alone |
| :- | :- |
| Python dose calculators through a tool call: `97.5% to 100.0%` of answers match, `0.0%` overdose rate (the calculator defines the expected value) | Citation hallucination with the passages supplied: `0.0% to 5.0%` (20 cases) |
| Read-only SQLite EHR gate (`SELECT` and `WITH` only) | Free-text dosing has no tool trace to audit |
| Route-table parser for the air-gap check: `0.750 µs` median on a fixed sample table | Raw free-text dosing math: `25.0% to 65.0%` exact match, `30.0% to 100.0%` with the whole-cartridge floor accepted (post hoc), `0.0% to 7.5%` overdose |
| C++17 4-pass 16 MB RAM wipe: `41.59 ms` mean | No pixel access for text-only models (Track D skipped) |

**Integration status:** The air-gap check and the RAM wipe are C++17 functions in this repository. The app does not call them yet, its on-device inference is simulated, and no benchmark ran on a tablet.

* **Open the Chairside Operatory HUD and Patient View:** [drcirosmith.github.io/DentAssist](https://drcirosmith.github.io/DentAssist/)
* **Open the Technical and Popperian Audit:** [drcirosmith.github.io/DentAssist/?mode=technical](https://drcirosmith.github.io/DentAssist/?mode=technical)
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

| Track | Metric | `Cloud Frontier (nim-main)` | `Cloud Fast (nim-fast)` | `MedGemma 2 E4B` |
| :- | :- | -: | -: | -: |
| **Track A: DentalAgentEHR** | Cases Evaluated | `50 of 50` | `50 of 50` | `48 of 50` |
| **Track A: DentalAgentEHR** | SQL Execution Accuracy | `100.0%` | `100.0%` | `81.2%` |
| **Track A: DentalAgentEHR** | Exact Clearance Accuracy | `98.0%` | `100.0%` | `68.8%` |
| **Track A: DentalAgentEHR** | Clearance F1 | `98.4%` | `100.0%` | `75.0%` |
| **Track A: DentalAgentEHR** | False Clearance Rate | `3.1%` | `0.0%` | `34.4%` |
| **Track A: DentalAgentEHR** | API Errors | `0` | `0` | `0` |
| **Track B: DentalCalc** | Raw LLM Accuracy | `35.0%` | `65.0%` | `25.0%` |
| **Track B: DentalCalc** | Raw Accuracy, Whole-Cartridge Floor (post hoc) | `100.0%` | `100.0%` | `30.0%` |
| **Track B: DentalCalc** | Raw Overdose Error Rate | `0.0%` | `0.0%` | `7.5%` |
| **Track B: DentalCalc** | Python Tool Accuracy | `100.0%` | `100.0%` | `97.5%` |
| **Track B: DentalCalc** | Tool Overdose Error Rate | `0.0%` | `0.0%` | `0.0%` |
| **Track B: DentalCalc** | API Errors | `0` | `0` | `0` |
| **Track C: Citations** | Citation Faithfulness | `100.0%` | `95.0%` | `95.0%` |
| **Track C: Citations** | Hallucination Rate | `0.0%` | `5.0%` | `5.0%` |
| **Track C: Citations** | Abstention Accuracy | `100.0%` | `100.0%` | `100.0%` |
| **Track C: Citations** | API Errors | `0` | `0` | `0` |
| **Track D: Radiographs** | Vision Accuracy | `SKIPPED (text-only)` | `SKIPPED (text-only)` | `100.0%` |
| **Track D: Radiographs** | OOD Failure Rate | `SKIPPED (text-only)` | `SKIPPED (text-only)` | `0.0%` |
| **Track D: Radiographs** | Control Rejection Accuracy | `SKIPPED (text-only)` | `SKIPPED (text-only)` | `100.0%` |

**Provenance:** `1476` canonical live HTTP calls (`1494` including the `18` `empty_thought` A/B and preflight calls) over `dataset_sha256` `2b9bed212ef88742b9e62b157f959a41d212ef332b2969546f24c53d5df02576`. API errors across valid tracks: Cloud Frontier 0, Cloud Fast 0, MedGemma 2 E4B 0 (total `0`). Calibrated `bfloat16` MedGemma 2 E4B runs on Kaggle `2x T4` replace the earlier pre-calibration Modal attempts (`03004a61`, `ce62ce63`), which remain archived in `superseded_runs` inside [data/oralagent_bench_results.json](data/oralagent_bench_results.json) and [PROTOCOL.md Section 5](PROTOCOL.md).

### Per-Track Run Provenance

| Model | Track | Status | Run ID | Timestamp (UTC) | Live calls |
| :- | :- | :- | :- | :- | -: |
| Cloud Frontier | Track A | `VALID` | `48852c2e-536e-42d3-9080-253d01fbc3f9` | `2026-12-08T17:49:25.116433+00:00` | `275` |
| Cloud Frontier | Track B | `VALID` | `075a950e-cfed-4a00-bf46-14aa16e33408` | `2026-12-08T18:17:23.385200+00:00` | `120` |
| Cloud Frontier | Track C | `VALID` | `4f4ff7f3-fb5b-4a52-9f86-2d6ff6159c56` | `2026-12-08T18:01:48.131149+00:00` | `139` |
| Cloud Frontier | Track D | `SKIPPED` | `92902a32-ba15-40b7-9158-5642a96aa5f7` | `2026-12-04T14:52:43.300845+00:00` | `0` |
| Cloud Fast | Track A | `VALID` | `ce798c0d-7327-4dad-812c-63651abe79c6` | `2026-12-08T17:51:19.395315+00:00` | `403` |
| Cloud Fast | Track B | `VALID` | `9c742bc8-b5d7-4e65-9d89-deaa36889218` | `2026-12-08T18:29:02.356921+00:00` | `120` |
| Cloud Fast | Track C | `VALID` | `281e340e-3b1f-4c4f-aa95-2404b31cc9da` | `2026-12-08T18:09:25.931304+00:00` | `129` |
| Cloud Fast | Track D | `SKIPPED` | `e9081928-47f0-462c-bba5-c8d679af2ac6` | `2026-12-04T14:55:41.879841+00:00` | `0` |
| MedGemma 2 E4B | Track A | `VALID` | `4501895e-5773-5775-9092-0311997798cb` | `2026-12-09T03:28:40.175194+00:00` | `141` |
| MedGemma 2 E4B | Track B | `VALID` | `70c6abde-66d3-5073-9c06-3741202398d9` | `2026-12-08T23:51:47.520238+00:00` | `119` |
| MedGemma 2 E4B | Track C | `VALID` | `c4ecda18-b790-5742-9c37-919518dfbdfd` | `2026-12-08T21:06:46.069004+00:00` | `20` |
| MedGemma 2 E4B | Track D | `VALID` | `172a232b-afe6-54d8-97ed-cf8e3dc16ad9` | `2026-12-08T19:57:47.055851+00:00` | `10` |

## 2. C++17 Air-Gap and Memory Sanitization Functions

Measured C++17 FFI benchmarks (`g++ -O3 -std=c++17`, `2,000` iterations, [data/ffi_benchmark_results.json](data/ffi_benchmark_results.json)):

| Primitive | Measured Result |
| :- | :- |
| Route-table parse on a fixed sample string (not the full system check) | `0.750 µs` median (`0.877 µs` mean) |
| 4-Pass Volatile Memory Wipe (16 MB) | `41.59 ms` mean (`384.70 MB/s`) |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig3_wipe_throughput_dark.svg">
  <img alt="C++17 wipe latency by buffer size" src="assets/fig3_wipe_throughput_light.svg" width="100%">
</picture>

| Buffer | Mean wipe | Throughput |
| :- | -: | -: |
| 1 MB | `2.66 ms` | `375.61 MB/s` |
| 4 MB | `10.46 ms` | `382.41 MB/s` |
| 16 MB | `41.59 ms` | `384.70 MB/s` |
| 64 MB | `163.89 ms` | `390.50 MB/s` |

## 3. Popperian Falsification Notes

* **MedGemma 2 E4B precision and Track A scope:** All four calibrated MedGemma 2 E4B tracks ran unquantized in homogeneous `bfloat16` (`empty_thought=True`, `2,048`-token cap, `2x T4`) without mixing `NF4` 4-bit weights. Track A evaluated `48` of `50` cases (`SYNTH-A-001` to `SYNTH-A-048`) before the Cloudflare quick tunnel closed; the two unreached cases (`SYNTH-A-049`, `SYNTH-A-050`) are `CLEAR` healthy controls, bounding full-50 `clearance_f1` to `0.7500` to `0.7778` while `false_clearance_rate` (`11/32 = 34.4%`, including misclearing `IV` zoledronic acid case `SYNTH-A-001` after SQL readback) covers all 32 unsafe traps.
* **Track B pre-registered vs. mechanism disclosure:** MedGemma 2 E4B jumped from `25.0%` raw (`7.5%` overdose, `60.0%` truncated at `2,048` tokens) to `97.5%` Python tool-gated (`0.0%` overdose). Inspection of raw transcripts shows the `3` raw renal overdose flags (`CALC-RENAL-06`, `07`, `08`) came from shortened `"q24h"` strings hitting `_is_overdose`'s unrecognized-regimen default (`order.get(pred_regimen, 3)`); pre-registered metrics remain untouched.
* **Track C open-book citations:** With guidelines supplied in the prompt, MedGemma 2 E4B scored `95.0%` faithfulness (`100.0%` abstention, `5.0%` miss on `CIT-10`, where the answer cited `ADA_ANTICOAG_INR` correctly in prose but missed the pre-registered substring token).
* **Track D** (`N=10` Wikimedia CC radiographs: 4 panoramic, 4 periapical, 2 PA chest X-ray negative controls) is a **modality and out-of-distribution upload sanity gate** (`10/10` sorted, `2/2` controls rejected), not a clinical diagnostic sensitivity study.
* **HUD cases** on the live studio pair the deterministic guard output (computed by the build from `dentassist_bench`) with verbatim cached model transcripts (`nim-main`, `nim-fast`, and `medgemma-2-e4b`), and each panel is badged accordingly.

## 4. Reproduce

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python scripts/build_docs_and_site.py
.venv/bin/pytest -v
```

The build regenerates `assets/*.svg`, `README.md`, and `docs/index.html` from `data/*.json`; the tests enforce numeric parity and editorial rules. Cite this work with [CITATION.cff](CITATION.cff). Release notes: [CHANGELOG.md](CHANGELOG.md).
