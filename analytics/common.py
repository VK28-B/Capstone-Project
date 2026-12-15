"""
Shared helpers for the /analytics module.

`clean_titanic()` is the single definition of the cleaning rules used by
01_eda.ipynb. 02_modeling.ipynb imports the exact same function and applies it to
the committed `titanic.csv`, so both notebooks work on one identical cleaned dataset
without loading the raw data from the network a second time.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RAW_CSV = HERE / "titanic.csv"
CLEAN_CSV = HERE / "titanic_clean.csv"

# The six numeric columns the brief asks for - `adult_male` and `alone` are
# deliberately excluded: they are derived flags, not independent measurements.
CORR_COLS = ["survived", "pclass", "age", "sibsp", "parch", "fare"]

# Columns with a missing rate above this are not imputable -> drop the column.
DROP_COLUMN_THRESHOLD = 30.0
# Columns with a missing rate below this -> drop the affected rows.
DROP_ROW_THRESHOLD = 5.0


def missing_report(df: pd.DataFrame) -> pd.DataFrame:
    """Count and percentage of missing values for every column that has any."""
    report = pd.DataFrame(
        {
            "n_missing": df.isna().sum(),
            "pct_missing": df.isna().mean().mul(100).round(2),
        }
    )
    return report[report["n_missing"] > 0].sort_values("pct_missing", ascending=False)


def clean_titanic(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply the threshold rule documented in 01_eda.ipynb:

      * deck        77.22% missing  -> drop the column   (>30%: not imputable)
      * age         19.87% missing  -> median impute     (5-30% band)
      * embarked     0.22% missing  -> drop those rows   (<5%)
      * embark_town  0.22% missing  -> drop those rows   (<5%)
    """
    out = df.copy()
    out = out.drop(columns=["deck"])
    out = out.dropna(subset=["embarked", "embark_town"])
    out["age"] = out["age"].fillna(out["age"].median())
    out = out.reset_index(drop=True)
    return out


def iqr_outliers(series: pd.Series) -> tuple[float, float, int]:
    """Return (lower_bound, upper_bound, n_outliers) using the 1.5 x IQR rule."""
    q1, q3 = series.quantile([0.25, 0.75])
    iqr = q3 - q1
    lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    n_out = int(((series < lower) | (series > upper)).sum())
    return lower, upper, n_out


def top_correlations(corr: pd.DataFrame, k: int = 2) -> list[tuple[str, str, float]]:
    """Rank all off-diagonal pairs by |correlation| and return the top k."""
    cols = list(corr.columns)
    pairs = [
        (cols[i], cols[j], float(corr.iloc[i, j]))
        for i in range(len(cols))
        for j in range(i + 1, len(cols))
    ]
    pairs.sort(key=lambda item: abs(item[2]), reverse=True)
    return pairs[:k]
