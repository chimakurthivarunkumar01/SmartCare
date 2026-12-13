from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any

import httpx

from app.config import settings


VALUE_PATTERN = re.compile(
    r"(?P<name>[A-Za-z][A-Za-z0-9 %()/_-]{1,60})"
    r"\s*(?:[:=]\s*|\s+)"
    r"(?P<value>-?\d+(?:\.\d+)?)"
    r"(?:\s*(?P<unit>%|g/dL|mg/dL|mg/L|mmol/L|µmol/L|IU/L|U/L|cells/µL|/µL|pg|fL|10\^6/µL|10\^3/µL))?",
    re.IGNORECASE,
)


def extract_structured_values(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for match in VALUE_PATTERN.finditer(text):
        name = re.sub(r"\s+", " ", match.group("name")).strip(" :-")
        if len(name) < 3:
            continue
        rows.append({
            "name": name,
            "value": float(match.group("value")),
            "unit": match.group("unit"),
            "reference_range": None,
            "uncertain": True,
        })
    return rows[:200]


def extract_image_text(path: Path) -> tuple[str, bool]:
    if not settings.ocr_api_url:
        return "OCR is not configured. No text was extracted from this image.", True

    headers = {"Content-Type": "application/json"}
    if settings.ocr_api_key:
        headers["Authorization"] = f"Bearer {settings.ocr_api_key}"

    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    payload = {
        "image_base64": encoded,
        "languages": ["eng"],
        "return_original_text": True,
    }
    try:
        response = httpx.post(settings.ocr_api_url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        data = response.json()
        text = data.get("text") or data.get("extracted_text")
        if not isinstance(text, str) or not text.strip():
            return "OCR returned no readable text.", True
        return text.strip(), bool(data.get("uncertain_extraction", False))
    except httpx.HTTPError:
        return "OCR service could not be reached. Human verification is required.", True
