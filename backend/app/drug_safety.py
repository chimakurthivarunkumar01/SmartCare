from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import settings


def load_drug_reference() -> dict[str, Any]:
    path = Path(settings.drug_reference_path)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[1] / path
    if not path.is_file():
        return {
            "source": "No curated reference loaded",
            "updated_at": None,
            "allergy_substances": [],
            "interactions": [],
            "duplicate_groups": [],
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Drug reference must be a JSON object")
        return data
    except (json.JSONDecodeError, OSError, ValueError):
        return {
            "source": "Invalid curated reference file",
            "updated_at": None,
            "allergy_substances": [],
            "interactions": [],
            "duplicate_groups": [],
        }


def check_prescription(
    medicine_names: list[str],
    patient_allergies: list[str] | None = None,
) -> dict[str, Any]:
    reference = load_drug_reference()
    normalized_medicines = [name.strip().lower() for name in medicine_names if name.strip()]
    normalized_allergies = [name.strip().lower() for name in (patient_allergies or []) if name.strip()]

    allergy_hits: list[str] = []
    for substance in reference.get("allergy_substances", []):
        substance_name = str(substance).strip().lower()
        if substance_name and substance_name in normalized_allergies:
            allergy_hits.append(substance_name)

    duplicate_hits: list[str] = []
    seen: set[str] = set()
    for medicine in normalized_medicines:
        if medicine in seen and medicine not in duplicate_hits:
            duplicate_hits.append(medicine)
        seen.add(medicine)

    interaction_hits: list[dict[str, str]] = []
    for pair in reference.get("interactions", []):
        if not isinstance(pair, dict):
            continue
        left = str(pair.get("medicine_a", "")).strip().lower()
        right = str(pair.get("medicine_b", "")).strip().lower()
        if left in normalized_medicines and right in normalized_medicines:
            interaction_hits.append({
                "medicine_a": left,
                "medicine_b": right,
                "severity": str(pair.get("severity", "unknown")),
                "evidence": str(pair.get("evidence", "")),
            })

    return {
        "source": reference.get("source"),
        "updated_at": reference.get("updated_at"),
        "allergy_hits": allergy_hits,
        "duplicate_medicines": duplicate_hits,
        "interaction_hits": interaction_hits,
        "professional_review_required": True,
        "notice": "This is a reference-assisted safety flag. A doctor or pharmacist must review before prescribing or dispensing.",
    }
