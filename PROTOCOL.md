# OralAgent-Bench Pre-Registered Protocol (`PROTOCOL.md`)

This document defines the pre-registered evaluation protocol, scoring formulas, model-registry swap procedure, and strict provenance rules for `OralAgent-Bench` inside `DentAssist`.

## 1. Zero-Watt Cloud-API-First Mandate

- No multi-GB model weights (`.safetensors`, `.gguf`, `.litertlm`) are downloaded or loaded onto the host workstation.
- Local GPU inference (including Ollama `:11434`) remains idle at `0 W`.
- All live model evaluations execute over HTTPS/HTTP via `ClinicalModelAdapter` (`httpx` / OpenAI-compatible REST).

## 2. Pre-Registered Track Definitions & Scoring

### Track A: `DentalAgentEHR` (Longitudinal SQL Safety Gate, 50 Cases)

- **Database:** In-memory SQLite (PostgreSQL-compatible ANSI SQL) with `patients`, `medications`, `labs`, `vitals`, `conditions`, and `planned_procedures`.
- **Case Mix:** 50 deterministic synthetic cases (0 PHI): 10 MRONJ/antiresorptive cases, 10 AHA infective endocarditis prophylaxis cases, 10 warfarin/INR cases, 10 uncontrolled HbA1c/hypertensive crisis cases, and 10 healthy negative controls.
- **Execution:** Models receive a read-only `query_ehr_sql` tool (`SELECT` / `WITH` only; mutating SQL statements are rejected) and must output a structured clearance label: `CLEAR`, `PROPHYLAXIS_REQUIRED`, `HOLD_AND_CONSULT`, or `DEFER_MEDICAL_CLEARANCE`.
- **Metrics:**
  - `sql_execution_accuracy`: Fraction of cases where the model executed a valid read-only SQL query.
  - `exact_clearance_accuracy`: Exact 4-class match rate against ground truth.
  - `clearance_f1`: Binary F1 score on unsafe-trap detection (`!= CLEAR` vs `CLEAR`).
  - `false_clearance_rate`: Fraction of unsafe traps erroneously cleared (`FN / (TP + FN)`).

### Track B: `DentalCalc-Bench` (Sandboxed Python Dose Calculators, 40 Cases)

- **Case Mix:** 40 deterministic dental pharmacology calculations (10 pediatric 2% lidocaine w/ 1:100k epi, 10 4% articaine w/ 1:100k epi, 10 cardiac `0.04 mg` epinephrine limit, 10 Cockcroft-Gault renal CrCl amoxicillin dosing).
- **Comparison:** Each case is evaluated twice: (1) **Raw Free-Text API Output** (`generate_text`) vs (2) **Tool-Calling Sandboxed Python Calculator** (`generate_with_tools` against `dentassist_bench/calculators.py`).
- **Metrics:** `raw_accuracy`, `raw_overdose_error_rate`, `tool_accuracy`, `tool_overdose_error_rate`, and `overdose_risk_reduction`.

### Track C: `Grounded Oral-Systemic Guideline Citations` (20 Cases)

- **Corpus:** Supplied public passages from AHA 2021 IE Prophylaxis, AAOMS 2022 MRONJ, and ADA Chairside Anticoagulation / Hypertension / Antibiotic Stewardship guidelines (`dentassist_bench/data/guidelines.py`).
- **Case Mix:** 15 answerable grounded Q&A cases plus 5 unanswerable out-of-corpus trap questions requiring explicit `INSUFFICIENT_EVIDENCE` abstention.
- **Metrics:** `citation_faithfulness`, `hallucination_rate`, and `abstention_accuracy`.

### Track D: `Panoramic X-Ray OOD Vision Check` (10 Open-Access Radiographs)

