# Module 2 — Analytics Pipeline (`/analytics`)

Zepto's analyst-to-data-scientist pass over one dataset: profile it, clean it defensibly, tell a visual
story, then build and evaluate a full modelling pipeline on the same cleaned data.

**Structure:** `01_eda.ipynb` (load once → profile → clean → EDA) → committed `titanic.csv` →
`02_modeling.ipynb` (split → preprocessing → classifiers → tuning → regression → saved pipeline).

---

## 1. Install & run

```bash
cd analytics
pip install -r requirements.txt

# either open the notebooks in Jupyter, or execute them headless:
jupyter nbconvert --to notebook --execute --inplace 01_eda.ipynb
jupyter nbconvert --to notebook --execute --inplace 02_modeling.ipynb

python reload_pipeline.py     # reloads models/best_pipeline.joblib on raw input
```

The first run of `01_eda.ipynb` downloads the Titanic dataset via `sns.load_dataset("titanic")` (needs
internet once, then cached). The dataset is then written to `titanic.csv` **immediately** and that file
is committed, so the module can be graded offline with `pd.read_csv("titanic.csv")`.

**The raw dataset is loaded exactly once.** `01_eda.ipynb` is the only place that calls
`sns.load_dataset`; `02_modeling.ipynb` reads `titanic.csv` from disk and re-applies the shared
`common.clean_titanic()` function, then asserts with `pd.testing.assert_frame_equal` that the result
equals `titanic_clean.csv` written by notebook 1 — so both notebooks provably work on identical data.

### Artifacts

| Path | What it is |
|---|---|
| `titanic.csv` | The raw load, committed as the offline fallback. |
| `titanic_clean.csv` | Cleaned 889 × 14 snapshot. |
| `model_comparison.csv` | Classification metrics and regression metrics as separate column groups. |
| `models/best_pipeline.joblib` | The **complete** fitted pipeline (preprocessing + estimator). |
| `figures/*.png` | 12 supporting chart images (interpretations are in the notebook Markdown). |
| `reload_pipeline.py` | Standalone proof that the artifact predicts on raw rows. |

---

## Part A — profiling, cleaning, the data story (notebook 1)

### Missing values (measured before any handling)

| Column | Missing | % | Band | Decision |
|---|---|---|---|---|
| `deck` | 688 / 891 | **77.22%** | > 30% | **Drop the column** — imputing three quarters of a column would invent deck assignments; encoding "missing" as a category would produce a near-constant flag with no signal, and its absence is not random (it tracks class). |
| `age` | 177 / 891 | **19.87%** | 5–30% | **Median impute** — inside the imputation band; age is right-skewed with 65 IQR outliers, so the median is the robust centre. |
| `embarked` | 2 / 891 | **0.22%** | < 5% | **Drop those rows** — losing 2 rows beats inventing a port. |
| `embark_town` | 2 / 891 | **0.22%** | < 5% | **Drop those rows** — same two rows (`embark_town` duplicates `embarked`). |

Result: **891 × 15 → 889 × 14, zero missing cells.**

### Univariate: age and fare

| | Q1 | Q3 | IQR | fences | outliers |
|---|---|---|---|---|---|
| `age` | 22.0 | 35.0 | 13.0 | [2.5, 54.5] | **65 (7.31%)** |
| `fare` | 7.896 | 31.0 | 23.104 | [−26.761, 65.656] | **114 (12.82%)** |

`fare` outliers are all in the upper tail (the lower fence is negative and no fare is negative).
Age outliers are elderly passengers plus infants — plausible people, kept.

**Fare distribution:** mean **32.097**, median **14.454**, mode **8.050** (43 passengers), skewness
**+4.801**. Since `mean > median > mode`, the distribution is **right-skewed**: most passengers paid
modest fares while a small group of expensive first-class tickets dragged the mean far above the median.

### Bivariate survival rates (boolean masking)

| Split | Survival | n |
|---|---|---|
| female | **74.04%** | 312 |
| male | **18.89%** | 577 |
| pclass 1 | **62.62%** | 214 |
| pclass 2 | **47.28%** | 184 |
| pclass 3 | **24.24%** | 491 |
| female & pclass 1 | **96.74%** | 92 |
| female & pclass 2 | **92.11%** | 76 |
| female & pclass 3 | **50.00%** | 144 |
| male & pclass 1 | **36.89%** | 122 |
| male & pclass 2 | **15.74%** | 108 |
| male & pclass 3 | **13.54%** | 347 |
| female **OR** pclass 1 | 63.59% | 434 |

### Correlation matrix (exactly six columns) and the two strongest pairs

Computed on `survived, pclass, age, sibsp, parch, fare` only — `adult_male` and `alone` are excluded as
derived/redundant flags. All 15 off-diagonal pairs are ranked by `|r|`:

1. **`pclass` ↔ `fare`, r = −0.5482** — the strongest pair. Higher class numbers (3rd class) mean cheaper
   tickets, so the negative sign is expected; both columns measure the same underlying construct,
   wealth, which is why their collinearity is flagged for modelling.
