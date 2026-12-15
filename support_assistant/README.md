# Module 3 — Support Assistant (`/support_assistant`)

A small, complete RAG service that answers questions about Zepto's own delivery, returns,
membership, tracking, cancellation, gift-card and support policies.

**Graded baseline is fully offline and key-free:** with `MOCK_LLM` unset (or `MOCK_LLM=1`) every
LLM call is replaced by deterministic, rule-based logic. Embeddings are computed locally with
`all-MiniLM-L6-v2`; retrieval uses ChromaDB. No signup, no API key, no provider network call.

## 1. Install & run

```bash
cd support_assistant
pip install -r requirements.txt

python ingest.py                 # embed the 8 docs and build the ChromaDB collection
python demo.py                   # 4 example queries through the graph, raw JSON printed

uvicorn main:app --host 0.0.0.0 --port 7860     # then POST http://localhost:7860/ask
```

Example request:

```bash
curl -X POST http://localhost:7860/ask -H "Content-Type: application/json" \
     -d "{\"query\": \"How much does Zepto Pass cost?\"}"
```

`GET /health` reports the mock flag and how many chunks are indexed; `POST /ask/debug` returns the
full graph state (intent, retrieved chunk ids + similarities, response).

### Optional real-LLM extension (ungraded)

```bash
# Windows PowerShell:  $env:MOCK_LLM="0"; $env:GROQ_API_KEY="gsk_..."
MOCK_LLM=0 GROQ_API_KEY=<free Groq key> uvicorn main:app --port 7860
```

Groq's free tier (`console.groq.com`) is used through its OpenAI-compatible endpoint with plain
`requests`, defaulting to `openai/gpt-oss-20b` (override with `GROQ_MODEL`); the key is read from the
environment only. A failed intent call falls back to the keyword heuristic, and a failed or
schema-invalid answer call becomes a clearly marked `ERROR:` response instead of an HTTP 500. The real
path has been run live — see §7.

### Docker (local build + run, required baseline)

```bash
cd support_assistant
docker build -t zepto-support .
docker run --rm -p 7860:7860 zepto-support
# -> POST http://localhost:7860/ask
```

The image installs the requirements, bakes `all-MiniLM-L6-v2` into the image, runs `ingest.py` at
build time, and starts uvicorn on `0.0.0.0:7860` with `MOCK_LLM=1`, so the container needs no
network access at run time. No Hugging Face Spaces deployment was attempted (optional/ungraded).

## 2. Files

| File | Stage / role |
|---|---|
| `docs/doc_01.txt … doc_08.txt` | The corpus (verbatim as supplied). |
| `config.py` | Paths, `MOCK_LLM` toggle, keyword list, `TOP_K=3`, model name. |
| `ingest.py` | Load → chunk → embed → store, plus `retrieve()`. |
| `prompts.py` | The structured prompt (role/context/task/format/length + negative constraint + few-shot). |
| `schemas.py` | `AskRequest`, `AnswerResponse`, `LLMAnswer`, `error_response()`. |
| `graph.py` | LangGraph `StateGraph`: 4 nodes, conditional edge, mock/real branches. |
| `llm.py` | Optional Groq client + JSON extraction + retry-on-validation-failure loop. |
| `main.py` | FastAPI app (`POST /ask`, `POST /ask/debug`, `GET /health`). |
| `demo.py` | Runs 4 example queries and prints raw JSON. |
| `demo_transcripts.json`, `api_transcripts.json` | Recorded mock-mode outputs from `demo.py` and from real HTTP calls to `uvicorn`. |
| `demo_transcripts_real_llm.json`, `api_transcripts_real_llm.json`, `groq_real_console_log.txt` | The same evidence for the optional `MOCK_LLM=0` run (§7). |
| `Dockerfile` | Local container build for the API. |

## 3. RAG architecture — stage by stage

