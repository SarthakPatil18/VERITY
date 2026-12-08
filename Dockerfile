# One API process. No Redis, Kafka, or extra services.
# Dependencies are the hashed files in requirements/. The image does not
# contain a database password, an API key, a dataset, or a model.
FROM python:3.12-slim-bookworm

RUN useradd --create-home --uid 10001 verity
WORKDIR /app

COPY requirements/build.txt requirements/runtime.txt requirements/
RUN pip install --no-cache-dir --require-hashes \
        -r requirements/build.txt \
        -r requirements/runtime.txt

COPY pyproject.toml README.md alembic.ini ./
COPY app ./app
COPY alembic ./alembic
COPY scripts/docker_entrypoint.py ./scripts/docker_entrypoint.py
RUN pip install --no-cache-dir --no-deps --no-build-isolation . \
    && mkdir -p /app/artifacts /app/data /app/logs \
    && chown -R verity:verity /app

USER verity

ENV VERITY_HOST=0.0.0.0 \
    VERITY_PORT=8741 \
    VERITY_AUTO_CREATE_TABLES=false \
    VERITY_ARTIFACT_DIR=/app/artifacts \
    VERITY_DATA_DIR=/app/data \
    VERITY_LOG_DIR=/app/logs \
    VERITY_ENVIRONMENT=local \
    VERITY_LLM_PROVIDER=template \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

EXPOSE 8741

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8741/api/v1/health/ready')"]

ENTRYPOINT ["python", "scripts/docker_entrypoint.py"]
