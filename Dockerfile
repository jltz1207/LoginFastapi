# Stages: deps (dependencies only) -> chroma (vector store server) and api (last, so the default).
FROM python:3.12-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /uvx /bin/
# Use the base image's Python. One downloaded by uv would land in /root, which the app user cannot read.
ENV UV_PYTHON_DOWNLOADS=never

# Created before the code is copied, so this layer stays cached when the code changes.
# Code and virtualenv stay owned by root, so the app cannot modify them. It can only write to
# its home (~/.cache/flashrank holds the reranker model) and to the two data directories.
# A named volume mounted on one of these directories takes over its ownership when first created.
# .dockerignore excludes chroma_data and storages, so COPY . . leaves these directories as they are.
RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/chroma_data /app/storages /home/app/.cache/flashrank \
    && chown -R app:app /app/chroma_data /app/storages /home/app
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# Chroma server, from the same locked chromadb package as the API's client. It has no application
# code, so a code change does not rebuild this image and restart the server.
FROM deps AS chroma
ENV HOME=/home/app \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1
USER app
EXPOSE 8000
CMD ["chroma", "run", "--path", "/app/chroma_data", "--host", "0.0.0.0", "--port", "8000"]

FROM deps AS api
COPY . .
RUN uv sync --locked --no-dev

ENV HOME=/home/app \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
