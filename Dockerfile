FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
# Use the base image's Python. One downloaded by uv would land in /root, which the app user cannot read.
ENV UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN uv sync --frozen --no-dev

# Code and virtualenv stay owned by root, so the app cannot modify them. It can only write to
# its home (~/.cache/flashrank holds the reranker model) and to the two data directories.
# A named volume mounted on one of these directories takes over its ownership when first created.
RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --create-home --shell /usr/sbin/nologin app \
    && mkdir -p chroma_data storages /home/app/.cache/flashrank \
    && chown -R app:app chroma_data storages /home/app
ENV HOME=/home/app \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