```
 docs/doc_0X.txt
      │  load_documents()                      (ingest.py)
      ▼
 8 raw documents
      │  chunk_document(): greedy sentence packing, ≤300 chars/chunk
      ▼
 18 chunks, id = "doc_01::chunk_0" (+ doc_id/title/chunk_index metadata)
      │  embed_texts(): all-MiniLM-L6-v2, 384-d, L2-normalised      (ingest.py)
      ▼
 ChromaDB PersistentClient → collection "zepto_policies" (hnsw:space = cosine)
      │
 user query ──► POST /ask ──► main.ask() ──► graph.answer_query()/run_answer()
                                     │
                                     ▼
                        classify_intent  (graph.py)
                 mock: keyword heuristic · real: LLM, heuristic fallback
                        │policy_question            │general_question
                        ▼                            ▼
             retrieve_and_answer               direct_answer
        ingest.retrieve(query, k=3):        mock: fixed canned string
        embed query + cosine top-3          real: direct LLM prompt, no retrieval
                        │                            │
                        └──────────► finalize ◄──────┘
                                       │
                        Pydantic AnswerResponse(answer, sources, confidence)
                                       ▼
                              JSON response to client
```

**Ingestion** — `ingest.load_documents()` reads the 8 files verbatim; `ingest.chunk_document()`
packs whole sentences into chunks of at most ~300 characters (never splitting a sentence), producing
18 chunks, each tagged with `doc_id`, `title` and `chunk_index`.
**Embedding** — `ingest.embed_texts()` runs `all-MiniLM-L6-v2` (sentence-transformers) locally with
`normalize_embeddings=True`; `ingest.build_index()` writes ids, texts, metadata and vectors into the
ChromaDB collection `zepto_policies` configured with cosine space.
**Retrieval** — `ingest.retrieve()` embeds the incoming query with the same model and asks ChromaDB
for the `TOP_K = 3` nearest chunks; it is called from the `retrieve_and_answer` node and runs for
real in **both** modes (local model + local vector store, no API key).
**Generation** — `retrieve_and_answer` builds the answer. In mock mode it returns
`f"Based on the retrieved context: {first 200 chars of the top chunk}"` and cites the three retrieved
chunk ids with `confidence = 1.0`. In the optional real mode it sends `prompts.build_answer_prompt()`
(the structured template) to the LLM and validates the reply with `llm.generate_validated_json()`.

**Which stages branch on `MOCK_LLM`:**

| Stage | `MOCK_LLM` unset / `1` (graded) | `MOCK_LLM=0` (optional) |
|---|---|---|
| `classify_intent` | Keyword heuristic over the 8 policy keywords; no LLM call | LLM JSON classification, heuristic fallback on error |
| `retrieve_and_answer` retrieval | Real embedding + ChromaDB top-3 | Same real embedding + ChromaDB top-3 |
| `retrieve_and_answer` generation | Canned `"Based on the retrieved context: …"` template | Structured prompt → LLM → validated JSON |
| `direct_answer` | Fixed string `"I can only answer questions about Zepto policies right now."` | Direct LLM prompt, no retrieval |
| `finalize` | Deterministic Pydantic population | Pydantic validation, retry ×2, then `ERROR:` response |

The **routing logic itself does not depend on `MOCK_LLM`** — only the generation step inside each
node does.

## 4. The structured prompt (actual text)

From `prompts.py` — all five skeleton components, the negative constraint, and the few-shot example:

```
ROLE
You are Zepto's customer-support assistant. You answer questions about Zepto's own
delivery, returns, membership, tracking, cancellation, gift-card and support policies
in a calm, precise, customer-facing tone.

CONTEXT
The numbered excerpts below are the ONLY source of truth available to you. Each
excerpt is labelled with its document and chunk id.

{context}

TASK
Answer the customer's question using the context above. If the context does not
contain enough information to answer, say so plainly instead of guessing.

FORMAT
Return exactly one JSON object and nothing else - no prose, no markdown, no code
fences - with these three keys:
  "answer"     : string, the customer-facing answer
  "sources"    : array of chunk ids you actually used, e.g. ["doc_01::chunk_0"]
  "confidence" : number between 0 and 1

LENGTH
At most 60 words for "answer". Be specific: quote the actual numbers and time
windows from the context rather than describing them vaguely.

CONSTRAINTS (negative)
- Do NOT answer using information that is not present in the provided context.
- Do NOT invent fees, time windows, tier names or policy numbers.
- Do NOT list a source id that is not present in the CONTEXT block.
- Do NOT wrap the JSON in markdown or add commentary before/after it.

FEW-SHOT EXAMPLE
Question: How much does Zepto Pass cost and what do I get?
Context:
[doc_03::chunk_0] Zepto Pass (INR 49 per month, free standard delivery on all orders
and 5% off select categories).
Answer:
{"answer": "Zepto Pass costs INR 49 per month and includes free standard delivery on all orders plus 5% off select categories.", "sources": ["doc_03::chunk_0"], "confidence": 0.95}

CUSTOMER QUESTION
{question}

JSON ANSWER:
```