2. **`sibsp` ↔ `parch`, r = +0.4145** — passengers travelling with siblings/spouses also tended to travel
   with parents/children; both measure "family aboard", so no extra family-size feature was needed.
3. (next in line: `pclass` ↔ `age`, −0.3365 — first-class passengers were older.)

### Five multivariate charts (each with interpretation in the notebook)

1. **Survival by class × sex** — female bars 0.97 / 0.92 / 0.50 vs male 0.37 / 0.16 / 0.14; the sharpest
   drop is women moving from 2nd to 3rd class. Sex sets the ceiling, class decides whether you reach it.
2. **Age by survival and sex (box + density)** — survivors averaged 28.2 years vs 30.0; children 0–12
   survived at 58.0% vs 35.3% for 18–35-year-olds and 19.0% for over-60s.
3. **Fare vs age coloured by survival** — 67.5% survival above the fare fence (n = 114) vs 33.9% below it.
4. **Family size + fare by class and outcome** — 30.1% for solo travellers, 72.4% at family size 4, 0% at
   sizes 8 and 11; within 1st class, survivors' median fare (77.34) far exceeds non-survivors' (44.75).
5. **Pair plot of numeric features by survival** — separation is clearest on `pclass` and `fare`; age,
   sibsp and parch clouds overlap heavily.

### Standardisation sanity check

`z = (x − mean) / std` applied to `age` and `fare` on the full cleaned frame: both come out with mean
**0.0** and population std **1.0** (deviations ~1e-16), while the KDE shapes are unchanged. This is an
EDA-stage check only — the modelling pipeline fits its own `StandardScaler` on the training split.

---

## Part B — predictive modelling (notebook 2)

### Split before preprocessing (stratified)

889 rows → **711 train / 178 test**, stratified on `survived`:

| | n | survived rate | died rate |
|---|---|---|---|
| train | 711 | 38.26% | 61.74% |
| test | 178 | 38.20% | 61.80% |

**Why stratification matters here:** the target is imbalanced at roughly 38/62. With only 178 test rows,
an unstratified draw could easily land at 45/55 or 33/67, so accuracy, recall and AUC would depend on
the luck of the split and models would not be comparable. Stratifying preserves the population ratio in
both halves, making the comparison table meaningful.

### Preprocessing — fitted on train only

`ColumnTransformer` (numeric: median impute → `StandardScaler`; categorical: most-frequent impute →
`OneHotEncoder(handle_unknown="ignore")`) wrapped **inside** each `Pipeline`, so `fit()` only ever sees
`X_train` and the test set is only ever transformed. Proof printed in the notebook: the imputer's learned
statistics (`pclass 3.0, age 28.0, sibsp 0.0, parch 0.0, fare 14.4`) equal the **train** medians exactly;
the encoded matrix is 10 columns (`pclass, age, sibsp, parch, fare, sex_female, sex_male,
embarked_C, embarked_Q, embarked_S`).

### Three classifiers on the identical split

| classifier | accuracy | precision | recall | F1 | ROC-AUC |
|---|---|---|---|---|---|
| Logistic Regression | 0.8090 | 0.7833 | 0.6912 | **0.7344** | **0.8610** |
| Decision Tree (max_depth=4) | 0.8090 | **0.8148** | 0.6471 | 0.7213 | 0.8560 |
| Random Forest (300 trees) | 0.8034 | 0.7619 | **0.7059** | 0.7328 | 0.8237 |
| Random Forest (tuned) | 0.8090 | 0.8036 | 0.6618 | 0.7258 | 0.8366 |

Confusion matrices (TN/FP/FN/TP, test set): LR `[[97, 13], [21, 47]]`, DT `[[100, 10], [24, 44]]`,
RF `[[95, 15], [20, 48]]`, tuned RF `[[99, 11], [23, 45]]`.

**Decision tree** rendered with `plot_tree` using the pipeline's own `get_feature_names_out()` and
`class_names=["died", "survived"]` (`figures/11_decision_tree.png`). Its first split is the one-hot
`sex_female` indicator, which carries **61.2%** of total importance; then `pclass` 18.4%, `fare` 8.1%,
`age` 7.9% — the EDA conclusion reproduced by the model.

### Imbalance handling (Logistic Regression held fixed)

| variant | precision | recall | F1 | accuracy | AUC |
|---|---|---|---|---|---|
| baseline | **0.7833** | 0.6912 | 0.7344 | 0.8090 | 0.8610 |
| `class_weight='balanced'` | 0.7183 | **0.7500** | 0.7338 | 0.7921 | 0.8612 |
| SMOTE (training fold only) | 0.7353 | 0.7353 | **0.7353** | 0.7978 | **0.8667** |

SMOTE was applied inside an `imblearn` pipeline **after** preprocessing, so it resampled only the
training fold (711 → 878 rows, 439/439); the test set stayed at 178 rows with a 38.20% survival rate.

**Conclusion.** The three variants are effectively tied on F1 (0.7338–0.7353) and AUC; nothing meaningfully
beats the untouched baseline. That is expected: the imbalance is moderate (38/62) and sex/pclass already
separate the classes strongly, so resampling mostly trades precision for recall. `class_weight='balanced'`
is the best choice *if* missing a survivor costs more than a false alarm (recall 0.7500 vs 0.6912, F1
essentially unchanged); otherwise the baseline is preferable for its precision and simplicity.

