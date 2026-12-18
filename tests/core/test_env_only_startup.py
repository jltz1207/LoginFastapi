"""The image ships no .env file: the app must start from real environment variables alone."""

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parents[2]
REQUIRED = {
    "DATABASE_URL": "postgresql+psycopg://env:env@127.0.0.1:1/from_env",
    "SECRET_KEY": "k" * 40,
}


def _import_app(cwd, code, **env):
    # cwd is an empty directory, so neither .env.dev nor .env.prod can be found.
    base = {k: v for k, v in os.environ.items() if k not in REQUIRED}
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=cwd,
        env={**base, "PYTHONPATH": str(REPO_ROOT), "LANGCHAIN_TRACING_V2": "false", **env},
        capture_output=True,
        text=True,
        timeout=180,
    )


def test_app_imports_without_an_env_file(tmp_path):
    code = (
        "import app.main\n"
        "from app.core.config import app_env, settings\n"
        "from app.db.session import engine\n"
        "print('RESULT', app_env, settings.LLM_MODEL_NAME, engine.url.database)\n"
    )

    result = _import_app(tmp_path, code, APP_ENV="prod", LLM_MODEL_NAME="model-from-env", **REQUIRED)

    assert result.returncode == 0, result.stderr
    assert "RESULT prod model-from-env from_env" in result.stdout


def test_a_missing_secret_stops_startup(tmp_path):
    result = _import_app(
        tmp_path, "import app.core.config", APP_ENV="prod", DATABASE_URL=REQUIRED["DATABASE_URL"]
    )

    assert result.returncode != 0
    assert "SECRET_KEY" in result.stderr