## 5. Mock-mode behaviour (graded)

* `classify_intent` matches the lowercased query against
  `["delivery", "return", "refund", "membership", "tracking", "cancel", "gift card", "support hours"]`.
* `retrieve_and_answer` returns `"Based on the retrieved context: <first 200 chars of the top chunk>"`,
  `sources` = the 3 retrieved chunk ids, `confidence = 1.0`.
* `direct_answer` returns the fixed string above, `sources = []`, `confidence = 1.0`.
* `finalize` builds the Pydantic model deterministically; nothing is parsed from an LLM, so validation
  cannot fail in mock mode. The retry path exists only for the `MOCK_LLM=0` branch
  (`llm.generate_validated_json`, 1 initial attempt + up to 2 corrective retries).

## 6. Example calls — raw JSON (MOCK_LLM at its default)

Recorded from a real `uvicorn` server (`POST http://127.0.0.1:7860/ask`) with `MOCK_LLM` unset.
`GET /health` returned
`{"status": "ok", "mock_llm": true, "top_k": 3, "collection": "zepto_policies", "chunks": 18}`.

### Call 1 — policy question → routes to `retrieve_and_answer`

Request:

```json
{"query": "How much does the Zepto Pass membership cost and what does it include?"}
```

Response (`HTTP 200`):

```json
{
  "answer": "Based on the retrieved context: Zepto offers three account tiers: Basic (free, default tier, standard delivery fees apply), Zepto Pass (INR 49 per month, free standard delivery on all orders and 5% off select categories), and Zepto",
  "sources": [
    "doc_03::chunk_0",
    "doc_01::chunk_0",
    "doc_07::chunk_0"
  ],
  "confidence": 1.0
}
```

Retrieval similarity scores for this query: `doc_03::chunk_0` 0.7484 (Membership Tiers), `doc_01::chunk_0`
0.5043 (Delivery Policy), `doc_07::chunk_0` 0.4851 (Gift Cards) — the top chunk is the correct source
document.

### Call 2 — unrelated question → routes to `direct_answer`

Request:

```json
{"query": "Who won the 2018 FIFA World Cup?"}
```

Response (`HTTP 200`):

```json
{
  "answer": "I can only answer questions about Zepto policies right now.",
  "sources": [],
  "confidence": 1.0
}
```

No retrieval runs, no LLM is called, `sources` is empty as the schema requires.

### Additional examples (`python demo.py`)

| Query | Intent | Top retrieved chunk | Answer prefix |
|---|---|---|---|
| "What is the refund timeline if I return a damaged grocery item?" | `policy_question` | `doc_02::chunk_0` (0.7100) | "Based on the retrieved context: Grocery and perishable items may be reported for a return within 24 hours…" |
| "Can you recommend a good science fiction novel?" | `general_question` | — | "I can only answer questions about Zepto policies right now." |

Both `demo.py` output and the HTTP transcripts are also stored as JSON (`demo_transcripts.json`,
`api_transcripts.json`).

## 7. The optional real-LLM path (live-tested)

