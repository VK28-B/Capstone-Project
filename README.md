# Zepto Data & AI Platform

One repository, three connected capabilities, built as a single capstone submission:

| Module | Folder | What it is | Marks |
|---|---|---|---|
| 1. Data pipeline | [`data_pipeline/`](data_pipeline/) | Scrape a live catalogue → clean → convert → normalized SQLite → SQL + pandas | 25 |
| 2. Analytics pipeline | [`analytics/`](analytics/) | Titanic profiling, cleaning, EDA story, classification + regression modelling, saved pipeline | 50 |
| 3. Support assistant | [`support_assistant/`](support_assistant/) | LangGraph + ChromaDB + FastAPI RAG service over Zepto's policy corpus | 25 |

The three modules are independent to run but tell one story: a pipeline that produces clean relational
data for analysts, an analytics pass that profiles and models a customer-style dataset end to end, and a
grounded GenAI service in front of the company's own policy documents.

---

## Repository layout

```
.
├── README.md                     <- this file (setup, run steps, design decisions)
├── .gitignore
├── data_pipeline/
│   ├── scrape_books.py           # scrape -> clean -> convert -> SQLite
│   ├── run_queries.py            # 7 SQL queries + pd.read_sql + pd.merge equivalence
│   ├── zepto_books.db            # generated SQLite warehouse (committed)
│   ├── outputs/                  # raw + clean CSVs, SQL results, pandas comparison,
│   │                             #   scrape + query console logs
│   ├── requirements.txt
│   └── README.md
├── analytics/
│   ├── 01_eda.ipynb              # load once, profile, clean, EDA story
│   ├── 02_modeling.ipynb         # split, preprocessing, 3 classifiers, tuning, regression
│   ├── common.py                 # shared cleaning + helpers (one definition, used by both notebooks)
│   ├── reload_pipeline.py        # reload the saved joblib pipeline on raw input
│   ├── titanic.csv               # the one committed offline fallback (raw load)
│   ├── titanic_clean.csv         # cleaned 889 x 14 snapshot
│   ├── model_comparison.csv      # classification + regression metrics table
│   ├── models/best_pipeline.joblib
│   ├── figures/*.png             # supporting chart artifacts (optional)
│   ├── requirements.txt
│   └── README.md
└── support_assistant/
    ├── docs/doc_01.txt … doc_08.txt   # the supplied corpus, verbatim
    ├── config.py                 # paths, MOCK_LLM toggle, keywords, TOP_K
    ├── ingest.py                 # load -> chunk -> embed -> ChromaDB, retrieve()
    ├── prompts.py                # structured prompt (role/context/task/format/length + few-shot)
    ├── schemas.py                # Pydantic AskRequest / AnswerResponse / LLMAnswer
    ├── graph.py                  # LangGraph StateGraph (4 nodes + conditional edge)
    ├── llm.py                    # optional Groq client + validation retry loop
    ├── main.py                   # FastAPI app (POST /ask, /ask/debug, GET /health)
    ├── demo.py                   # runs example queries, prints raw JSON
    ├── demo_transcripts.json     # recorded demo.py output
    ├── api_transcripts.json      # recorded live POST /ask transcripts
    ├── demo_transcripts_real_llm.json  # optional MOCK_LLM=0 run (§7)
    ├── api_transcripts_real_llm.json
    ├── groq_real_console_log.txt
    ├── demo_console_log.txt      # console transcript of demo.py
    ├── Dockerfile
    ├── requirements.txt
    └── README.md
```

## Setup

**One `requirements.txt` per module** (not one consolidated file) — each module has a genuinely
different dependency set, and this keeps each one installable on its own. Python 3.10+ is assumed;
everything was executed here on Python 3.13.

```bash
# Module 1
cd data_pipeline && pip install -r requirements.txt

# Module 2
cd analytics && pip install -r requirements.txt

# Module 3
cd support_assistant && pip install -r requirements.txt
```

## How to run each module end to end

### Module 1 — data pipeline

```bash
cd data_pipeline
python scrape_books.py     # ~30-60s: 143 books from 5 categories -> zepto_books.db
python run_queries.py      # executes the 7 SQL queries, prints results, writes outputs/*.md
```

* Fixed conversion rate used for `price_inr`: **1 GBP = 105.50 INR** (a project-defined constant,
  not a live market rate; no API, no date reference).
* Results: see [`data_pipeline/outputs/sql_query_results.md`](data_pipeline/outputs/sql_query_results.md)
  and [`data_pipeline/outputs/pandas_readsql_and_merge.md`](data_pipeline/outputs/pandas_readsql_and_merge.md).

