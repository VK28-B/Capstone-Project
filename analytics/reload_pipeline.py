"""
Reload the saved COMPLETE pipeline (preprocessing + estimator) and run it end to end
on raw, unpreprocessed rows - no manual imputing, encoding or scaling.

Run:  python reload_pipeline.py
"""

from __future__ import annotations

from pathlib import Path

import joblib
import pandas as pd

from common import RAW_CSV, clean_titanic

MODEL_PATH = Path(__file__).resolve().parent / "models" / "best_pipeline.joblib"

# Raw, human-typed rows: no encoding, no scaling, and one deliberately missing age.
RAW_NEW_ROWS = pd.DataFrame(
    [
        {"pclass": 1, "sex": "female", "age": 29.0, "sibsp": 0, "parch": 0, "fare": 211.34, "embarked": "S"},
        {"pclass": 3, "sex": "male", "age": 22.0, "sibsp": 1, "parch": 0, "fare": 7.25, "embarked": "S"},
        {"pclass": 3, "sex": "female", "age": None, "sibsp": 0, "parch": 0, "fare": 8.05, "embarked": "Q"},
        {"pclass": 2, "sex": "male", "age": 45.0, "sibsp": 0, "parch": 2, "fare": 26.0, "embarked": "C"},
    ]
)


def main() -> None:
    pipeline = joblib.load(MODEL_PATH)
    print(f"loaded: {MODEL_PATH.name}")
    print("steps :", list(pipeline.named_steps))

    print("\nraw input (NaN age included on purpose):")
    print(RAW_NEW_ROWS.to_string(index=False))

    predictions = pipeline.predict(RAW_NEW_ROWS)
    probabilities = pipeline.predict_proba(RAW_NEW_ROWS)[:, 1]
    print("\npredictions:", ["survived" if p == 1 else "died" for p in predictions])
    print("P(survived):", [round(float(p), 4) for p in probabilities])

    # Same artifact scored over the committed offline dataset.
    frame = clean_titanic(pd.read_csv(RAW_CSV))
    features = ["pclass", "sex", "age", "sibsp", "parch", "fare", "embarked"]
    accuracy = pipeline.score(frame[features], frame["survived"])
    print(f"\naccuracy over analytics/titanic.csv ({len(frame)} rows): {accuracy:.4f}")


if __name__ == "__main__":
    main()
