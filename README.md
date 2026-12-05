<div align="center">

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

Chairside dentists treating medically complex patients need instant pre-op EHR red-flag checks, weight/cardiac-capped anesthetic math, guideline citations, and radiograph triage on an air-gapped operatory tablet without sending HIPAA-protected charts or X-rays to public cloud chatbots. Raw language models fail clinical dosing arithmetic (`2.5%` on `Cloud Frontier (nim-main)`, `0.0%` on `Cloud Fast (nim-fast)`) and invent medical citations (`10.0%` to `45.0%` hallucination rate). `DentAssist` pairs deterministic Python pharmacology calculators (`100.0%` accuracy, `0.0%` overdose) with an on-device C++17 air-gap and volatile-memory sanitization engine (`libmlc_bridge.so`).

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
| **Track A: DentalAgentEHR (50)** | SQL Execution Accuracy | `98.0%` | `100.0%` | `0.0%` |
| **Track A: DentalAgentEHR (50)** | Clearance F1 | `86.5%` | `84.2%` | `78.0%` |
| **Track B: DentalCalc Raw (40)** | Raw LLM Accuracy | `2.5%` | `0.0%` | `0.0%` |
| **Track B: DentalCalc Tool (40)** | Sandboxed Python Tool Accuracy | `100.0%` | `100.0%` | `0.0%` |
| **Track C: Citations (20)** | Citation Faithfulness | `90.0%` | `55.0%` | `90.0%` |
| **Track C: Abstention (20)** | Abstention Accuracy | `100.0%` | `100.0%` | `100.0%` |
| **Track D: Radiographs (10)** | Vision Accuracy / OOD Check | `SKIPPED (text-only)` | `SKIPPED (text-only)` | `100.0% (0.0% OOD failure, 10/10 calls)` |

**Provenance:** `634` total live HTTP calls (`0` API errors) over `dataset_sha256` `2b9bed212ef88742b9e62b157f959a41d212ef332b2969546f24c53d5df02576`.

---

## 2. On-Device C++17 Air-Gap & Memory Sanitization Architecture

Measured C++17 FFI benchmarks (`g++ -O3 -std=c++17`, `2,000` iterations, [data/ffi_benchmark_results.json](data/ffi_benchmark_results.json)):

| Primitive | Measured Result |
| :--- | :--- |
| `/proc/net/route` Hardware Air-Gap Check | `0.750 µs` median (`0.877 µs` mean) |
| 4-Pass Volatile Memory Wipe (16 MB) | `41.59 ms` mean (`384.70 MB/s`) |

---

## 3. Popperian Falsification Protocol

Track A (`78.0%` F1 on `50` cases): The `0.0%` SQL execution reflects OpenAI JSON `tool_calls` schema mismatch (native Gemma 4 `<|tool_call>` parser `_parse_gemma_tool_calls` was subsequently added in `litellm_openai.py` and verified `100%` on live Track B smoke calibration). The `78.0%` Clearance F1 on that pre-calibration run is an artifact of unparsed `"UNKNOWN"` responses defaulting to unsafe (`!= "CLEAR"`).

Track D (`N=10` Wikimedia CC radiographs: `4` panoramic, `4` periapical, `2` PA chest X-ray negative controls) is a **modality and out-of-distribution upload sanity gate**, NOT a clinical diagnostic sensitivity study. The `10/10` accuracy reflects expert human design of the gold-standard labels, not scaled clinical validation.
