FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src

FROM base AS test

RUN --mount=type=cache,target=/root/.cache/pip pip install ".[test]"

# Run the full backend suite while the image is being built. If any test
# fails, the build fails and no final image is produced. When no external
# database is configured, pgserver starts an embedded PostgreSQL 16 server.
RUN python -m pytest && touch /tmp/tests-passed

FROM base AS builder

RUN --mount=type=cache,target=/root/.cache/pip pip install .

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 appuser

# This marker makes the runtime image depend on the test stage, so every
# build of the final image runs the test suite first.
COPY --from=test /tmp/tests-passed /tmp/tests-passed
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages

WORKDIR /app
USER appuser

EXPOSE 8000

CMD ["sh", "-c", "python -m erp.infrastructure.db.migrate && exec python -m uvicorn erp.presentation.api.app:app --host 0.0.0.0 --port 8000"]
