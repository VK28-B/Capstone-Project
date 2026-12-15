"""Pydantic request/response schema for the support assistant."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    """What POST /ask accepts."""

    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="The customer's question.",
        examples=["How much does Zepto Pass cost?"],
    )


class AnswerResponse(BaseModel):
    """The validated JSON shape every answer must satisfy."""

    answer: str = Field(..., description="Customer-facing answer text.")
    sources: list[str] = Field(
        default_factory=list,
        description="Chunk ids used (e.g. 'doc_01::chunk_0'); empty for general questions.",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Confidence between 0 and 1.",
    )


class LLMAnswer(BaseModel):
    """
    The stricter schema the optional real LLM must produce. Any violation raises a
    ValidationError, which the retry loop in llm.py turns into a corrective prompt.
    """

    answer: str = Field(..., min_length=1)
    sources: list[str] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)


def error_response(reason: str) -> AnswerResponse:
    """Clearly marked failure response used when the real LLM cannot satisfy the schema."""
    return AnswerResponse(
        answer=f"ERROR: could not produce a valid answer ({reason}).",
        sources=[],
        confidence=0.0,
    )
