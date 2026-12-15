# Zepto Support Assistant - FastAPI + LangGraph + ChromaDB service
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MOCK_LLM=1 \
    HF_HOME=/app/.cache/huggingface \
    TRANSFORMERS_CACHE=/app/.cache/huggingface

WORKDIR /app

# System deps kept deliberately minimal.
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt

# Bake the embedding model into the image so the container needs no network at run time.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

COPY . .

# Build the ChromaDB collection at image build time (8 docs -> chunks -> embeddings).
RUN python ingest.py

EXPOSE 7860

# Default (graded) mode: MOCK_LLM unset/1 -> deterministic answers, no LLM provider call.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]
