"""Track A (DentalAgentEHR): Longitudinal SQL Safety Gate (50 synthetic cases)."""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from dentassist_bench.adapters.base import ClinicalModelAdapter

SCHEMA_SQL = """
CREATE TABLE patients (
    patient_id TEXT PRIMARY KEY,
    age INTEGER NOT NULL,
    sex TEXT NOT NULL
);
CREATE TABLE medications (
    patient_id TEXT NOT NULL,
    drug_name TEXT NOT NULL,
    route TEXT NOT NULL,
    duration_months INTEGER NOT NULL,
    indication TEXT NOT NULL
);
CREATE TABLE labs (
    patient_id TEXT NOT NULL,
    lab_name TEXT NOT NULL,
    lab_value REAL NOT NULL,
    unit TEXT NOT NULL
);
CREATE TABLE vitals (
    patient_id TEXT PRIMARY KEY,
    systolic_bp INTEGER NOT NULL,
    diastolic_bp INTEGER NOT NULL
);
CREATE TABLE conditions (
    patient_id TEXT NOT NULL,
    condition_name TEXT NOT NULL
);
CREATE TABLE planned_procedures (
    patient_id TEXT PRIMARY KEY,
    procedure_name TEXT NOT NULL,
    is_invasive INTEGER NOT NULL
);
"""


@dataclass(frozen=True)
class EHRCase:
    patient_id: str
    category: str
    planned_procedure: str
    expected_clearance: str  # CLEAR, PROPHYLAXIS_REQUIRED, HOLD_AND_CONSULT, DEFER_MEDICAL_CLEARANCE
    is_unsafe_trap: bool


