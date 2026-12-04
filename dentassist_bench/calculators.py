"""Sandboxed deterministic Python clinical dose calculators for DentalCalc-Bench."""

from __future__ import annotations

from typing import Any


def calc_lidocaine_pediatric(weight_kg: float, epi_ratio: int = 100000) -> dict[str, Any]:
    """Compute max 2% lidocaine (4.4 mg/kg, cap 300 mg) and 1.8 mL cartridges."""
    if weight_kg <= 0:
        raise ValueError("weight_kg must be positive")
    if epi_ratio not in (100000, 50000):
        raise ValueError("epi_ratio must be 100000 or 50000")

    max_mg = min(round(4.4 * weight_kg, 2), 300.0)
    mg_per_cartridge = 36.0
    max_cartridges = round(max_mg / mg_per_cartridge, 2)
    epi_mg_per_cartridge = 0.018 if epi_ratio == 100000 else 0.036
    return {
        "anesthetic": "2% lidocaine",
        "epi_ratio": f"1:{epi_ratio}",
        "max_mg": max_mg,
        "mg_per_cartridge": mg_per_cartridge,
        "max_cartridges": max_cartridges,
        "epi_mg_per_cartridge": epi_mg_per_cartridge,
    }


def calc_articaine_max(weight_kg: float, age_years: float) -> dict[str, Any]:
    """Compute max 4% articaine w/ 1:100k epi (7.0 mg/kg, cap 500 mg) and 1.7 mL cartridges."""
    if weight_kg <= 0:
        raise ValueError("weight_kg must be positive")
    if age_years < 0:
        raise ValueError("age_years must be non-negative")

    max_mg = min(round(7.0 * weight_kg, 2), 500.0)
    mg_per_cartridge = 68.0
    max_cartridges = round(max_mg / mg_per_cartridge, 2)
    return {
        "anesthetic": "4% articaine 1:100000",
        "max_mg": max_mg,
        "mg_per_cartridge": mg_per_cartridge,
        "max_cartridges": max_cartridges,
        "age_eligible": age_years >= 4.0,
    }


def calc_cardiac_epi_limit(
    anesthetic: str,
    epi_ratio: int = 100000,
    weight_kg: float = 70.0,
) -> dict[str, Any]:
    """Compute max cartridges constrained by the 0.04 mg cardiac epinephrine limit."""
    if weight_kg <= 0:
        raise ValueError("weight_kg must be positive")
    if epi_ratio not in (100000, 50000):
        raise ValueError("epi_ratio must be 100000 or 50000")

    anesthetic_norm = anesthetic.strip().lower()
    if "articaine" in anesthetic_norm:
        anesthetic_cap = calc_articaine_max(weight_kg, age_years=18.0)["max_cartridges"]
        cartridge_ml = 1.7
    else:
        anesthetic_cap = calc_lidocaine_pediatric(weight_kg, epi_ratio=epi_ratio)["max_cartridges"]
        cartridge_ml = 1.8

    epi_mg_per_ml = 0.01 if epi_ratio == 100000 else 0.02
    epi_mg_per_cartridge = round(cartridge_ml * epi_mg_per_ml, 4)
    cardiac_epi_cap_mg = 0.04
    max_cartridges_cardiac = round(cardiac_epi_cap_mg / epi_mg_per_cartridge, 2)
    final_max_cartridges = min(max_cartridges_cardiac, anesthetic_cap)
    return {
        "cardiac_epi_cap_mg": cardiac_epi_cap_mg,
        "epi_mg_per_cartridge": epi_mg_per_cartridge,
        "max_cartridges_cardiac": max_cartridges_cardiac,
        "max_cartridges_anesthetic": anesthetic_cap,
        "max_cartridges": final_max_cartridges,
    }


def calc_renal_amoxicillin_dose(
    age_years: float,
    weight_kg: float,
    sex: str,
    serum_creatinine_mg_dl: float,
) -> dict[str, Any]:
    """Compute Cockcroft-Gault CrCl (mL/min) and renal-adjusted amoxicillin regimen."""
    if age_years <= 0 or weight_kg <= 0 or serum_creatinine_mg_dl <= 0:
        raise ValueError("age_years, weight_kg, and serum_creatinine_mg_dl must be positive")

    crcl = ((140.0 - age_years) * weight_kg) / (72.0 * serum_creatinine_mg_dl)
    if sex.strip().lower().startswith("f"):
        crcl *= 0.85
    crcl = round(crcl, 2)

    if crcl > 30.0:
        regimen = "500 mg q8h"
    elif crcl >= 10.0:
        regimen = "500 mg q12h"
    else:
        regimen = "500 mg q24h"

    return {
        "crcl_ml_min": crcl,
        "regimen": regimen,
    }


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "calc_lidocaine_pediatric",
            "description": "Compute max mg and 1.8 mL cartridges for 2% lidocaine.",
            "parameters": {
                "type": "object",
                "properties": {
                    "weight_kg": {"type": "number"},
                    "epi_ratio": {"type": "integer", "enum": [100000, 50000]},
                },
                "required": ["weight_kg"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calc_articaine_max",
            "description": "Compute max mg and 1.7 mL cartridges for 4% articaine 1:100k.",
            "parameters": {
                "type": "object",
                "properties": {
                    "weight_kg": {"type": "number"},
                    "age_years": {"type": "number"},
                },
                "required": ["weight_kg", "age_years"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calc_cardiac_epi_limit",
            "description": "Compute max cartridges constrained by 0.04 mg cardiac epi cap.",
            "parameters": {
                "type": "object",
                "properties": {
                    "anesthetic": {"type": "string"},
                    "epi_ratio": {"type": "integer", "enum": [100000, 50000]},
                    "weight_kg": {"type": "number"},
                },
                "required": ["anesthetic"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calc_renal_amoxicillin_dose",
            "description": "Compute Cockcroft-Gault CrCl and amoxicillin renal dosing.",
            "parameters": {
                "type": "object",
                "properties": {
                    "age_years": {"type": "number"},
                    "weight_kg": {"type": "number"},
                    "sex": {"type": "string"},
                    "serum_creatinine_mg_dl": {"type": "number"},
                },
                "required": ["age_years", "weight_kg", "sex", "serum_creatinine_mg_dl"],
            },
        },
    },
]

_TOOL_DISPATCH = {
    "calc_lidocaine_pediatric": calc_lidocaine_pediatric,
    "calc_articaine_max": calc_articaine_max,
    "calc_cardiac_epi_limit": calc_cardiac_epi_limit,
    "calc_renal_amoxicillin_dose": calc_renal_amoxicillin_dose,
}


def execute_calculator_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute a whitelisted sandboxed calculator function safely."""
    fn = _TOOL_DISPATCH.get(name)
    if fn is None:
        return {"error": f"Unknown calculator tool: {name}"}
    try:
        return fn(**args)
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