### Module 2 — analytics

```bash
cd analytics
jupyter nbconvert --to notebook --execute --inplace 01_eda.ipynb      # or open it in Jupyter
jupyter nbconvert --to notebook --execute --inplace 02_modeling.ipynb
python reload_pipeline.py                                             # proves the joblib artifact loads
```

`01_eda.ipynb` calls `sns.load_dataset("titanic")` exactly once, writes `titanic.csv` immediately, and
then profiles / cleans / plots. `02_modeling.ipynb` reads that committed CSV, re-applies the identical
`common.clean_titanic()` and asserts it matches `titanic_clean.csv`, then models it. All interpretations
live in the notebook Markdown and in [`analytics/README.md`](analytics/README.md).

### Module 3 — support assistant

```bash
cd support_assistant
python ingest.py                                     # embed 8 docs -> ChromaDB
python demo.py                                       # 4 example queries, raw JSON
uvicorn main:app --host 0.0.0.0 --port 7860          # POST http://localhost:7860/ask
```

`MOCK_LLM` is unset/`1` by default → fully deterministic, offline, no API key. The optional `MOCK_LLM=0`
Groq path was also run live with a free key and its answers recorded (module README §7). Docker:
`docker build -t zepto-support . && docker run -p 7860:7860 zepto-support`. Architecture, prompt text
and example transcripts: [`support_assistant/README.md`](support_assistant/README.md).

## Design decisions (short version)

**Module 1 — data pipeline.** Five categories (Fiction, Mystery, Classics, Travel, Science Fiction) are
scraped page by page via the site's own pagination, yielding 143 books (> 60 required). Cleaning is
defensive rather than optimistic: price parse failures are median-imputed, while unparseable
rating/availability/title cause the row to be dropped (imputing them would fabricate data). The store is
a two-table `categories` → `books` schema with `NOT NULL`/`CHECK` constraints and foreign keys enabled,
so invalid rows cannot be inserted. Verification is part of the pipeline: `PRAGMA integrity_check` and
`PRAGMA foreign_key_check` run after loading, and the SQL JOIN is independently reproduced with
`pd.merge` and asserted equal with `pd.testing.assert_frame_equal`. No live-FX lookup is used — the
fixed rate is the graded, keyless baseline.

**Module 2 — analytics.** One load, one cleaning definition (`common.clean_titanic`), shared by both
notebooks so the EDA and the models cannot drift apart. Missing values follow the percentage rule
(77.22% `deck` → drop column; 19.87% `age` → median impute; 0.22% `embarked`/`embark_town` → drop rows).
The split happens before any preprocessing, and every imputer/encoder/scaler lives inside a
`ColumnTransformer` wrapped in a `Pipeline`, so it is structurally impossible to fit on test data.
Three classifiers plus a tuned Random Forest are compared on the same split; the saved artifact is the
**complete** pipeline (preprocessing + estimator), verified by reloading it and predicting on raw rows.

**Module 3 — support assistant.** The graded baseline is deliberately deterministic: retrieval is real
(local `all-MiniLM-L6-v2` + ChromaDB cosine search), while generation is a rule-based mock unless
`MOCK_LLM=0`. The graph has four nodes so that schema enforcement is also a node (`finalize`), and the
conditional edge mirrors a real intent router. Prompts are structured (role/context/task/format/length)
with an explicit negative constraint and a few-shot example, used by the optional real-LLM branch,
which additionally retries schema-invalid answers twice before returning a clearly marked `ERROR:`
response.

## Git workflow

The repository is expected to show the standard feature-branch workflow in its history: create a
feature branch from `main` (e.g. `git switch -c feature/data-pipeline`), commit to it at least twice,
then merge it back into `main` (`git merge --no-ff feature/data-pipeline`) so the merge commit is
visible in `git log --graph --all --oneline`. The work spans all three module folders.

## Environment used

Python 3.13.11 on Windows, with: pandas 3.0.3, seaborn 0.13.2, scikit-learn 1.8.0, imbalanced-learn
0.14.2, joblib 1.5.3, sentence-transformers 6.3.0, chromadb 1.5.9, langgraph 1.3.3, fastapi 0.168.1,
uvicorn 0.47.0, pydantic 2.12.5. `requirements.txt` files use lower bounds rather than exact pins so the
project installs cleanly on other machines.

## What is *not* included

No paid services and no cloud deployment; no API key is required for any graded path. Optional extensions
are documented where relevant: the real Groq LLM path was exercised once with a free key supplied through
the environment (module 3 README §7) but is not part of the default run. Live FX lookup and Hugging Face
Spaces were intentionally left out.
