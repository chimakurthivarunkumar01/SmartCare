"""Train transparent synthetic demonstration models.

Run from backend:
    python train_ml.py

This script creates a synthetic waiting-time dataset and serializes a
RandomForest model only. It does not use or infer clinical information.
"""
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from xgboost import XGBRegressor


MODEL_DIR = Path(__file__).resolve().parent / "models"
ARTIFACT = MODEL_DIR / "waiting_time_random_forest.joblib"


def main() -> None:
    rng = np.random.default_rng(42)
    people_ahead = rng.integers(0, 20, size=1200)
    consultation_minutes = rng.integers(8, 31, size=1200)
    waiting_minutes = (
        people_ahead * consultation_minutes
        + rng.normal(0, 12, size=1200)
    ).clip(min=0)

    features = np.column_stack([people_ahead, consultation_minutes])
    x_train, x_test, y_train, y_test = train_test_split(
        features,
        waiting_minutes,
        test_size=0.25,
        random_state=42,
    )
    model = RandomForestRegressor(n_estimators=120, random_state=42)
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)
    rmse = mean_squared_error(y_test, predictions) ** 0.5

    baseline = LinearRegression().fit(x_train, y_train)
    xgb = XGBRegressor(n_estimators=120, max_depth=4, learning_rate=0.08, random_state=42)
    xgb.fit(x_train, y_train)
    baseline_predictions = baseline.predict(x_test)
    xgb_predictions = xgb.predict(x_test)

    print("linear_mae=" + f"{mean_absolute_error(y_test, baseline_predictions):.3f}")
    print("random_forest_mae=" + f"{mean_absolute_error(y_test, predictions):.3f}")
    print("xgboost_mae=" + f"{mean_absolute_error(y_test, xgb_predictions):.3f}")

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, ARTIFACT)
    print(f"artifact={ARTIFACT}")
    print(f"mae={mean_absolute_error(y_test, predictions):.3f}")
    print(f"rmse={rmse:.3f}")
    print(f"r2={r2_score(y_test, predictions):.3f}")


if __name__ == "__main__":
    main()