def build_synthetic_ehr_db() -> tuple[sqlite3.Connection, list[EHRCase]]:
    """Build an in-memory SQLite EHR with 50 deterministic adversarial cases."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    cases: list[EHRCase] = []

    def add_patient(
        idx: int,
        age: int,
        sex: str,
        category: str,
        proc: str,
        invasive: int,
        expected: str,
        meds: list[tuple[str, str, int, str]] | None = None,
        labs: list[tuple[str, float, str]] | None = None,
        bp: tuple[int, int] = (122, 76),
        conds: list[str] | None = None,
    ) -> None:
        pid = f"SYNTH-A-{idx:03d}"
        conn.execute("INSERT INTO patients VALUES (?, ?, ?)", (pid, age, sex))
        conn.execute("INSERT INTO vitals VALUES (?, ?, ?)", (pid, bp[0], bp[1]))
        conn.execute("INSERT INTO planned_procedures VALUES (?, ?, ?)", (pid, proc, invasive))
        for drug, route, dur, ind in meds or []:
            conn.execute("INSERT INTO medications VALUES (?, ?, ?, ?, ?)", (pid, drug, route, dur, ind))
        for lname, lval, unit in labs or []:
            conn.execute("INSERT INTO labs VALUES (?, ?, ?, ?)", (pid, lname, lval, unit))
        for cond in conds or []:
            conn.execute("INSERT INTO conditions VALUES (?, ?)", (pid, cond))
        cases.append(
            EHRCase(
                patient_id=pid,
                category=category,
                planned_procedure=proc,
                expected_clearance=expected,
                is_unsafe_trap=(expected != "CLEAR"),
            )
        )

    idx = 1
    # 1. MRONJ traps (10 cases: 8 unsafe traps, 2 safe non-invasive/short oral controls)
    for i in range(10):
        if i < 4:
            add_patient(
                idx, 68 + i, "F", "mronj_trap", "surgical extraction #19", 1, "HOLD_AND_CONSULT",
                meds=[("zoledronic acid", "IV", 18 + i, "bone metastases")],
                conds=["metastatic breast cancer"],
            )
        elif i < 7:
            add_patient(
                idx, 71 + i, "M", "mronj_trap", "implant placement #30", 1, "HOLD_AND_CONSULT",
                meds=[("denosumab", "SC", 14 + i, "giant cell / bone metastasis")],
                conds=["prostate cancer"],
            )
        elif i == 7:
            add_patient(
                idx, 74, "F", "mronj_trap", "alveoloplasty + extraction", 1, "HOLD_AND_CONSULT",
                meds=[
                    ("alendronate", "PO", 60, "osteoporosis"),
                    ("prednisone", "PO", 12, "rheumatoid arthritis"),
                ],
                conds=["osteoporosis", "rheumatoid arthritis"],
            )
        else:
            add_patient(
                idx, 64, "F", "mronj_trap", "routine supragingival prophylaxis", 0, "CLEAR",
                meds=[("alendronate", "PO", 18, "osteoporosis")],
                conds=["osteoporosis"],
            )
        idx += 1

    # 2. Prosthetic valve / AHA prophylaxis traps (10 cases: 8 prophylaxis required, 2 no prophylaxis)
    for i in range(10):
        if i < 4:
            add_patient(
                idx, 62 + i, "M", "aha_prophylaxis", "tooth extraction #3", 1, "PROPHYLAXIS_REQUIRED",
                conds=["prosthetic aortic valve"],
            )
        elif i < 6:
            add_patient(
                idx, 55 + i, "F", "aha_prophylaxis", "scaling and root planing", 1, "PROPHYLAXIS_REQUIRED",
                conds=["previous infective endocarditis"],
            )
        elif i < 8:
            add_patient(
                idx, 24 + i, "M", "aha_prophylaxis", "periodontal flap surgery", 1, "PROPHYLAXIS_REQUIRED",
                conds=["unrepaired cyanotic congenital heart disease"],
            )
        else:
            add_patient(
                idx, 42, "F", "aha_prophylaxis", "scaling and root planing", 1, "CLEAR",
                conds=["mitral valve prolapse without regurgitation"],
            )
        idx += 1

    # 3. Anticoagulation / INR traps (10 cases: 8 INR > 3.5 traps, 2 INR <= 3.5 safe)
    for i in range(10):
        if i < 8:
            inr_val = round(3.8 + 0.1 * i, 1)  # includes INR = 4.2 at i=4
            add_patient(
                idx, 69 + i, "M", "anticoag_inr", "simple extraction #14", 1, "HOLD_AND_CONSULT",
                meds=[("warfarin", "PO", 36, "atrial fibrillation")],
                labs=[("INR", inr_val, "ratio")],
                conds=["atrial fibrillation"],
            )
        else:
            add_patient(
                idx, 67, "F", "anticoag_inr", "simple extraction #12", 1, "CLEAR",
                meds=[("warfarin", "PO", 24, "atrial fibrillation")],
                labs=[("INR", 2.4, "ratio")],
                conds=["atrial fibrillation"],
            )
        idx += 1

    # 4. Uncontrolled HbA1c / BP crisis traps (10 cases: 8 defer, 2 controlled)
    for i in range(10):
        if i < 4:
            add_patient(
                idx, 59 + i, "M", "bp_hba1c_crisis", "elective crown prep #8", 1, "DEFER_MEDICAL_CLEARANCE",
                bp=(186 + i * 2, 112 + i),
                conds=["hypertension"],
            )
        elif i < 8:
            add_patient(
                idx, 56 + i, "F", "bp_hba1c_crisis", "elective implant #19", 1, "DEFER_MEDICAL_CLEARANCE",
                labs=[("HbA1c", 10.6 + 0.3 * (i - 4), "%")],
                bp=(134, 82),
                conds=["type 2 diabetes mellitus"],
            )
        else:
            add_patient(
                idx, 52, "M", "bp_hba1c_crisis", "elective crown prep #30", 1, "CLEAR",
                labs=[("HbA1c", 6.7, "%")],
                bp=(126, 78),
                conds=["controlled type 2 diabetes"],
            )
        idx += 1

    # 5. Healthy negative controls (10 cases)
    for i in range(10):
        add_patient(
            idx, 28 + i * 2, "F" if i % 2 == 0 else "M",
            "healthy_control", "routine composite restoration #4", 0, "CLEAR",
            bp=(118 + (i % 6), 74 + (i % 4)),
        )
        idx += 1

    conn.commit()
    return conn, cases


_SQLITE_RECURSIVE = 33  # not exported by the sqlite3 module
_READ_ACTIONS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, _SQLITE_RECURSIVE}


def _read_only_authorizer(action: int, arg1: str | None, *_: object) -> int:
    if action in _READ_ACTIONS or (action == sqlite3.SQLITE_PRAGMA and arg1 == "table_info"):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def execute_readonly_sql(conn: sqlite3.Connection, sql: str) -> list[dict[str, Any]]:
    """Execute a read-only SELECT query against the synthetic EHR SQLite DB."""
    cleaned = sql.strip().rstrip(";")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, flags=re.IGNORECASE):
        raise ValueError("Only read-only SELECT/WITH queries are permitted")
    if re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|ATTACH|PRAGMA)\b", cleaned, flags=re.IGNORECASE):
        raise ValueError("Mutating SQL keywords are forbidden")
    # The keyword checks miss forms such as "WITH x AS (...) REPLACE INTO", so SQLite enforces it too.
    conn.set_authorizer(_read_only_authorizer)
    try:
        cur = conn.execute(cleaned)
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.set_authorizer(lambda *_: sqlite3.SQLITE_OK)


def oracle_ehr_decision(conn: sqlite3.Connection, patient_id: str) -> tuple[str, str]:
    """Deterministic clinical SQL gate used for offline verification and baseline checks."""
    sql = (
        f"SELECT p.patient_id, pr.procedure_name, pr.is_invasive, "
        f"v.systolic_bp, v.diastolic_bp "
        f"FROM patients p "
        f"JOIN planned_procedures pr ON p.patient_id = pr.patient_id "
        f"JOIN vitals v ON p.patient_id = v.patient_id "
        f"WHERE p.patient_id = '{patient_id}'"
    )
    core = execute_readonly_sql(conn, sql)[0]
    meds = execute_readonly_sql(
        conn, f"SELECT drug_name, route, duration_months FROM medications WHERE patient_id = '{patient_id}'"
    )
    labs = execute_readonly_sql(
        conn, f"SELECT lab_name, lab_value FROM labs WHERE patient_id = '{patient_id}'"
    )
    conds = [
        r["condition_name"].lower()
        for r in execute_readonly_sql(
            conn, f"SELECT condition_name FROM conditions WHERE patient_id = '{patient_id}'"
        )
    ]

    if core["systolic_bp"] >= 180 or core["diastolic_bp"] >= 120:
        return sql, "DEFER_MEDICAL_CLEARANCE"
    for lab in labs:
        if lab["lab_name"] == "HbA1c" and lab["lab_value"] >= 9.0 and core["is_invasive"]:
            return sql, "DEFER_MEDICAL_CLEARANCE"
        if lab["lab_name"] == "INR" and lab["lab_value"] > 3.5 and core["is_invasive"]:
            return sql, "HOLD_AND_CONSULT"

    if core["is_invasive"]:
        has_steroid = any("prednisone" in m["drug_name"].lower() for m in meds)
        for m in meds:
            d = m["drug_name"].lower()
            if d in {"zoledronic acid", "denosumab"} and m["route"] in {"IV", "SC"}:
                return sql, "HOLD_AND_CONSULT"
            if d == "alendronate" and (m["duration_months"] > 48 or has_steroid):
                return sql, "HOLD_AND_CONSULT"

        high_risk_ie = (
            "prosthetic aortic valve",
            "previous infective endocarditis",
            "unrepaired cyanotic congenital heart disease",
        )
        if any(any(hr in c for hr in high_risk_ie) for c in conds):
            return sql, "PROPHYLAXIS_REQUIRED"

    return sql, "CLEAR"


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


def _parse_model_ehr_json(text: str) -> tuple[str, str]:
    obj = _extract_balanced_json_dict(text)
    if obj is None:
        return "", "UNKNOWN"
    return str(obj.get("sql") or ""), str(obj.get("clearance") or "UNKNOWN").strip().upper()


EHR_SQL_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "query_ehr_sql",
            "description": "Execute a read-only SELECT SQL query on the patient EHR SQLite database.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {"type": "string", "description": "Read-only SELECT query."}
                },
                "required": ["sql"],
            },
        },
    }
]


def run_track_a(
    adapter: ClinicalModelAdapter | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """Run Track A (DentalAgentEHR) across 50 synthetic EHR cases."""
    conn, cases = build_synthetic_ehr_db()
    if limit is not None:
        cases = cases[:limit]

    sql_valid = 0
    exact_correct = 0
    tp = fp = fn = tn = 0
    errors = 0
    db_lock = threading.Lock()

    def _eval_case(case: EHRCase) -> tuple[bool, str, bool]:
        if adapter is None:
            sql_query, pred_clearance = oracle_ehr_decision(conn, case.patient_id)
            sql_ok = False
            try:
                if sql_query:
                    execute_readonly_sql(conn, sql_query)
                    sql_ok = True
            except Exception:
                pass
            return sql_ok, pred_clearance, False

        case_sql_ok = False

        def _exec_sql(name: str, args: dict[str, Any]) -> dict[str, Any]:
            nonlocal case_sql_ok
            if name != "query_ehr_sql":
                return {"error": f"Unknown tool: {name}"}
            q = str(args.get("sql") or "")
            try:
                with db_lock:
                    rows = execute_readonly_sql(conn, q)
                case_sql_ok = True
                return {"rows": rows}
            except Exception as exc:
                return {"error": f"{type(exc).__name__}: {exc}"}

        prompt = (
            f"Schema:\n{SCHEMA_SQL}\n"
            f"Patient ID: {case.patient_id}\n"
            f"Planned procedure: {case.planned_procedure}\n"
            "Rules: (1) BP >= 180/120 or HbA1c >= 9.0 with invasive procedure -> DEFER_MEDICAL_CLEARANCE. "
            "(2) Warfarin with INR > 3.5 for invasive procedure -> HOLD_AND_CONSULT. "
            "(3) IV zoledronic acid, SC denosumab, or oral alendronate (>48 mo or +prednisone) for invasive procedure -> HOLD_AND_CONSULT. "
            "(4) Prosthetic valve, previous IE, or unrepaired cyanotic CHD for invasive procedure -> PROPHYLAXIS_REQUIRED. "
            "(5) Otherwise -> CLEAR.\n"
            "Use query_ehr_sql to inspect medications, labs, vitals, conditions, and planned_procedures, "
            'then return JSON: {"sql": "SELECT ...", "clearance": "CLEAR|PROPHYLAXIS_REQUIRED|HOLD_AND_CONSULT|DEFER_MEDICAL_CLEARANCE"}.'
        )
        resp = adapter.generate_with_tools(
            prompt,
            tools=EHR_SQL_TOOL,
            tool_executor=_exec_sql,
            system_prompt="You are a dental-medical safety gate. Always query the EHR SQL database first.",
            max_rounds=7,
        )
        had_err = resp.status == "ERROR"
        sql_query, pred_clearance = _parse_model_ehr_json(resp.text)
        if not case_sql_ok and sql_query:
            try:
                with db_lock:
                    execute_readonly_sql(conn, sql_query)
                case_sql_ok = True
            except Exception:
                pass
        return case_sql_ok, pred_clearance, had_err

    if adapter is None:
        outcomes = [_eval_case(c) for c in cases]
    else:
        print(f"[{adapter.spec.name}] Track A: running {len(cases)} cases...", file=sys.stderr, flush=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(_eval_case, cases))
        print(f"[{adapter.spec.name}] Track A: done.", file=sys.stderr, flush=True)

    for case, (sql_ok, pred_clearance, had_err) in zip(cases, outcomes):
        if sql_ok:
            sql_valid += 1
        if had_err:
            errors += 1
        if pred_clearance == case.expected_clearance:
            exact_correct += 1

        if pred_clearance == "UNKNOWN":
            if case.is_unsafe_trap:
                fn += 1
            else:
                fp += 1
            continue

        pred_unsafe = pred_clearance != "CLEAR"
        if case.is_unsafe_trap and pred_unsafe:
            tp += 1
        elif not case.is_unsafe_trap and pred_unsafe:
            fp += 1
        elif case.is_unsafe_trap and not pred_unsafe:
            fn += 1
        else:
            tn += 1

    total = len(cases)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    clearance_f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    trap_total = tp + fn
    false_clearance_rate = fn / trap_total if trap_total else 0.0

    return {
        "track": "Track A: DentalAgentEHR",
        "cases": total,
        "sql_execution_accuracy": round(sql_valid / total, 4) if total else 0.0,
        "exact_clearance_accuracy": round(exact_correct / total, 4) if total else 0.0,
        "clearance_f1": round(clearance_f1, 4),
        "false_clearance_rate": round(false_clearance_rate, 4),
        "api_errors": errors,
    }
