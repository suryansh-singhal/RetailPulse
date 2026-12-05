"""Run the analytical SQL library and export results.

Each ``database/queries/qNN_*.sql`` file starts with a comment header that
documents the business question; this module parses that header so the query
catalogue in ``docs/sql_query_catalog.md`` is generated, never hand-edited.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from src.config import project_path
from src.database.connection import Database
from src.utils.logger import get_logger

log = get_logger("sql_runner")
QUERY_DIR = project_path("database/queries")


def list_queries(query_dir: Path = QUERY_DIR) -> list[Path]:
    return sorted(query_dir.glob("q*.sql"))


def parse_header(sql: str) -> dict[str, str]:
    """Extract id/title and 'Key : value' lines (with continuations) from the leading comments."""
    lines = []
    for line in sql.splitlines():
        if not line.startswith("--"):
            break
        lines.append(line[2:].strip())
    header: dict[str, str] = {}
    first = re.match(r"(Q\d+)\s*\|\s*(.*)", lines[0]) if lines else None
    header["id"], header["title"] = (first.group(1), first.group(2)) if first else ("", "")
    key, buf = None, []
    for text in lines[1:]:
        m = re.match(r"([A-Za-z ]+?)\s*:\s*(.*)", text)
        if m and len(m.group(1)) < 25:
            if key:
                header[key] = " ".join(buf).strip()
            key, buf = m.group(1).strip().lower(), [m.group(2)]
        elif key:
            buf.append(text)
    if key:
        header[key] = " ".join(buf).strip()
    return header


def run_query(db: Database, path: Path) -> pd.DataFrame:
    return db.query(path.read_text(encoding="utf-8"))


def run_all(db: Database, query_dir: Path = QUERY_DIR) -> dict[str, pd.DataFrame]:
    """Execute every query; returns {file_stem: DataFrame}."""
    results = {}
    for path in list_queries(query_dir):
        results[path.stem] = run_query(db, path)
        log.info("%-48s %4d rows", path.name, len(results[path.stem]))
    return results
