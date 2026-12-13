"""Modular synthetic/demo machine-learning helpers.

These helpers provide transparent fallbacks when a trained artifact is absent.
They must never be used as a clinical decision or emergency-priority system.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from typing import Any
import joblib
import numpy as np


@dataclass(frozen=True)
class PredictionResult:
    prediction: Any
    synthetic_demo: bool
    model_available: bool
    warning: str


def predict_waiting_time(features: dict[str, Any]) -> PredictionResult:
    people_ahead = max(int(features.get("people_ahead", 0)), 0)
    consultation_minutes = max(int(features.get("average_consultation_minutes", 20)), 1)
    artifact = Path(__file__).resolve().parents[1] / "models" / "waiting_time_random_forest.joblib"
    if artifact.is_file():
        try:
            model = joblib.load(artifact)
            value = float(model.predict(np.array([[people_ahead, consultation_minutes]], dtype=float))[0])
            return PredictionResult(
                prediction=round(max(value, 0), 1),
                synthetic_demo=True,
                model_available=True,
                warning="Experimental synthetic model estimate. It is not a guaranteed waiting time.",
            )
        except Exception:
            pass
    return PredictionResult(
        prediction=people_ahead * consultation_minutes,
        synthetic_demo=True,
        model_available=False,
        warning="Rule-based synthetic estimate only. It is not a guaranteed waiting time.",
    )


def forecast_counts(current: int, daily_change: int, horizon_days: int) -> list[dict[str, Any]]:
    horizon_days = min(max(horizon_days, 1), 90)
    forecast = []
    for offset in range(1, horizon_days + 1):
        forecast.append({
            "day": offset,
            "predicted": max(round(current + daily_change * offset), 0),
        })
    return forecast


def predict_bed_demand(features: dict[str, Any]) -> PredictionResult:
    occupied = max(int(features.get("occupied_beds", 0)), 0)
    expected_admissions = max(int(features.get("incoming_admissions", 0)), 0)
    expected_discharges = max(int(features.get("expected_discharges", 0)), 0)
    return PredictionResult(
        prediction=max(occupied + expected_admissions - expected_discharges, 0),
        synthetic_demo=True,
        model_available=False,
        warning="Synthetic operational estimate. Administrators must make staffing decisions.",
    )


def predict_no_show(features: dict[str, Any]) -> PredictionResult:
    probability = min(max(float(features.get("no_show_probability", 0.5)), 0.0), 1.0)
    return PredictionResult(
        prediction=round(probability, 3),
        synthetic_demo=True,
        model_available=False,
        warning="Synthetic probability only. Do not use it to deny or change patient care.",
    )


def predict_complaint_priority(features: dict[str, Any]) -> PredictionResult:
    text = str(features.get("text", "")).lower()
    high_risk_words = ("unsafe", "angry", "terrible", "unacceptable", "injury")
    priority = "high" if any(word in text for word in high_risk_words) else "normal"
    return PredictionResult(
        prediction=priority,
        synthetic_demo=True,
        model_available=False,
        warning="Rule-based NLP fallback. It suggests review priority but never dismisses a complaint.",
    )


def predict(model_name: str, features: dict[str, Any]) -> PredictionResult:
    predictors = {
        "waiting_time_minutes": predict_waiting_time,
        "bed_demand": predict_bed_demand,
        "appointment_no_show": predict_no_show,
        "complaint_priority": predict_complaint_priority,
    }
    predictor = predictors.get(model_name)
    if predictor:
        return predictor(features)
    return PredictionResult(
        prediction="No trained model available",
        synthetic_demo=True,
        model_available=False,
        warning="No demonstration or trained model exists for this request.",
    )
