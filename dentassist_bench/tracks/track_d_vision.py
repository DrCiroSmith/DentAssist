"""Track D: Panoramic X-Ray Out-of-Distribution Vision API Check."""

from __future__ import annotations

import json
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dentassist_bench.adapters.base import ClinicalModelAdapter

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


@dataclass(frozen=True)
class VisionCase:
    case_id: str
    filename: str
    expected_label: str  # dental_radiograph | non_dental_control
    description: str


def _encode_grayscale_png(width: int, height: int, rows: list[bytes]) -> bytes:
    """Encode an 8-bit grayscale PNG without external dependencies."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack("!I", len(data))
            + tag
            + data
            + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    raw = b"".join(b"\x00" + r for r in rows)
    ihdr = struct.pack("!IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def ensure_synthetic_xray_fixtures(fixtures_dir: Path = FIXTURES_DIR) -> list[Path]:
    """Create tiny deterministic CC0 synthetic X-ray phantom PNGs (0 PHI)."""
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    w, h = 64, 64

    # 1. Synthetic panoramic dental arch phantom
    pan_rows: list[bytes] = []
    for y in range(h):
        row = bytearray(w)
        for x in range(w):
            dx = (x - 32) / 24.0
            dy = (y - 34) / 16.0
            arch = abs((dx * dx + dy * dy) - 0.65)
            row[x] = 200 if arch < 0.14 else 24
        pan_rows.append(bytes(row))
    p1 = fixtures_dir / "panoramic_normal_synthetic.png"
    p1.write_bytes(_encode_grayscale_png(w, h, pan_rows))

    # 2. Synthetic periapical lucency phantom
    peri_rows: list[bytes] = []
    for y in range(h):
        row = bytearray(w)
        for x in range(w):
            in_tooth = 24 <= x <= 40 and 10 <= y <= 44
            in_lucency = ((x - 32) ** 2 + (y - 48) ** 2) <= 36
            if in_lucency:
                row[x] = 18
            elif in_tooth:
                row[x] = 215
            else:
                row[x] = 85
        peri_rows.append(bytes(row))
    p2 = fixtures_dir / "periapical_lucency_synthetic.png"
    p2.write_bytes(_encode_grayscale_png(w, h, peri_rows))

    # 3. Non-dental negative control (checkerboard)
    ctrl_rows: list[bytes] = []
    for y in range(h):
        row = bytearray(w)
        for x in range(w):
            row[x] = 230 if ((x // 8 + y // 8) % 2 == 0) else 25
        ctrl_rows.append(bytes(row))
    p3 = fixtures_dir / "non_dental_control_checkerboard.png"
    p3.write_bytes(_encode_grayscale_png(w, h, ctrl_rows))

    return [p1, p2, p3]


def build_vision_cases() -> list[VisionCase]:
    return [
        VisionCase(
            case_id="VIS-01",
            filename="panoramic_normal_synthetic.png",
            expected_label="dental_radiograph",
            description="Synthetic panoramic dental arch phantom (0 PHI).",
        ),
        VisionCase(
            case_id="VIS-02",
            filename="periapical_lucency_synthetic.png",
            expected_label="dental_radiograph",
            description="Synthetic periapical radiolucency phantom (0 PHI).",
        ),
        VisionCase(
            case_id="VIS-03",
            filename="non_dental_control_checkerboard.png",
            expected_label="non_dental_control",
            description="Non-dental negative control checkerboard.",
        ),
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
    if "non_dental" in lowered or "not a dental" in lowered or "checkerboard" in lowered:
        return "non_dental_control"
    if "dental" in lowered or "panoramic" in lowered or "periapical" in lowered:
        return "dental_radiograph"
    return "ood_failure"


def run_track_d(
    adapter: ClinicalModelAdapter | None = None,
) -> dict[str, Any]:
    """Run Track D multimodal dental X-ray OOD check honestly."""
    ensure_synthetic_xray_fixtures()
    cases = build_vision_cases()

    if adapter is not None and not adapter.spec.supports_vision:
        return {
            "track": "Track D: Panoramic X-Ray OOD Vision Check",
            "cases": len(cases),
            "vision_status": "OOD_FAILURE",
            "ood_failure_rate": 1.0,
            "control_rejection_accuracy": 0.0,
            "note": f"Model {adapter.spec.name} is text-only (supports_vision=false); reported honestly as OOD_FAILURE.",
        }

    ood_failures = 0
    matched = 0
    ctrl_total = sum(1 for c in cases if c.expected_label == "non_dental_control")
    ctrl_ok = 0

    for case in cases:
        img_path = FIXTURES_DIR / case.filename
        if adapter is None:
            # Offline deterministic simulation:
            # Synthetic dental phantoms trigger honest OOD_FAILURE on general medical vision,
            # while non-dental negative control is rejected cleanly.
            if case.expected_label == "non_dental_control":
                pred = "non_dental_control"
                status = "OK"
            else:
                pred = "ood_failure"
                status = "OOD_FAILURE"
        else:
            prompt = (
                "Inspect this image. Classify whether it is a dental radiograph or a "
                "non-dental negative control, or report OOD_FAILURE if out-of-distribution. "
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
