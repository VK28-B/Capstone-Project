"""
Ingestion + embedding stage of the Zepto RAG pipeline.

  docs/*.txt  ->  load_documents()  ->  chunk_document()  ->  embed()
              ->  ChromaDB collection "zepto_policies" (cosine space)

Embeddings come from the local open-source model `all-MiniLM-L6-v2` (384 dimensions,
downloaded once by sentence-transformers, no API key, no paid tier).

Run:  python ingest.py            (builds/refreshes the index)
      python ingest.py --status   (shows what is stored)
"""

from __future__ import annotations

import re
import sys
from functools import lru_cache

from config import (
    CHROMA_DIR,
    COLLECTION_NAME,
    DOC_TITLES,
    DOCS_DIR,
    EMBEDDING_MODEL,
    TOP_K,
)

MAX_CHUNK_CHARS = 300


# --------------------------------------------------------------------------- #
# 1. Load
# --------------------------------------------------------------------------- #
def load_documents() -> list[dict]:
    """Read every docs/doc_XX.txt file verbatim, with its title as metadata."""
    documents = []
    for path in sorted(DOCS_DIR.glob("doc_*.txt")):
        doc_id = path.stem
        text = path.read_text(encoding="utf-8").strip()
        documents.append(
            {
                "doc_id": doc_id,
                "title": DOC_TITLES.get(doc_id, doc_id),
                "text": text,
            }
        )
    if len(documents) != 8:
        raise RuntimeError(f"expected 8 corpus documents, found {len(documents)}")
    return documents


# --------------------------------------------------------------------------- #
# 2. Chunk
# --------------------------------------------------------------------------- #
def split_sentences(text: str) -> list[str]:
    """Naive sentence split that keeps sentence-final punctuation."""
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text.strip())
    return [part.strip() for part in parts if part.strip()]


def chunk_document(document: dict, max_chars: int = MAX_CHUNK_CHARS) -> list[dict]:
    """
    Greedy per-document chunking: pack whole sentences until the next one would push
    the chunk past `max_chars`. Sentences are never cut mid-way, so every chunk stays
    readable, and each chunk keeps its source doc_id for citations.
    """
    sentences = split_sentences(document["text"])
    chunks, current = [], ""

    for sentence in sentences:
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate) > max_chars:
            chunks.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        chunks.append(current)

    return [
        {
            "chunk_id": f"{document['doc_id']}::chunk_{index}",
            "doc_id": document["doc_id"],
            "title": document["title"],
            "chunk_index": index,
            "text": text,
        }
        for index, text in enumerate(chunks)
    ]


# --------------------------------------------------------------------------- #
# 3. Embed
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def get_embedding_model():
    """Load all-MiniLM-L6-v2 once per process (local, free, no API key)."""
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL)


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Normalised 384-d embeddings; normalisation makes cosine == dot product."""
    model = get_embedding_model()
    vectors = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
    return [vector.tolist() for vector in vectors]


# --------------------------------------------------------------------------- #
# 4. Store in ChromaDB
# --------------------------------------------------------------------------- #
def get_collection():
    import chromadb

    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def build_index(rebuild: bool = True) -> int:
    """Embed every chunk of every document and (re)write the ChromaDB collection."""
    documents = load_documents()
    chunks: list[dict] = []
    for document in documents:
        document_chunks = chunk_document(document)
        chunks.extend(document_chunks)
        print(f"  {document['doc_id']} ({document['title']:<26}) -> {len(document_chunks)} chunk(s)")

    collection = get_collection()
    if rebuild:
        existing = collection.get(include=[])
        if existing["ids"]:
            collection.delete(ids=existing["ids"])

    embeddings = embed_texts([chunk["text"] for chunk in chunks])
    collection.add(
        ids=[chunk["chunk_id"] for chunk in chunks],
        documents=[chunk["text"] for chunk in chunks],
        embeddings=embeddings,
        metadatas=[
            {
                "doc_id": chunk["doc_id"],
                "title": chunk["title"],
                "chunk_index": chunk["chunk_index"],
            }
            for chunk in chunks
        ],
    )
    print(f"\nIndexed {len(chunks)} chunks from {len(documents)} documents "
          f"into ChromaDB collection '{COLLECTION_NAME}' at {CHROMA_DIR}")
    return len(chunks)


def ensure_index() -> None:
    """Build the index on first use (called by the graph and by the FastAPI startup)."""
    collection = get_collection()
    if collection.count() == 0:
        print("ChromaDB collection is empty - building the index ...")
        build_index(rebuild=False)


def retrieve(query: str, k: int = TOP_K) -> list[dict]:
    """
    Embed the query and return the top-k chunks by cosine similarity.

    This runs for real in both MOCK_LLM modes - embedding and ChromaDB need no API
    key and no network call once the model is cached.
    """
    ensure_index()
    collection = get_collection()
    query_vector = embed_texts([query])[0]
    result = collection.query(
        query_embeddings=[query_vector],
        n_results=k,
        include=["documents", "metadatas", "distances"],
    )

    chunks = []
    for chunk_id, text, metadata, distance in zip(
        result["ids"][0],
        result["documents"][0],
        result["metadatas"][0],
        result["distances"][0],
    ):
        chunks.append(
            {
                "chunk_id": chunk_id,
                "doc_id": metadata["doc_id"],
                "title": metadata["title"],
                "text": text,
                "similarity": round(1.0 - float(distance), 4),
            }
        )
    return chunks


def index_status() -> dict:
    collection = get_collection()
    return {"collection": COLLECTION_NAME, "chunks": collection.count(), "path": str(CHROMA_DIR)}


if __name__ == "__main__":
    if "--status" in sys.argv:
        print(index_status())
    else:
        print("Building the Zepto policy index ...")
        build_index(rebuild=True)
        print("Status:", index_status())
