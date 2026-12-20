# API and worker share one image; the compose service selects the command.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

# Optional CA bundle for proxies (build context "certs", see docker/certs/README.md).
COPY --from=certs . /certs/
RUN if [ -f /certs/ca.crt ]; then export PIP_CERT=/certs/ca.crt; fi; \
    pip install --no-cache-dir uv==0.14.0

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages packages
COPY services services
RUN if [ -f /certs/ca.crt ]; then export SSL_CERT_FILE=/certs/ca.crt; fi; \
    uv sync --locked --no-dev --all-packages && rm -rf /certs

COPY db/migrations db/migrations
COPY DEMO_WEDDING.json ./

RUN useradd --system --uid 10001 --no-create-home eventflow
USER eventflow

ENV PATH=/app/.venv/bin:$PATH \
    EVENTFLOW_MIGRATIONS_DIR=/app/db/migrations \
    EVENTFLOW_FIXTURE=/app/DEMO_WEDDING.json

EXPOSE 8000
CMD ["eventflow-api"]