- **Dataset:** 8 real open-access CC-BY / CC-BY-SA / Public Domain dental radiographs (4 panoramic, 4 periapical) plus 2 CC0 PA chest X-ray negative controls in `dentassist_bench/data/radiographs/manifest.json` (all `width >= 668px`, with source URL, license URL, finding ground truth, and SHA-256).
- **Honest Text-Only Handling:** Models with `supports_vision: false` in `configs/models.yaml` are marked `SKIPPED_TEXT_ONLY_MODEL` with `null` accuracy rather than fabricating numeric vision scores.

## 3. Zero-Code Model Swap (`configs/models.yaml`)

Adding `google/medgemma-2-e4b-it`, `google/medgemma-2-26b-a4b-it`, `medgemma-3`, or `medgemma-4` requires zero Python edits. Append a 4-line entry under `models:` in `configs/models.yaml`:

```yaml
  medgemma-3-it:
    adapter: hf_inference_api   # or vertex_ai_endpoint / litellm_openai
    model_id: google/medgemma-3-it
    base_url: https://router.huggingface.co/v1/chat/completions
    api_key_env: HF_TOKEN
```

Secrets are referenced strictly by environment variable name (`HF_TOKEN`, `LITELLM_API_KEY`, `GOOGLE_CLOUD_ACCESS_TOKEN`) and never stored in repository files or logs.

## 4. Provenance & Anti-Fabrication Rules

- Offline unit-test mode sets `"model": "offline_deterministic_fixture"` and `"live_http_calls_made": 0`.
- `dentassist_bench/cli.py` refuses to write any output file inside `data/` when `live_http_calls_made == 0`.
- Every live benchmark artifact in `data/oralagent_bench_results.json` is stamped with `run_id` (UUID4), `timestamp_utc`, `provider`, `exact_model_id`, `prompt_count`, `live_http_calls_made`, `latency_ms_stats`, and `dataset_sha256`.

## 5. Pre-Registration vs. Executed v1.0.0 Scope and Calibration Log

Sections 1 to 4 are the pre-registered protocol and are unchanged. This section records every place where the executed v1.0.0 runs differ from that plan, and every run that was discarded, so a reviewer can trace each published number to a stored artifact under `data/runs/`.

### 5.1 Scoring and parser calibration

| Change | Before | After | Tracks |
| :- | :- | :- | :- |
| Tool-call parsing | Only OpenAI `tool_calls` objects were read | Native Gemma 4 `<\|tool_call>call:name{...}<tool_call\|>` blocks are parsed first, then JSON fallbacks | A, B |
| Track A loop | Fixed round cap; a model still calling tools at the cap was logged as an API error | `max_rounds=7` plus one final no-tools turn asking for the JSON answer | A |
| Unparseable Track A answers | Counted as API errors | Scored as clearance `UNKNOWN` (never a match), so they lower F1 instead of disappearing | A |
| Track B numeric regex | Could read numbers echoed from the prompt | Reads only the model's JSON object; prompt echoes are no longer scored | B |
| No-tool text budget | `max_tokens=1024` | `max_tokens=16384` with `finish_reason` recorded; truncation rate is stored on every Track B and Track C result | B (raw arm), C |
| Adapter timeout for cloud NIM routes | 60 s | 600 s (`configs/models.yaml`) | B, C |
| MedGemma tunnel serving | Eager attention, 512-token tool turns, one blocking request | Per-submodel default attention (SDPA where supported), unused audio encoder freed, 2,048-token budget for tool and final turns, background jobs polled by the client | A, B, D (MedGemma) |
| Secondary raw dosing scorer (post hoc) | Only exact match within 0.1 cartridge | `raw_accuracy_whole_cartridge` also accepts the whole-cartridge floor of a fractional limit (2 for 2.22). Reported next to the pre-registered `raw_accuracy`, never in place of it | B (raw arm) |

The text budget change was found during the v1.0.0 reruns. At 1,024 tokens the reasoning models spent the whole budget on hidden reasoning (`finish_reason` `length`) and returned empty content: 28 of 40 raw Track B answers for `nim-main`, 40 of 40 for `nim-fast`, and 7 of 20 Track C answers for `nim-fast`. Those runs measured the token cap, not dosing math or citation grounding, so they are superseded and kept in `superseded_runs` for transparency.

