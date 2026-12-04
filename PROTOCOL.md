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
