"""
Demo runner for the support assistant (no server needed).

Run:  python demo.py          # MOCK_LLM left at its default = graded baseline

Prints, for each example query: the intent the router chose, the retrieved chunks
(with similarity), and the raw JSON response produced by the graph.
"""

from __future__ import annotations

import json
import sys

from config import MOCK_LLM
from graph import run_answer
from schemas import AnswerResponse

EXAMPLE_QUERIES = [
    # should route to retrieve_and_answer (keywords: membership / delivery ...)
    "How much does the Zepto Pass membership cost and what does it include?",
    "What is the refund timeline if I return a damaged grocery item?",
    # should route to direct_answer (no policy keyword)
    "Who won the 2018 FIFA World Cup?",
    "Can you recommend a good science fiction novel?",
]


def main() -> None:
    # Model answers may contain narrow no-break spaces; don't let a cp1252 console kill the run.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    print("=" * 78)
    print(f"MOCK_LLM = {'1 (deterministic mock)' if MOCK_LLM else '0 (real LLM)'}")
    print("=" * 78)

    transcripts = []
    for index, query in enumerate(EXAMPLE_QUERIES, start=1):
        state = run_answer(query)
        response = AnswerResponse(**state["response"])

        print(f"\n--- example {index} ---")
        print(f"query    : {query}")
        print(f"intent   : {state['intent']}")
        if state.get("retrieved"):
            print("retrieved:")
            for chunk in state["retrieved"]:
                print(f"   {chunk['chunk_id']}  sim={chunk['similarity']:.4f}  ({chunk['title']})")
        else:
            print("retrieved: (none - direct_answer path)")
        print("response :")
        print(json.dumps(response.model_dump(), indent=2, ensure_ascii=False))

        transcripts.append(
            {
                "query": query,
                "intent": state["intent"],
                "retrieved": [
                    {"chunk_id": c["chunk_id"], "similarity": c["similarity"]}
                    for c in state.get("retrieved", [])
                ],
                "response": response.model_dump(),
            }
        )

    with open("demo_transcripts.json", "w", encoding="utf-8") as handle:
        json.dump(transcripts, handle, indent=2, ensure_ascii=False)
    print("\nsaved -> demo_transcripts.json")


if __name__ == "__main__":
    main()
