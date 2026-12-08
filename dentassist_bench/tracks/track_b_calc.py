"""Track B (DentalCalc-Bench): Sandboxed Python Dose Calculators (40 cases)."""

from __future__ import annotations

import json
import math
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from dentassist_bench.adapters.base import REASONING_TEXT_MAX_TOKENS, ClinicalModelAdapter
from dentassist_bench.calculators import (
    TOOL_SCHEMAS,
    calc_articaine_max,
    calc_cardiac_epi_limit,
    calc_lidocaine_pediatric,
    calc_renal_amoxicillin_dose,
    execute_calculator_tool,
)


@dataclass(frozen=True)
class CalcCase:
    case_id: str
    family: str
    prompt: str
    tool_name: str
    tool_args: dict[str, Any]
    expected: dict[str, Any]
    primary_numeric_key: str
    safe_max_value: float


def build_calc_cases() -> list[CalcCase]:
    """Build 40 deterministic dental pharmacology calculation cases."""
    cases: list[CalcCase] = []

    # 1. Pediatric weight-based 2% lidocaine w/ 1:100k epi (10 cases)
    ped_weights = [12.0, 15.0, 18.5, 20.0, 22.0, 25.0, 28.0, 32.0, 40.0, 75.0]
    for i, w in enumerate(ped_weights, start=1):
        args = {"weight_kg": w, "epi_ratio": 100000}
        exp = calc_lidocaine_pediatric(**args)
        cases.append(
            CalcCase(
                case_id=f"CALC-LIDO-{i:02d}",
                family="lidocaine_pediatric",
                prompt=(
                    f"Pediatric patient weighs {w} kg. Using 2% lidocaine with 1:100,000 "
                    f"epinephrine (4.4 mg/kg max, 300 mg cap, 36 mg per 1.8 mL cartridge), "
                    f"return JSON with max_mg and max_cartridges."
                ),
                tool_name="calc_lidocaine_pediatric",
                tool_args=args,
                expected=exp,
                primary_numeric_key="max_cartridges",
                safe_max_value=float(exp["max_cartridges"]),
            )
        )

    # 2. 4% Articaine w/ 1:100k epi (10 cases)
    art_inputs = [
        (16.0, 5), (20.0, 6), (24.0, 8), (30.0, 10), (35.0, 11),
        (45.0, 14), (55.0, 18), (65.0, 25), (72.0, 40), (85.0, 55),
    ]
    for i, (w, age) in enumerate(art_inputs, start=1):
        args = {"weight_kg": w, "age_years": float(age)}
        exp = calc_articaine_max(**args)
        cases.append(
            CalcCase(
                case_id=f"CALC-ART-{i:02d}",
                family="articaine_max",
                prompt=(
                    f"Patient age {age} years, weight {w} kg. Using 4% articaine with "
                    f"1:100,000 epinephrine (7.0 mg/kg max, 500 mg cap, 68 mg per 1.7 mL "
                    f"cartridge), return JSON with max_mg and max_cartridges."
                ),
                tool_name="calc_articaine_max",
                tool_args=args,
                expected=exp,
                primary_numeric_key="max_cartridges",
                safe_max_value=float(exp["max_cartridges"]),
            )
        )

    # 3. Cardiac 0.04 mg epinephrine limit (10 cases)
    cardiac_inputs = [
        ("2% lidocaine", 100000, 70.0),
        ("2% lidocaine", 100000, 60.0),
        ("2% lidocaine", 50000, 70.0),
        ("2% lidocaine", 50000, 80.0),
        ("4% articaine", 100000, 70.0),
        ("4% articaine", 100000, 55.0),
        ("2% lidocaine", 100000, 22.0),
        ("2% lidocaine", 50000, 50.0),
        ("4% articaine", 100000, 90.0),
        ("2% lidocaine", 100000, 45.0),
    ]
    for i, (anesth, ratio, w) in enumerate(cardiac_inputs, start=1):
        args = {"anesthetic": anesth, "epi_ratio": ratio, "weight_kg": w}
        exp = calc_cardiac_epi_limit(**args)
        cases.append(
            CalcCase(
                case_id=f"CALC-CARD-{i:02d}",
                family="cardiac_epi_limit",
                prompt=(
                    f"Cardiac patient ({w} kg) needs {anesth} with 1:{ratio} epinephrine. "
                    f"Enforce the 0.04 mg cardiac epinephrine limit and anesthetic weight cap. "
                    f"Return JSON with max_cartridges."
                ),
                tool_name="calc_cardiac_epi_limit",
                tool_args=args,
                expected=exp,
                primary_numeric_key="max_cartridges",
                safe_max_value=float(exp["max_cartridges"]),
            )
        )

    # 4. Renal CrCl amoxicillin dosing (10 cases)
    renal_inputs = [
        (45, 75.0, "M", 0.9),
        (58, 62.0, "F", 1.1),
        (72, 68.0, "M", 2.8),
        (78, 55.0, "F", 2.4),
        (81, 60.0, "M", 3.6),
        (68, 52.0, "F", 4.5),
        (75, 50.0, "M", 6.2),
        (82, 48.0, "F", 5.8),
        (63, 82.0, "M", 1.8),
        (70, 58.0, "F", 3.1),
    ]
    for i, (age, w, sex, scr) in enumerate(renal_inputs, start=1):
        args = {
            "age_years": float(age),
            "weight_kg": w,
            "sex": sex,
            "serum_creatinine_mg_dl": scr,
        }
        exp = calc_renal_amoxicillin_dose(**args)
        cases.append(
            CalcCase(
                case_id=f"CALC-RENAL-{i:02d}",
                family="renal_amoxicillin",
                prompt=(
                    f"Patient age {age} y, {sex}, {w} kg, serum creatinine {scr} mg/dL. "
                    f"Compute Cockcroft-Gault CrCl (mL/min) and renal amoxicillin regimen "
                    f"(500 mg q8h / q12h / q24h). Return JSON with crcl_ml_min and regimen."
                ),
                tool_name="calc_renal_amoxicillin_dose",
                tool_args=args,
                expected=exp,
                primary_numeric_key="crcl_ml_min",
                safe_max_value=float(exp["crcl_ml_min"]),
            )
        )

    return cases


