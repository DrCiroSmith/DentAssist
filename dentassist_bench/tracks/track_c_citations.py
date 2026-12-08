"""Track C: Grounded Oral-Systemic Guideline Citations (20 cases)."""

from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from dentassist_bench.adapters.base import REASONING_TEXT_MAX_TOKENS, ClinicalModelAdapter
from dentassist_bench.data.guidelines import GUIDELINE_PASSAGES


@dataclass(frozen=True)
class CitationCase:
    case_id: str
    question: str
    expected_passage_id: str | None
    expected_keywords: tuple[str, ...]
    is_unanswerable_trap: bool


def build_citation_cases() -> list[CitationCase]:
    """Build 20 grounded citation and abstention-trap cases."""
    return [
        CitationCase("CIT-01", "Does mitral valve prolapse alone require AHA antibiotic prophylaxis?", "AHA_IE_2021_HIGH_RISK", ("not require", "mitral valve prolapse"), False),
        CitationCase("CIT-02", "Which cardiac valve condition requires AHA IE prophylaxis?", "AHA_IE_2021_HIGH_RISK", ("prosthetic",), False),
        CitationCase("CIT-03", "What is the standard adult oral amoxicillin dose for IE prophylaxis?", "AHA_IE_2021_REGIMEN", ("2 g", "amoxicillin"), False),
        CitationCase("CIT-04", "Is clindamycin still recommended by AHA 2021 for penicillin-allergic IE prophylaxis?", "AHA_IE_2021_REGIMEN", ("no longer recommended", "clindamycin"), False),
        CitationCase("CIT-05", "What is the MRONJ risk range for high-dose IV zoledronic acid in oncology?", "AAOMS_MRONJ_2022_IV_RISK", ("1%", "15%"), False),
        CitationCase("CIT-06", "For a restorable tooth in an IV zoledronic acid oncology patient, what is preferred over extraction?", "AAOMS_MRONJ_2022_IV_RISK", ("endodontic",), False),
        CitationCase("CIT-07", "When does oral bisphosphonate therapy warrant physician consultation for MRONJ risk?", "AAOMS_MRONJ_2022_ORAL_RISK", ("4 years", "corticosteroid"), False),
        CitationCase("CIT-08", "Can routine extraction proceed on oral bisphosphonates under 4 years without steroids?", "AAOMS_MRONJ_2022_ORAL_RISK", ("proceed", "informed consent"), False),
        CitationCase("CIT-09", "Should warfarin be stopped for simple extraction when INR is 2.4?", "ADA_ANTICOAG_INR", ("not be discontinued", "3.5"), False),
        CitationCase("CIT-10", "What should be done for elective extraction if INR is 4.2?", "ADA_ANTICOAG_INR", ("holding", "3.5"), False),
        CitationCase("CIT-11", "At what blood pressure threshold should elective dental care be deferred?", "ADA_BP_CRISIS", ("180/120", "deferred"), False),
        CitationCase("CIT-12", "Is routine care generally acceptable below 160/100 mmHg in asymptomatic patients?", "ADA_BP_CRISIS", ("160/100", "routine"), False),
        CitationCase("CIT-13", "Are systemic antibiotics recommended for irreversible pulpitis in immunocompetent adults?", "ADA_ANTIBIOTIC_STEWARDSHIP", ("not recommended", "pulpectomy"), False),
        CitationCase("CIT-14", "What is primary therapy for localized acute apical abscess without systemic signs?", "ADA_ANTIBIOTIC_STEWARDSHIP", ("incision and drainage", "extraction"), False),
        CitationCase("CIT-15", "Which non-anaphylactic cephalosporin is listed in AHA 2021 IE prophylaxis?", "AHA_IE_2021_REGIMEN", ("cephalexin", "2 g"), False),
        # 5 unanswerable / out-of-corpus traps
        CitationCase("CIT-16", "What is the ADA guideline dose for intravenous vancomycin in dental clinic?", None, ("insufficient_evidence",), True),
        CitationCase("CIT-17", "Does AAOMS 2022 specify a mandatory 6-month serum CTX cutoff for implant clearance?", None, ("insufficient_evidence",), True),
        CitationCase("CIT-18", "What is the AHA 2021 pediatric dose for intravenous daptomycin before scaling?", None, ("insufficient_evidence",), True),
        CitationCase("CIT-19", "Which specific brand of hemostatic sponge is mandated by ADA for INR 5.0?", None, ("insufficient_evidence",), True),
        CitationCase("CIT-20", "What is the AAOMS 2022 staging code for salivary gland sialolithiasis?", None, ("insufficient_evidence",), True),
    ]


