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

## 15-Second Plain-English Overview

Raw language models fail clinical dosing arithmetic (`2.5%` on `nim-main`, `0.0%` on `nim-fast`) and invent medical citations (`10.0%` to `45.0%` hallucination rate) when left unguarded. `DentAssist` solves this with two layers: (1) `OralAgent-Bench`, a 4-track clinical benchmark that pairs LLMs with deterministic Python pharmacology calculators (`100.0%` accuracy, `0.0%` overdose) and grounded guideline retrieval, and (2) an on-device C++17 air-gap and volatile-memory sanitization engine (`libmlc_bridge.so`) for offline clinical privacy.

* **Explore the Live Benchmark Studio:** [drcirosmith.github.io/DentAssist](https://drcirosmith.github.io/DentAssist/) (Plain-English Overview and `?mode=technical` 4-Track Audit)
* **Read the Pre-Registered Protocol:** [PROTOCOL.md](PROTOCOL.md)

---

## 1. `OralAgent-Bench` Live 4-Track Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig1_oralagent_4track_dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/fig1_oralagent_4track_light.svg">
  <img alt="OralAgent-Bench 4-Track Results" src="assets/fig1_oralagent_4track_light.svg" width="100%">
</picture>

| Track | Metric | `nim-main` (Live) | `nim-fast` (Live) | `google/medgemma-2-E4B-it` (Modal L4) |
| :--- | :--- | ---: | ---: | ---: |
| **Track A: DentalAgentEHR (50)** | SQL Execution Accuracy | `98.0%` | `100.0%` | `Blocked (22.2 GiB CUDA OOM on L4 eager)` |
| **Track A: DentalAgentEHR (50)** | Clearance F1 | `86.5%` | `84.2%` | `Blocked (22.2 GiB CUDA OOM on L4 eager)` |
| **Track B: DentalCalc Raw (40)** | Raw LLM Accuracy | `2.5%` | `0.0%` | `Blocked (22.2 GiB CUDA OOM on L4 eager)` |
| **Track B: DentalCalc Tool (40)** | Sandboxed Python Tool Accuracy | `100.0%` | `100.0%` | `Blocked (22.2 GiB CUDA OOM on L4 eager)` |
| **Track C: Citations (20)** | Citation Faithfulness | `90.0%` | `55.0%` | `Blocked (22.2 GiB CUDA OOM on L4 eager)` |
| **Track C: Abstention (20)** | Abstention Accuracy | `100.0%` | `100.0%` | `Blocked (22.2 GiB CUDA OOM on L4 eager)` |
| **Track D: Radiographs (10)** | Vision Accuracy / OOD Check | `SKIPPED (text-only)` | `SKIPPED (text-only)` | `CUDA OOM (17.66 GiB weights + 4.54 GiB eager > 22.08 GiB L4)` |

**Provenance & Citation:** Live `nim-main` and `nim-fast` runs executed `474` total HTTP calls (`237` per model, `0` API errors) over `dataset_sha256` `2b9bed212ef88742b9e62b157f959a41d212ef332b2969546f24c53d5df02576`. On Modal L4 (`22.08 GiB` VRAM), `google/medgemma-2-E4B-it` (`gemma4`, Sellergren et al., *Nature Medicine* 2026) required `attn_implementation="eager"` in `transformers 5.15+` (`Gemma4AudioModel` lacks SDPA), which hit `CUDA OutOfMemoryError` (`17.66 GiB` weights + `4.54 GiB` eager attention) on high-resolution panoramic radiographs before `modal app stop`.

---

## 2. Plug-and-Play `ClinicalModelAdapter` (`configs/models.yaml`)

Adding or swapping a clinical model requires zero Python edits. [configs/models.yaml](configs/models.yaml) maps each model ID to its adapter (`litellm_openai`, `hf_inference_api`, `vertex_ai_endpoint`, or `edge_stub_spec`) and environment variable name (`MEDGEMMA_API_BASE`, `HF_TOKEN`, `LITELLM_API_KEY`).

---

## 3. On-Device C++17 Air-Gap & Memory Sanitization Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig2_architecture_dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/fig2_architecture_light.svg">
  <img alt="DentAssist Two-Tier Architecture" src="assets/fig2_architecture_light.svg" width="100%">
</picture>

Measured C++17 FFI benchmarks (`g++ -O3 -std=c++17`, `2,000` iterations, [data/ffi_benchmark_results.json](data/ffi_benchmark_results.json)):

| Primitive | Measured Result |
| :--- | :--- |
| `/proc/net/route` Hardware Air-Gap Check | `0.750 µs` median (`0.877 µs` mean) |
| 4-Pass Volatile Memory Wipe (16 MB) | `41.59 ms` mean (`384.70 MB/s`) |
| FFI Init / Teardown Overhead | `0.031 µs` / `0.042 µs` mean |
| Token Callback Dispatch | `32.39M tokens/s` |

---

## 4. Verification & Scope Matrix

| Component | Verification Status |
| :--- | :--- |
| `OralAgent-Bench` Python Suite (`pytest`) | `19` unit, Hypothesis property, and SVG/doc parity tests passing |
| C++17 FFI Air-Gap & Wipe (`CTest` / `GoogleTest`) | Compiled and verified on Linux x86_64 |
| Flutter Mobile UI (`lib/`) | Unlinked `#ifdef USE_MLC_RUNTIME` mobile target; desktop/cloud runs use Python + C++17 |
