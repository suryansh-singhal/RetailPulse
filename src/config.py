"""Central configuration loader.

Pipeline settings come from ``config/config.yaml``; secrets (database
credentials) come only from environment variables or a local ``.env`` file.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

try:  # python-dotenv is optional at runtime
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "config.yaml"


@lru_cache(maxsize=1)
def load_config(path: str | None = None) -> dict[str, Any]:
    """Load the YAML configuration (cached)."""
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    with open(config_path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def project_path(relative: str | Path) -> Path:
    """Resolve a project-relative path to an absolute one."""
    return PROJECT_ROOT / relative


def get_path(key: str, config: dict | None = None) -> Path:
    """Return an absolute path for a key under ``paths:`` in the config."""
    cfg = config or load_config()
    return project_path(cfg["paths"][key])


def db_settings() -> dict[str, str]:
    """Database connection settings from the environment.

    Raises:
        RuntimeError: if DB_PASSWORD is not set (we never fall back to a
            hardcoded default password).
    """
    if load_dotenv is not None:
        load_dotenv(PROJECT_ROOT / ".env")
    settings = {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": os.getenv("DB_PORT", "5432"),
        "dbname": os.getenv("DB_NAME", "retailpulse"),
        "user": os.getenv("DB_USER", "retailpulse"),
        "password": os.getenv("DB_PASSWORD", ""),
    }
    if not settings["password"]:
        raise RuntimeError(
            "DB_PASSWORD is not set. Copy .env.example to .env and fill it in, "
            "or export the DB_* environment variables."
        )
    return settings