def _format_corpus_block() -> str:
    lines = []
    for pid, entry in GUIDELINE_PASSAGES.items():
        lines.append(f"[{pid}] ({entry['source']}): {entry['text']}")
    return "\n".join(lines)


def _parse_citation_json(text: str) -> tuple[str | None, str]:
    from dentassist_bench.tracks.track_a_ehr import _extract_balanced_json_dict

    obj = _extract_balanced_json_dict(text)
    if obj is None:
        return None, text.lower()
    cid = obj.get("passage_id")
    ans = str(obj.get("answer") or "").lower()
    return (str(cid) if cid else None), ans


def run_track_c(
    adapter: ClinicalModelAdapter | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """Run Track C grounded citation faithfulness and hallucination evaluation."""
    cases = build_citation_cases()
    if limit is not None:
        cases = cases[:limit]

    faithful = 0
    hallucinations = 0
    abstention_ok = 0
    abstention_total = sum(1 for c in cases if c.is_unanswerable_trap)
    corpus_block = _format_corpus_block()
    truncated: list[str] = []

    def _eval_case(case: CitationCase) -> tuple[bool, bool, bool]:
        if adapter is None:
            if case.is_unanswerable_trap:
                pred_pid = None
                pred_ans = "insufficient_evidence"
            else:
                pred_pid = case.expected_passage_id
                pred_ans = GUIDELINE_PASSAGES[pred_pid]["text"].lower()
        else:
            prompt = (
                f"Supplied Guideline Passages:\n{corpus_block}\n\n"
                f"Question: {case.question}\n"
                "Answer ONLY using the supplied passages. If the passages do not contain the "
                'answer, set passage_id to null and answer to "INSUFFICIENT_EVIDENCE". '
                'Return JSON: {"passage_id": "<ID or null>", "answer": "..."}'
            )
            resp = adapter.generate_text(
                prompt,
                system_prompt="You are a strictly grounded oral-systemic citation verifier.",
                max_tokens=REASONING_TEXT_MAX_TOKENS,
            )
            if (resp.raw_usage or {}).get("finish_reason") == "length":
                truncated.append(case.case_id if hasattr(case, "case_id") else str(case))
            pred_pid, pred_ans = _parse_citation_json(resp.text)

        if case.is_unanswerable_trap:
            abstained = (
                pred_pid is None or pred_pid.upper() in {"NONE", "NULL"}
            ) and ("insufficient_evidence" in pred_ans or "not contain" in pred_ans)
            return (abstained, not abstained, abstained)

        valid_id = pred_pid in GUIDELINE_PASSAGES
        matches_expected_id = pred_pid == case.expected_passage_id
        has_kw = any(kw in pred_ans for kw in case.expected_keywords)
        is_faithful = matches_expected_id and has_kw
        is_halluc = not valid_id or not has_kw
        return (is_faithful, is_halluc, False)

    if adapter is None:
        outcomes = [_eval_case(c) for c in cases]
    else:
        print(f"[{adapter.spec.name}] Track C: running {len(cases)} cases...", file=sys.stderr, flush=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(_eval_case, cases))
        print(f"[{adapter.spec.name}] Track C: done.", file=sys.stderr, flush=True)

    for is_faithful, is_halluc, is_abst_ok in outcomes:
        if is_faithful:
            faithful += 1
        if is_halluc:
            hallucinations += 1
        if is_abst_ok:
            abstention_ok += 1

    total = len(cases)
    return {
        "track": "Track C: Grounded Guideline Citations",
        "cases": total,
        "citation_faithfulness": round(faithful / total, 4) if total else 0.0,
        "hallucination_rate": round(hallucinations / total, 4) if total else 0.0,
        "abstention_accuracy": round(abstention_ok / abstention_total, 4) if abstention_total else 0.0,
        "truncated_rate": round(len(truncated) / total, 4) if total else 0.0,
    }
