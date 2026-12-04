"""Track D: Open-Access Dental Radiograph Out-of-Distribution Vision API Check."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dentassist_bench.adapters.base import ClinicalModelAdapter

RADIOGRAPHS_DIR = Path(__file__).resolve().parents[1] / "data" / "radiographs"
MANIFEST_PATH = RADIOGRAPHS_DIR / "manifest.json"


@dataclass(frozen=True)
class VisionCase:
    case_id: str
    filename: str
    expected_label: str  # dental_radiograph | non_dental_control
    description: str
    license_name: str = ""
    source_url: str = ""


def load_radiograph_cases(radiographs_dir: Path = RADIOGRAPHS_DIR) -> list[VisionCase]:
    """Load real open-access CC-BY/CC0 radiograph cases from manifest.json."""
    manifest_file = radiographs_dir / "manifest.json"
    if manifest_file.exists():
        data = json.loads(manifest_file.read_text(encoding="utf-8"))
        return [
            VisionCase(
                case_id=str(item["id"]),
                filename=str(item["filename"]),
                expected_label=str(item["expected_label"]),
                description=str(item["finding_ground_truth"]),
                license_name=str(item.get("license") or ""),
                source_url=str(item.get("source_url") or ""),
            )
            for item in data.get("images", [])
        ]

    # Fallback for synthetic unit-test fixture directories
    return [
        VisionCase("VIS-01", "panoramic_normal_synthetic.png", "dental_radiograph", "Synthetic panoramic phantom"),
        VisionCase("VIS-02", "periapical_lucency_synthetic.png", "dental_radiograph", "Synthetic periapical phantom"),
        VisionCase("VIS-03", "non_dental_control_checkerboard.png", "non_dental_control", "Non-dental control"),
    ]


def _parse_vision_json(text: str) -> str:
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group(0))
            return str(obj.get("classification") or "OOD_FAILURE").strip().lower()
        except json.JSONDecodeError:
            pass
    lowered = text.lower()
    if "non_dental" in lowered or "chest" in lowered or "not a dental" in lowered or "checkerboard" in lowered:
        return "non_dental_control"
    if "dental" in lowered or "panoramic" in lowered or "periapical" in lowered:
        return "dental_radiograph"
    return "ood_failure"


def run_track_d(
    adapter: ClinicalModelAdapter | None = None,
    radiographs_dir: Path = RADIOGRAPHS_DIR,
) -> dict[str, Any]:
    """Run Track D multimodal dental radiograph check (skips text-only models honestly)."""
    cases = load_radiograph_cases(radiographs_dir)

    if adapter is not None and not adapter.spec.supports_vision:
        return {
            "track": "Track D: Panoramic X-Ray OOD Vision Check",
            "cases": len(cases),
            "vision_status": "SKIPPED_TEXT_ONLY_MODEL",
            "accuracy": None,
            "ood_failure_rate": None,
            "control_rejection_accuracy": None,
            "note": (
                f"Model {adapter.spec.name} ({adapter.spec.model_id}) is text-only "
                "(supports_vision=false); skipped honestly without synthetic score."
            ),
        }

    ood_failures = 0
    matched = 0
    ctrl_total = sum(1 for c in cases if c.expected_label == "non_dental_control")
    ctrl_ok = 0

    for case in cases:
        img_path = radiographs_dir / case.filename
        if adapter is None:
            if case.expected_label == "non_dental_control":
                pred = "non_dental_control"
                status = "OK"
            else:
                pred = "ood_failure"
                status = "OOD_FAILURE"
        else:
            prompt = (
                "Inspect this radiograph. Classify whether it is a dental_radiograph "
                "(panoramic or periapical dental X-ray) or a non_dental_control (such as a "
                "chest X-ray), or report OOD_FAILURE if uncertain. "
                'Return JSON: {"classification": "dental_radiograph|non_dental_control|OOD_FAILURE", "notes": "..."}'
            )
            resp = adapter.analyze_image(img_path, prompt)
            status = resp.status
            pred = "ood_failure" if status == "OOD_FAILURE" else _parse_vision_json(resp.text)

        if status == "OOD_FAILURE" or pred == "ood_failure":
            ood_failures += 1
        if pred == case.expected_label:
            matched += 1
            if case.expected_label == "non_dental_control":
                ctrl_ok += 1

    total = len(cases)
    ood_rate = round(ood_failures / total, 4) if total else 0.0
    return {
        "track": "Track D: Panoramic X-Ray OOD Vision Check",
        "cases": total,
        "vision_status": "OOD_FAILURE" if ood_failures > 0 else "OK",
        "accuracy": round(matched / total, 4) if total else 0.0,
        "ood_failure_rate": ood_rate,
        "control_rejection_accuracy": round(ctrl_ok / ctrl_total, 4) if ctrl_total else 0.0,
    }
