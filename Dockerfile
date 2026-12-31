FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/app/.cache/fastembed \
    EMBEDDING_THREADS=1 \
    EMBEDDING_BATCH_SIZE=16 \
    ANONYMIZED_TELEMETRY=False

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY config ./config
COPY web ./web

# Cache the embedding model before the snapshot copy so daily data commits reuse this layer.
RUN python -c "from app.index.embeddings import get_embedder; get_embedder()"

COPY data/snapshots ./data/snapshots
COPY data/processed ./data/processed

RUN python -m app.index

EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
