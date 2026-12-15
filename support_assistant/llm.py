"""
Optional real-LLM client (MOCK_LLM=0 only) plus the JSON-validation retry loop.

Provider: Groq's free tier, called through its OpenAI-compatible endpoint with plain
`requests` (no extra SDK). Nothing in this file runs in the graded default mode.

Set MOCK_LLM=0 and GROQ_API_KEY=<your key> to use it. The key is read from the
environment only - never hardcode it or commit it.
"""

from __future__ import annotations

import json
import os
import re
import time

import requests
from pydantic import ValidationError

from config import GROQ_URL, LLM_MODEL
from schemas import LLMAnswer

CORRECTIVE_INSTRUCTION = """

Your previous reply was rejected for this reason:
{error}

Reply again with ONLY the JSON object described in FORMAT. Include exactly the keys
"answer", "sources" and "confidence". "confidence" must be a number between 0 and 1.
No markdown, no explanation."""

MAX_RETRIES = 2  # up to 2 *additional* attempts after the first one
MAX_RATE_LIMIT_RETRIES = 2  # free tier allows 10 requests/minute; back off instead of crashing


def call_llm(prompt: str, temperature: float = 0.0, timeout: int = 60) -> str:
    """Single chat completion call against Groq's free tier (retries HTTP 429 briefly)."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "MOCK_LLM=0 requires GROQ_API_KEY to be set (free key from console.groq.com)."
        )

    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
        response = requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": LLM_MODEL,
                "temperature": temperature,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=timeout,
        )
        if response.status_code == 429 and attempt < MAX_RATE_LIMIT_RETRIES:
            delay = float(response.headers.get("retry-after", 6))
            time.sleep(min(delay, 20))
            continue
        if response.status_code != 200:
            raise RuntimeError(f"Groq returned HTTP {response.status_code}: {response.text[:300]}")
        return response.json()["choices"][0]["message"]["content"]
    raise RuntimeError("Groq rate limit persisted after retries")


def extract_json(raw: str) -> str:
    """Pull the first {...} object out of a reply that may still contain prose/fences."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found in the model output")
    return text[start : end + 1]


def generate_validated_json(prompt: str, allowed_sources: list[str] | None = None):
    """
    Ask the LLM for a JSON answer and validate it against `LLMAnswer`.

    On a validation failure the same prompt is retried with a corrective instruction,
    up to MAX_RETRIES extra times. Returns (LLMAnswer | None, attempts, last_error).
    """
    attempts: list[dict] = []
    last_error = ""

    for attempt in range(MAX_RETRIES + 1):
        current_prompt = prompt if attempt == 0 else prompt + CORRECTIVE_INSTRUCTION.format(error=last_error)
        raw = call_llm(current_prompt)
        try:
            payload = LLMAnswer.model_validate(json.loads(extract_json(raw)))
            # Models sometimes emit narrow/no-break spaces (U+202F, U+00A0); normalise them so the
            # answer is plain text in JSON logs, README quotes and Windows consoles.
            payload.answer = payload.answer.replace("\u202f", " ").replace("\xa0", " ").strip()
            if allowed_sources is not None:
                # Never let the model cite a chunk it was not given.
                payload.sources = [source for source in payload.sources if source in allowed_sources]
            attempts.append({"attempt": attempt + 1, "status": "valid", "raw": raw})
            return payload, attempts, None
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            last_error = str(exc).splitlines()[0][:200]
            attempts.append({"attempt": attempt + 1, "status": f"invalid: {last_error}", "raw": raw})

    return None, attempts, last_error
