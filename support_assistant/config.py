"""Shared configuration for the Zepto support assistant."""

from __future__ import annotations

import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS_DIR = HERE / "docs"
CHROMA_DIR = HERE / "chroma_db"

COLLECTION_NAME = "zepto_policies"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
TOP_K = 3

# --------------------------------------------------------------------------- #
# The single toggle for every LLM call in this module.
#   MOCK_LLM unset or "1" -> deterministic mock (default, what gets graded)
#   MOCK_LLM=0            -> optional real-LLM extension (Groq free tier)
# --------------------------------------------------------------------------- #
MOCK_LLM_ENV = os.getenv("MOCK_LLM", "1").strip().lower()
MOCK_LLM = MOCK_LLM_ENV not in {"0", "false", "no"}

LLM_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# Keyword heuristic used by classify_intent in mock mode (graded baseline).
POLICY_KEYWORDS = [
    "delivery",
    "return",
    "refund",
    "membership",
    "tracking",
    "cancel",
    "gift card",
    "support hours",
]

DIRECT_ANSWER_TEXT = "I can only answer questions about Zepto policies right now."

# Human-readable titles used as metadata (the corpus files themselves stay verbatim).
DOC_TITLES = {
    "doc_01": "Delivery Policy",
    "doc_02": "Returns & Refunds",
    "doc_03": "Membership Tiers",
    "doc_04": "Order Tracking",
    "doc_05": "Order Cancellation Policy",
    "doc_06": "Damaged or Missing Items",
    "doc_07": "Gift Cards",
    "doc_08": "Customer Support Hours",
}
