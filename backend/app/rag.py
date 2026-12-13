from __future__ import annotations

import json
from pathlib import Path
from typing import Any


KNOWLEDGE_PATH = Path(__file__).resolve().parents[1] / "approved_hospital_knowledge.json"


def retrieve_approved_hospital_knowledge(query: str, language: str = "en", limit: int = 4) -> list[dict[str, Any]]:
    if not KNOWLEDGE_PATH.is_file():
        return []
    try:
        data = json.loads(KNOWLEDGE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    query_terms = {term.lower() for term in query.lower().replace("?", " ").split() if len(term) >= 3}
    ranked: list[tuple[int, dict[str, Any]]] = []
    for entry in data if isinstance(data, list) else []:
        if not isinstance(entry, dict):
            continue
        text = " ".join([
            str(entry.get("title", "")),
            str(entry.get("text_en", "")),
            str(entry.get("text_te", "")),
            " ".join(str(value) for value in entry.get("keywords", [])),
        ]).lower()
        score = sum(1 for term in query_terms if term in text)
        if score:
            ranked.append((score, entry))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "title": entry.get("title"),
            "text": entry.get("text_te") if language == "te" else entry.get("text_en"),
            "approved": bool(entry.get("approved", False)),
        }
        for _, entry in ranked[:limit]
        if entry.get("approved")
    ]