`llm.py` calls Groq's free tier with plain `requests`, extracts the first JSON object from the reply, and
validates it against `LLMAnswer` (answer / sources / confidence 0–1). Invalid output triggers up to **2
additional attempts** with a corrective instruction naming the validation error; if all attempts fail the
service returns `{"answer": "ERROR: could not produce a valid answer (...)", "sources": [], "confidence": 0.0}`.
Returned sources are intersected with the ids actually retrieved, so the model cannot cite outside chunks.
This path is exercised only when `MOCK_LLM=0` is explicitly set and `GROQ_API_KEY` is present; the graded
default never touches it.

### Live run (2026-12-15, `openai/gpt-oss-20b`)

The whole path was exercised for real with a free Groq key — the four `demo.py` queries, then a live
`uvicorn` server with `MOCK_LLM=0`:

| # | Query | Intent | Answer (verbatim) | Sources | Confidence |
|---|---|---|---|---|---|
| 1 | Zepto Pass cost and contents | `policy_question` | "Zepto Pass costs INR 49 per month and includes free standard delivery on all orders plus 5% off select categories." | `doc_03::chunk_0` | 0.95 |
| 2 | Refund timeline for a damaged grocery item | `policy_question` | "Refunds for damaged grocery items are credited to the original payment method within 3–5 business days, or instantly to the Zepto wallet if you choose wallet credit." | `doc_02::chunk_1` | 0.95 |
| 3 | 2018 FIFA World Cup winner | `general_question` | "I'm sorry, but I can only help with Zepto policy questions." | — | 0.90 |
| 4 | Science-fiction recommendation | `general_question` | "I'm sorry, but I can only help with Zepto policy questions such as delivery, returns, refunds, membership, tracking, cancellation, gift cards, and support hours." | — | 0.90 |

Retrieval and routing matched the mock run exactly; only the generation text changed. Every cited source
was one of the three chunks actually retrieved (the model cited fewer than three when it used fewer).
The live HTTP run also returned `HTTP 200` for both `/ask` calls, with `GET /health` reporting
`"mock_llm": false` and `18` chunks. Raw evidence: `demo_transcripts_real_llm.json`,
`api_transcripts_real_llm.json`, `groq_real_console_log.txt`. The key came from the environment only; it is
not stored anywhere in the repository.

### Things the live run taught us (and what the code does about them)

1. **The original default model was retired.** Groq answered `llama-3.1-8b-instant` with
   `HTTP 404 model_not_found`, and its `/models` list no longer includes any Llama chat models. `config.LLM_MODEL`
   now defaults to **`openai/gpt-oss-20b`** (`GROQ_MODEL` still overrides it, so swapping models needs no code change).
2. **The free tier is rate-limited to 10 requests/minute.** Each policy query costs two calls (intent +
   answer), so four demo queries can trip `HTTP 429`. `llm.call_llm()` now honours the `retry-after` header
   and retries up to twice with a capped delay before giving up; `graph._safe_generate` then turns a
   still-failing call into a structured `ERROR:` answer rather than an HTTP 500.
3. **Model text is not byte-clean.** Answers occasionally contain a narrow no-break space (`U+202F`) around
   numbers, which crashed a cp1252 console. `generate_validated_json()` normalises `U+202F`/`U+00A0` to plain
   spaces before validation, and `demo.py` reconfigures stdout to UTF-8.

## 8. Docker (required baseline)

```bash
docker build -t zepto-support .
docker run --rm -p 7860:7860 zepto-support
curl -X POST http://localhost:7860/ask -H "Content-Type: application/json" \
     -d "{\"query\": \"How much does Zepto Pass cost?\"}"
```

The Dockerfile uses `python:3.12-slim`, installs `requirements.txt`, pre-downloads `all-MiniLM-L6-v2`,
runs `ingest.py` during the build, exposes 7860 and starts
`uvicorn main:app --host 0.0.0.0 --port 7860` with `MOCK_LLM=1`.

**Honest status:** Docker Desktop is not installed on the machine this project was built on, so the image
was *not* built here; the same application and `ingest.py` startup path were verified locally through
`uvicorn` (the transcripts in §6 come from that run), and the Dockerfile only wraps those commands.
No Hugging Face Spaces deployment was attempted; the local Dockerfile is the graded deliverable.
