FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src
COPY knowledge ./knowledge
RUN --mount=type=cache,target=/root/.cache/pip pip install .


RUN --mount=type=cache,target=/root/.cache/pip pip install ".[test]"

# Run the full backend suite while the image is being built. If any test
# fails, the build fails and no final image is produced. When no external
# database is configured, pgserver starts an embedded PostgreSQL 16 server.
RUN python -m pytest && touch /tmp/tests-passed


# ENV PYTHONDONTWRITEBYTECODE=1 \
#     PYTHONUNBUFFERED=1 \
#     HF_HOME=/home/appuser/.cache/huggingface

# RUN useradd --create-home --uid 10001 appuser \
#     && mkdir -p /home/appuser/.cache/huggingface \
#     && chown -R appuser:appuser /home/appuser

# This marker makes the runtime image depend on the test stage, so every
# build of the final image runs the test suite first.
COPY --from=test /tmp/tests-passed /tmp/tests-passed
# COPY --from=base /app/knowledge /app/knowledge

WORKDIR /app

EXPOSE 8000

CMD ["sh", "-c", "python -m src.erp.infrastructure.db.migrate && python -m src.erp.infrastructure.knowledge.ingest && exec python -m uvicorn src.erp.presentation.api.app:app --host 0.0.0.0 --port 8000"]
