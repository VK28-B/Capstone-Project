"""
LangGraph orchestration for the Zepto support assistant.

    START -> classify_intent --(policy_question)--> retrieve_and_answer -> finalize -> END
                             +--(general_question)-> direct_answer      -> finalize -> END

* classify_intent    : keyword heuristic in mock mode, optional LLM call when MOCK_LLM=0
* retrieve_and_answer: always embeds + queries ChromaDB; the answer text is mocked in
                       mock mode and LLM-generated in the optional real mode
* direct_answer      : fixed canned string in mock mode, optional LLM call when MOCK_LLM=0
* finalize           : enforces the Pydantic AnswerResponse schema
"""

from __future__ import annotations

import json
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from config import DIRECT_ANSWER_TEXT, MOCK_LLM, POLICY_KEYWORDS, TOP_K
from ingest import retrieve
from llm import extract_json, generate_validated_json, call_llm
from prompts import build_answer_prompt, build_classify_prompt, build_direct_prompt
from schemas import AnswerResponse, error_response

SNIPPET_CHARS = 200


def _safe_generate(prompt: str, allowed_sources: list[str] | None = None):
    """Never let a hard LLM failure (429 after retries, network error) crash the request."""
    try:
        return generate_validated_json(prompt, allowed_sources=allowed_sources)
    except Exception as exc:
        return None, [], f"LLM call failed: {str(exc)[:200]}"


class GraphState(TypedDict, total=False):
    """Shared state passed between nodes."""

    query: str
    intent: str
    retrieved: list[dict]
    answer: str
    sources: list[str]
    confidence: float
    attempts: list[dict]      # real-LLM validation attempts (empty in mock mode)
    response: dict            # final AnswerResponse.model_dump()


# --------------------------------------------------------------------------- #
# Node 1 - classify_intent
# --------------------------------------------------------------------------- #
def keyword_intent(query: str) -> str:
    """The graded, deterministic heuristic."""
    lowered = query.lower()
    if any(keyword in lowered for keyword in POLICY_KEYWORDS):
        return "policy_question"
    return "general_question"


def classify_intent(state: GraphState) -> GraphState:
    query = state["query"]

    if MOCK_LLM:
        # No LLM call in mock mode - pure keyword routing.
        return {"intent": keyword_intent(query)}

    # Optional MOCK_LLM=0 branch: ask the LLM, fall back to the heuristic on any error.
    try:
        raw = call_llm(build_classify_prompt(query))
        intent = json.loads(extract_json(raw)).get("intent")
        if intent not in {"policy_question", "general_question"}:
            raise ValueError(f"unexpected intent {intent!r}")
        return {"intent": intent}
    except Exception as exc:  # network/parse failure must not break the route
        return {"intent": keyword_intent(query), "attempts": [{"intent_fallback": str(exc)[:200]}]}


# --------------------------------------------------------------------------- #
# Node 2 - retrieve_and_answer
# --------------------------------------------------------------------------- #
def retrieve_and_answer(state: GraphState) -> GraphState:
    query = state["query"]
    retrieved = retrieve(query, k=TOP_K)          # real retrieval in BOTH modes

    if MOCK_LLM:
        top_chunk = retrieved[0]
        snippet = top_chunk["text"][:SNIPPET_CHARS].strip()
        return {
            "retrieved": retrieved,
            "answer": f"Based on the retrieved context: {snippet}",
            "sources": [chunk["chunk_id"] for chunk in retrieved],
            "confidence": 1.0,
            "attempts": [],
        }

    allowed = [chunk["chunk_id"] for chunk in retrieved]
    payload, attempts, last_error = _safe_generate(
        build_answer_prompt(query, retrieved), allowed_sources=allowed
    )
    if payload is None:
        return {
            "retrieved": retrieved,
            "answer": error_response(f"schema validation failed after retries: {last_error}").answer,
            "sources": [],
            "confidence": 0.0,
            "attempts": attempts,
        }
    return {
        "retrieved": retrieved,
        "answer": payload.answer,
        "sources": payload.sources,
        "confidence": payload.confidence,
        "attempts": attempts,
    }


# --------------------------------------------------------------------------- #
# Node 3 - direct_answer
# --------------------------------------------------------------------------- #
def direct_answer(state: GraphState) -> GraphState:
    if MOCK_LLM:
        return {
            "retrieved": [],
            "answer": DIRECT_ANSWER_TEXT,
            "sources": [],
            "confidence": 1.0,
            "attempts": [],
        }

    payload, attempts, last_error = _safe_generate(build_direct_prompt(state["query"]))
    if payload is None:
        return {
            "retrieved": [],
            "answer": error_response(f"schema validation failed after retries: {last_error}").answer,
            "sources": [],
            "confidence": 0.0,
            "attempts": attempts,
        }
    return {
        "retrieved": [],
        "answer": payload.answer,
        "sources": [],
        "confidence": payload.confidence,
        "attempts": attempts,
    }


# --------------------------------------------------------------------------- #
# Node 4 - finalize (schema enforcement)
# --------------------------------------------------------------------------- #
def finalize(state: GraphState) -> GraphState:
    try:
        response = AnswerResponse(
            answer=state.get("answer", ""),
            sources=state.get("sources", []),
            confidence=state.get("confidence", 0.0),
        )
    except ValidationError as exc:
        response = error_response(f"final schema validation failed: {exc.errors()[0]['msg']}")
    return {"response": response.model_dump()}


# --------------------------------------------------------------------------- #
# Conditional edge + graph
# --------------------------------------------------------------------------- #
def route_intent(state: GraphState) -> str:
    return "retrieve_and_answer" if state["intent"] == "policy_question" else "direct_answer"


def build_graph():
    graph = StateGraph(GraphState)
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("retrieve_and_answer", retrieve_and_answer)
    graph.add_node("direct_answer", direct_answer)
    graph.add_node("finalize", finalize)

    graph.add_edge(START, "classify_intent")
    graph.add_conditional_edges(
        "classify_intent",
        route_intent,
        {"retrieve_and_answer": "retrieve_and_answer", "direct_answer": "direct_answer"},
    )
    graph.add_edge("retrieve_and_answer", "finalize")
    graph.add_edge("direct_answer", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()


GRAPH = build_graph()


def run_answer(query: str) -> dict:
    """Run the compiled graph end to end and return the full final state."""
    return GRAPH.invoke({"query": query})


def answer_query(query: str) -> AnswerResponse:
    """Public API: returns only the validated response model."""
    return AnswerResponse(**run_answer(query)["response"])
