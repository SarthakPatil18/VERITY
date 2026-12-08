FROM python:3.12-slim-bookworm

RUN useradd --create-home --uid 10001 verity
WORKDIR /app

COPY pyproject.toml README.md alembic.ini ./
COPY app ./app
COPY alembic ./alembic
COPY scripts/docker_entrypoint.py ./scripts/docker_entrypoint.py

RUN pip install --no-cache-dir ".[postgres]" \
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
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

EXPOSE 8741

ENTRYPOINT ["python", "scripts/docker_entrypoint.py"]