### GridSearchCV on the Random Forest (+ OOB)

* grid: `n_estimators ∈ {200, 400}`, `max_depth ∈ {None, 8, 14}`, `max_features ∈ {sqrt, log2}`,
  5-fold `StratifiedKFold`, scored on F1 — 12 fits × 5 folds.
* **best parameters: `n_estimators=400, max_depth=8, max_features='sqrt'`**
* **best cross-validated F1: 0.7656**
* **OOB score: 0.8242** — `oob_score=True` was passed to the constructor, so `oob_score_` is populated;
  the out-of-bag estimate (0.8242) agrees with the CV score (0.7656) and sits near the test accuracy
  (0.8090), evidence the search is not overfitting the folds.

### Regression side-task — predicting `fare`

Features `pclass, sex, age, sibsp, parch, embarked` (fare excluded), same split/preprocessing pattern,
`LinearRegression`, evaluated on 178 test rows with p = 9 encoded predictors:

| MAE | RMSE | R² | Adjusted R² |
|---|---|---|---|
| 21.1386 | 41.7465 | 0.3468 | 0.3118 |

**Heteroscedasticity: yes.** The residual plot (`figures/12_regression_residuals.png`) fans out — residual
standard deviation rises from **10.34** in the lowest fitted quartile to **78.07** in the highest
(residuals from −53 to +433), and `corr(|residual|, fitted) = 0.334`. Constant variance is violated, so
OLS standard errors for expensive tickets are unreliable; a log-transformed `fare` or a Gamma GLM would
be the correct next step.

### Model comparison table

Classification metrics and regression metrics are on **different scales** and are kept as two separate
groups (same as `analytics/model_comparison.csv`):

**Group 1 — classification** (identical 178-row test set):

| model | accuracy | precision | recall | F1 | ROC-AUC |
|---|---|---|---|---|---|
| Logistic Regression | 0.8090 | 0.7833 | 0.6912 | 0.7344 | 0.8610 |
| Decision Tree | 0.8090 | 0.8148 | 0.6471 | 0.7213 | 0.8560 |
| Random Forest | 0.8034 | 0.7619 | 0.7059 | 0.7328 | 0.8237 |
| Random Forest (tuned) | 0.8090 | 0.8036 | 0.6618 | 0.7258 | 0.8366 |

**Group 2 — regression** (not comparable with Group 1):

| model | MAE | RMSE | R² | Adjusted R² |
|---|---|---|---|---|
| Linear Regression (`fare`) | 21.1386 | 41.7465 | 0.3468 | 0.3118 |

### Final recommendation

I would deploy the **Logistic Regression** pipeline. It has the best F1 (0.7344) and the best ROC-AUC
(0.8610) of all four classifiers, joint-highest accuracy (0.8090), and its coefficients are the easiest to
explain to a support or operations team. The tuned Random Forest matches its accuracy but offers nothing
more — lower F1 (0.7258) and lower AUC (0.8366) for a much less interpretable model. The Decision Tree's
higher precision (0.8148) is only attractive if false alarms are expensive, since its recall of 0.6471
misses roughly a third of survivors. If the business would rather not miss survivors, switching the same
Logistic Regression to `class_weight='balanced'` raises recall to 0.7500 at a small F1 cost (0.7338), and
that is the single change I would consider before deployment.

### Saved artifact (complete pipeline)

`models/best_pipeline.joblib` is the selected model saved with `joblib.dump(full_pipeline, ...)` — a
**`sklearn.pipeline.Pipeline` containing both `prep` (ColumnTransformer) and `clf`**, not a bare estimator.
`reload_pipeline.py` reloads it and feeds raw, unpreprocessed rows straight in (one row has a missing
`age`, which the fitted imputer handles), producing for example:

```text
raw input (NaN age included on purpose):
 pclass    sex  age  sibsp  parch   fare embarked
      1 female 29.0      0      0 211.34        S
      3   male 22.0      1      0   7.25        S
      3 female  NaN      0      0   8.05        Q
      2   male 45.0      0      2  26.00        C

predictions: ['survived', 'died', 'survived', 'died']
P(survived): [0.9484, 0.0947, 0.7316, 0.1623]

accuracy over analytics/titanic.csv (889 rows): 0.7975
```

The notebook additionally proves the round-trip internally: reloaded predictions and probabilities are
identical to the in-memory pipeline (`np.array_equal` / `np.allclose` both True).

## Files produced

| Path | Contents |
|---|---|
| `01_eda.ipynb`, `02_modeling.ipynb` | Executed notebooks with all outputs and markdown interpretations |
| `titanic.csv` | Raw load (offline fallback, 891 × 15) |
| `titanic_clean.csv` | Cleaned snapshot (889 × 14) |
| `model_comparison.csv` | The two metric groups in one table |
| `models/best_pipeline.joblib` | Complete fitted pipeline (preprocessing + estimator) |
| `figures/*.png` | 12 supporting charts |
| `reload_pipeline.py` | Standalone reload/raw-input check |