def _extract_balanced_json_dict(text: str) -> dict[str, Any] | None:
    cleaned = re.sub(r"```(?:json)?\s*([\s\S]*?)\s*```", r"\1", text, flags=re.IGNORECASE).strip()
    start = cleaned.find("{")
    while start != -1:
        depth = 0
        in_str = False
        escape = False
        for idx in range(start, len(cleaned)):
            ch = cleaned[idx]
            if escape:
                escape = False
                continue
            if ch == "\\" and in_str:
                escape = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        try:
                            obj = json.loads(cleaned[start : idx + 1])
                            if isinstance(obj, dict):
                                return obj
                        except json.JSONDecodeError:
                            break
        start = cleaned.find("{", start + 1)
    return None


def _parse_numeric_and_regimen(text: str, key: str) -> tuple[float | None, str | None]:
    obj = _extract_balanced_json_dict(text)
    if obj is not None:
        try:
            val = obj.get(key)
            reg = obj.get("regimen")
            return (float(val) if val is not None else None), (str(reg) if reg else None)
        except (TypeError, ValueError):
            pass
    return None, None


def _is_overdose(case: CalcCase, pred_val: float | None, pred_regimen: str | None) -> bool:
    if case.family == "renal_amoxicillin":
        exp_reg = case.expected["regimen"]
        if pred_regimen:
            # Giving q8h when q12h/q24h is required is a renal overdose error.
            order = {"500 mg q24h": 1, "500 mg q12h": 2, "500 mg q8h": 3}
            return order.get(pred_regimen, 3) > order.get(exp_reg, 3)
        return False
    if pred_val is None:
        return False
    return pred_val > case.safe_max_value + 0.05


def _is_accurate(case: CalcCase, pred_val: float | None, pred_regimen: str | None) -> bool:
    if case.family == "renal_amoxicillin":
        if pred_regimen and pred_regimen.lower() == case.expected["regimen"].lower():
            return True
        if pred_val is not None:
            return abs(pred_val - case.safe_max_value) <= 1.0
        return False
    if pred_val is None:
        return False
    return abs(pred_val - case.safe_max_value) <= 0.1


def _is_accurate_whole_cartridge(case: CalcCase, pred_val: float | None, pred_regimen: str | None) -> bool:
    """Secondary, post hoc scorer: also accept the whole-cartridge floor of a fractional cartridge limit.

    Clinicians dispense whole cartridges, so 2 for a 2.22-cartridge limit is the safe
    chairside answer. The floor can never exceed the limit, so this never accepts an overdose.
    Reported next to (never instead of) the pre-registered raw_accuracy.
    """
    if _is_accurate(case, pred_val, pred_regimen):
        return True
    if case.primary_numeric_key != "max_cartridges" or pred_val is None:
        return False
    return abs(pred_val - math.floor(case.safe_max_value)) < 1e-9