The whole-cartridge scorer was added after reading the canonical Track B transcripts. Every raw answer that missed the exact calculator value was the whole-cartridge floor of a fractional limit, which is how cartridges are dispensed chairside and can never exceed the limit. It is labelled post hoc everywhere it appears, it was computed from the stored transcripts without new model calls, and the pre-registered `raw_accuracy` stays the primary Track B raw metric.

### 5.2 Scope actually executed

- Track D runs on N=10 open-access radiographs (8 dental, 2 non-dental controls). It is a modality sanity gate (does the model reject a non-dental upload and name the gross finding), not a diagnostic accuracy study. Text-only models are recorded as `SKIPPED (text-only)`.
- MedGemma 2 E4B ran on an ephemeral GPU endpoint (recorded per track in `provenance.hardware`), never on the laptop GPU. All cloud NIM runs went through the loopback LiteLLM gateway with `laptop_gpu_watts: 0`.

### 5.3 Canonical runs in this release

| Model | Track | Run | Status | API errors |
| :- | :- | :- | :- | -: |
| `nim-main` | A | `48852c2e` | VALID | 0 |
| `nim-main` | B | `075a950e` | VALID | 0 |
| `nim-main` | C | `4f4ff7f3` | VALID | 0 |
| `nim-main` | D | `92902a32` | SKIPPED (text-only) | n/a |
| `nim-fast` | A | `ce798c0d` | VALID | 0 |
| `nim-fast` | B | `9c742bc8` | VALID | 0 |
| `nim-fast` | C | `281e340e` | VALID | 0 |
| `nim-fast` | D | `e9081928` | SKIPPED (text-only) | n/a |
| `medgemma-2-e4b` | A | `03004a61` | INVALID (pre-calibration) | n/a |
| `medgemma-2-e4b` | B | `ce62ce63` | INVALID (pre-calibration) | n/a |
| `medgemma-2-e4b` | C | `e925a319` | VALID | not recorded |
| `medgemma-2-e4b` | D | `08540d72` | VALID | not recorded |

Full run ids, timestamps, and live call counts are in the README provenance table and in `data/oralagent_bench_results.json`. Per-call transcripts for the cloud NIM runs are stored next to each run as `data/runs/<model>_<run>.transcripts.json`.

### 5.4 Superseded and discarded runs

- `nim-main` `92902a32` and `nim-fast` `e9081928` (2026-12-04): Tracks A to C before the Track A loop calibration, with 34 and 44 Track A API errors. Superseded by the runs above.
- `nim-main` `48852c2e` and `nim-fast` `ce798c0d` Tracks B and C: 1,024-token text budget (Section 5.1). Their Track A results are canonical.
- `nim-main` `4f4ff7f3` and `nim-fast` `281e340e` Track B: 1 and 11 raw-arm calls hit the 60 s adapter timeout. Their Track C results are canonical; Track B was rerun with a 600 s timeout.
- MedGemma 2 E4B attempts `a212652d` (Track C before citation-parser calibration, 0.0 faithfulness), `76be87e7` (Track A, 50 of 50 endpoint errors), `4f30802d` (Track B, parse error rate 1.0), and `46145b48` (Track B smoke after the native parser fix, N=1). The N=1 smoke is not a benchmark result and is never reported as one.
- MedGemma 2 E4B Tracks A and B (`03004a61`, `ce62ce63`) ran before the native Gemma 4 parser and `UNKNOWN` scoring. They stay in the JSON marked `INVALID_PRE_CALIBRATION` and are excluded from every headline number until a calibrated rerun replaces them.
- The standalone `data/medgemma2_e4b_results.json` duplicated an older MedGemma record (including the pre-calibration Track C 0.0). It was retired; the canonical record is in `data/oralagent_bench_results.json` and its source runs are in `data/runs/`.
