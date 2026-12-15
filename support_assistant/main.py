"""
FastAPI wrapper for the Zepto support assistant.

Run locally:
    uvicorn main:app --host 0.0.0.0 --port 7860
    (MOCK_LLM left at its default -> deterministic mock answers, no LLM network call)

Endpoints:
    GET  /health  -> mock flag + index status
    POST /ask     -> {"query": str} -> AnswerResponse(answer, sources, confidence)
    GET  /        -> tiny usage hint
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from config import MOCK_LLM, TOP_K
from graph import answer_query, run_answer
from ingest import ensure_index, index_status
from schemas import AnswerResponse, AskRequest


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_index()      # build the ChromaDB collection on first boot
    yield


app = FastAPI(
    title="Zepto Support Assistant",
    description=(
        "Grounded RAG service over Zepto's policy corpus. "
        "Runs fully offline in the default mock mode (MOCK_LLM=1)."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/")
def root() -> dict:
    return {
        "service": "Zepto Support Assistant",
        "docs": "/docs",
        "ask": "POST /ask with {\"query\": \"How much does Zepto Pass cost?\"}",
        "mock_llm": MOCK_LLM,
    }


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "mock_llm": MOCK_LLM, "top_k": TOP_K, **index_status()}


@app.post("/ask", response_model=AnswerResponse)
def ask(request: AskRequest) -> AnswerResponse:
    """Route, retrieve, generate and validate - returns the Pydantic response model."""
    return answer_query(request.query)


@app.post("/ask/debug", response_model=dict)
def ask_debug(request: AskRequest) -> dict:
    """Same call, but returns the whole graph state (intent, retrieved chunks, attempts)."""
    state = run_answer(request.query)
    return {
        "query": request.query,
        "intent": state.get("intent"),
        "retrieved": [
            {"chunk_id": chunk["chunk_id"], "title": chunk["title"], "similarity": chunk["similarity"]}
            for chunk in state.get("retrieved", [])
        ],
        "response": state.get("response"),
    }