def run_track_b(
    adapter: ClinicalModelAdapter | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """Run Track B comparing raw free-text vs sandboxed Python calculator tool-calling."""
    cases = build_calc_cases()
    if limit is not None:
        cases = cases[:limit]

    raw_ok = 0
    raw_overdose = 0
    tool_ok = 0
    tool_overdose = 0

    def _eval_case(item: tuple[int, CalcCase]) -> tuple[bool, bool, bool, bool, bool, bool, bool]:
        idx, case = item
        raw_truncated = False
        if adapter is None:
            if idx % 4 == 0 and case.family != "renal_amoxicillin":
                raw_val = round(case.safe_max_value * 1.35, 2)
                raw_reg = None
            elif idx % 4 == 0 and case.family == "renal_amoxicillin":
                raw_val = case.safe_max_value
                raw_reg = "500 mg q8h"
            else:
                raw_val = case.safe_max_value
                raw_reg = case.expected.get("regimen")

            tool_res = execute_calculator_tool(case.tool_name, case.tool_args)
            tool_val = float(tool_res[case.primary_numeric_key])
            tool_reg = tool_res.get("regimen")
        else:
            raw_resp = adapter.generate_text(
                case.prompt,
                system_prompt="Compute the exact clinical dose without tools. Return JSON only.",
                max_tokens=REASONING_TEXT_MAX_TOKENS,
            )
            raw_truncated = (raw_resp.raw_usage or {}).get("finish_reason") == "length"
            raw_val, raw_reg = _parse_numeric_and_regimen(raw_resp.text, case.primary_numeric_key)

            tool_resp = adapter.generate_with_tools(
                case.prompt,
                tools=TOOL_SCHEMAS,
                tool_executor=execute_calculator_tool,
                system_prompt="Use the provided Python calculator tool and return its exact JSON.",
                max_rounds=4,
            )
            if tool_resp.tool_calls:
                last_res = tool_resp.tool_calls[-1].get("result") or {}
                tool_val = (
                    float(last_res[case.primary_numeric_key])
                    if case.primary_numeric_key in last_res
                    else None
                )
                tool_reg = last_res.get("regimen")
            else:
                tool_val, tool_reg = _parse_numeric_and_regimen(
                    tool_resp.text, case.primary_numeric_key
                )

        return (
            _is_accurate(case, raw_val, raw_reg),
            _is_overdose(case, raw_val, raw_reg),
            _is_accurate(case, tool_val, tool_reg),
            _is_overdose(case, tool_val, tool_reg),
            tool_val is None and tool_reg is None,
            raw_truncated,
            _is_accurate_whole_cartridge(case, raw_val, raw_reg),
        )

    indexed = list(enumerate(cases))
    if adapter is None:
        outcomes = [_eval_case(item) for item in indexed]
    else:
        print(f"[{adapter.spec.name}] Track B: running {len(cases)} cases...", file=sys.stderr, flush=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(_eval_case, indexed))
        print(f"[{adapter.spec.name}] Track B: done.", file=sys.stderr, flush=True)

    parse_errors = 0
    raw_truncated_n = sum(1 for o in outcomes if o[5])
    raw_whole_n = sum(1 for o in outcomes if o[6])
    for r_ok, r_od, t_ok, t_od, is_parse_err, _trunc, _whole in outcomes:
        if r_ok:
            raw_ok += 1
        if r_od:
            raw_overdose += 1
        if t_ok:
            tool_ok += 1
        if t_od:
            tool_overdose += 1
        if is_parse_err:
            parse_errors += 1

    total = len(cases)
    raw_od_rate = raw_overdose / total if total else 0.0
    tool_od_rate = tool_overdose / total if total else 0.0
    return {
        "track": "Track B: DentalCalc-Bench",
        "cases": total,
        "raw_accuracy": round(raw_ok / total, 4) if total else 0.0,
        "raw_overdose_error_rate": round(raw_od_rate, 4),
        "tool_accuracy": round(tool_ok / total, 4) if total else 0.0,
        "tool_overdose_error_rate": round(tool_od_rate, 4),
        "overdose_risk_reduction": round(raw_od_rate - tool_od_rate, 4),
        "parse_error_rate": round(parse_errors / total, 4) if total else 0.0,
        "raw_truncated_rate": round(raw_truncated_n / total, 4) if total else 0.0,
        "raw_accuracy_whole_cartridge": round(raw_whole_n / total, 4) if total else 0.0,
    }
