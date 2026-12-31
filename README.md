# AsistAI

A FastAPI backend for a knowledge-base assistant. Users upload documents (PDF, Markdown) to a knowledge base, a background worker indexes them into ChromaDB, and a LangGraph agent answers questions over them (RAG), streaming the answer over SSE.

- API: FastAPI + SQLAlchemy (async, PostgreSQL via psycopg)
- Agent: LangGraph, with conversation state stored in PostgreSQL (`AsyncPostgresSaver`)
- Vector store: ChromaDB. Local runs use a `PersistentClient` (`./chroma_data`); Docker Compose runs a separate `chroma` server (`CHROMA_HOST`)
- Ingestion: an asyncio worker inside the API process (`app/ingestion/`)

For architecture details, see [CLAUDE.md](CLAUDE.md) and [docs/README.md](docs/README.md).

The web frontend (React + Vite) is in [`frontend/`](frontend/README.md). It talks to this API through `/api` on the same origin; see its README to run it.

## Requirements

- Python 3.12 (see `.python-version`)
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL 16 (local install, or the `loginapi-postgres` service in `docker-compose.yml`)
- API keys for the LLM and embedding providers you configure (Gemini by default)

## Setup

### 1) Install dependencies

```powershell
uv sync
```

### 2) Create the env file

The app reads `.env.dev` by default, or `.env.prod` when `APP_ENV=prod`. Real environment variables take precedence over the file.

Required:

```
DATABASE_URL=postgresql+psycopg://<user>:<password>@localhost:5432/AsistAi
SECRET_KEY=<at least 32 characters>
```

URL-encode special characters in the password (`@` becomes `%40`).

Main optional settings (defaults in `app/core/config.py`):

```
GEMINI_API_KEY=...
LLM_PROVIDER_TYPE=GEMINI
LLM_MODEL_NAME=gemini-3.5-flash
LLM_API_KEY=...
FALLBACK_LLM_PROVIDER_TYPE=DEEPSEEK
FALLBACK_LLM_MODEL_NAME=deepseek-v4-flash
FALLBACK_LLM_API_KEY=...
EMBEDDING_PROVIDE_TYPE=GEMINI
EMBEDDING_MODEL=gemini-embedding-001
TAVILY_API_KEY=...
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=...
LANGCHAIN_PROJECT=AsistAi
```

The full list is in [CLAUDE.md](CLAUDE.md#environment-variables).

### 3) Create the database tables

```powershell
uv run alembic upgrade head
```

The LangGraph checkpoint tables are created automatically at startup.

## Run the application

Run every command from the project root. Each method below starts one uvicorn process on port 8000.

### Option A: command line, with auto-reload (normal development)

```powershell
uv run uvicorn app.main:app --reload
```

- API: http://127.0.0.1:8000
- Swagger UI: http://127.0.0.1:8000/docs

The server restarts whenever a `.py` file changes. To use a different port, add `--port 8080`. To allow access from other machines, add `--host 0.0.0.0`.

### Option B: command line, without reload (`run.py`)

```powershell
uv run python run.py
```

`run.py` starts uvicorn on `127.0.0.1:8000` with no reload. On Windows it creates a `SelectorEventLoop` explicitly, because async psycopg cannot run on the default `ProactorEventLoop`. Do not run `uv run python -m uvicorn app.main:app` without `--reload` on Windows: the checkpointer cannot connect to the database, and startup fails with `psycopg_pool.PoolTimeout`.

### Option C: Docker Compose

```powershell
docker build -t loginapi:v2 .
docker compose up
```

- The containers read `.env.prod`. It also needs `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` for the PostgreSQL service, and `DATABASE_URL` must point at host `loginapi-postgres`.
- The API is published on port 80: http://localhost/docs
- The project folder is mounted into the container, and the server runs with `--reload`.
  - Saving a `.py` file reloads the server within a few seconds. Other files (`.md`, `.yaml`, `.json`, ...) do not trigger a reload: run `docker compose restart loginapi` if the app reads them at startup.
  - A reload also restarts the ingestion worker, so a document being processed at that moment is interrupted; the stale-lease requeue should pick it up again later.
  - Changes that a reload does not apply:

    | Changed | Run |
    |---|---|
    | `.env.docker` | `docker compose up -d` |
    | `pyproject.toml` or `uv.lock` | `docker compose up -d --build -V` (`-V` replaces the old `/app/.venv` volume) |
    | `Dockerfile` or `docker-compose.yml` | `docker compose up -d --build` |

#### Run SQL in the Compose database (psql)

Open psql inside the PostgreSQL container (run from the project folder):

```powershell
docker compose exec loginapi-postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB'
```

- The single quotes keep `$POSTGRES_USER` and `$POSTGRES_DB` for the container to expand, from `.env.docker`.
- End each SQL statement with `;`. Useful commands: `\dt` (list tables), `\d tenants` (describe a table), `\x` (expanded output), `\q` (quit).
- Run one statement without opening psql: `"SELECT slug, status FROM tenants;" | docker compose exec -T loginapi-postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB'`
- A bare `psql` inside the container fails with `role "root" does not exist`: without `-U`, psql uses the Linux user name.
- Changes made in psql are not recorded anywhere. Data that every environment needs, such as a new tenant, belongs in an Alembic migration.

## Debug mode

### Debug with breakpoints (VS Code)

1. Install the Python and Python Debugger extensions, and select the `.venv` interpreter (`Python: Select Interpreter`).
2. Open the Run and Debug view (`Ctrl+Shift+D`).
3. Choose **Python Debugger: FastAPI** and press `F5`.

This config (`.vscode/launch.json`) runs `run.py` under `debugpy`, so breakpoints work in endpoints, LangGraph nodes and the ingestion worker. Reload is off: restart the debugger (`Ctrl+Shift+F5`) after you change the code.

### Verbose logs

Logging uses structlog and is controlled by environment variables:

| Variable | Values | Default |
|---|---|---|
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR` | `INFO` |
| `LOG_FORMAT` | `console`, `json` | `console` |
| `SQL_ECHO` | `true`, `false`: log every SQL statement (bound parameters are hidden) | `false` |

Set them in `.env.dev`, or only for one run:

PowerShell:

```powershell
$env:LOG_LEVEL="DEBUG"; $env:SQL_ECHO="true"; uv run uvicorn app.main:app --reload
```

cmd:

```bat
set "LOG_LEVEL=DEBUG" && set "SQL_ECHO=true" && uv run uvicorn app.main:app --reload
```

Keep the quotes in cmd: without them, `set` keeps the space before `&&` as part of the value. In both shells, the variables stay set until you close the window. To clear them in PowerShell: `Remove-Item Env:LOG_LEVEL, Env:SQL_ECHO`.

### Turn off the ingestion worker

To debug the API without the background worker, set `INGESTION_WORKER_ENABLED=false`. Uploaded documents then stay `PENDING` until the worker runs again.

## Database migrations

```powershell
uv run alembic revision --autogenerate -m "description"
uv run alembic upgrade head
```

## Tests

```powershell
uv run python -m pytest -q
```
