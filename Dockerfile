# PageProof API + web app. Ollama and Qdrant run as their own services (see docker-compose.yml).
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-deu curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app

# CPU torch keeps the image small; for a GPU image start from a CUDA base and install the CUDA wheel instead.
COPY requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY ui ./ui
RUN pip install --no-cache-dir -e .

ENV RAGBOT_QDRANT_URL=http://qdrant:6333 \
    HF_HOME=/models
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s CMD curl -fsS http://localhost:8000/health || exit 1
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
