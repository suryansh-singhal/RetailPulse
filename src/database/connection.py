"""Thin PostgreSQL access layer.

Primary backend: ``psycopg2`` (listed in requirements.txt).
Fallback backend: the ``psql`` command-line client, used automatically when
psycopg2 is not importable (handy on locked-down machines). Both expose the
same four methods so the rest of the project never cares which one is active.
Credentials always come from environment variables - see ``src.config``.
"""
from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
from pathlib import Path

import pandas as pd

from src.config import db_settings
from src.utils.logger import get_logger

log = get_logger("database")

try:  # pragma: no cover - depends on the environment
    import psycopg2
except ImportError:  # pragma: no cover
    psycopg2 = None


class DatabaseError(RuntimeError):
    """Raised for connection or query failures (message never contains the password)."""


class Database:
    """Run queries, SQL scripts and CSV bulk loads against PostgreSQL."""

    def __init__(self, settings: dict[str, str] | None = None, backend: str | None = None):
        self.settings = settings or db_settings()
        if backend is None:
            backend = "psycopg2" if psycopg2 is not None else "psql"
        if backend not in {"psycopg2", "psql"}:
            raise ValueError(f"Unknown backend: {backend}")
        if backend == "psql" and shutil.which("psql") is None:
            raise DatabaseError("Neither psycopg2 nor the psql client is available. "
                                "Run: pip install psycopg2-binary")
        self.backend = backend

    # ------------------------------------------------------------------ #
    # psql helpers
    # ------------------------------------------------------------------ #
    def _psql(self, args: list[str], stdin: str | None = None) -> str:
        s = self.settings
        cmd = ["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-h", s["host"], "-p", str(s["port"]),
               "-U", s["user"], "-d", s["dbname"], *args]
        env = {**os.environ, "PGPASSWORD": s["password"]}
        proc = subprocess.run(cmd, input=stdin, capture_output=True, text=True, env=env)
        if proc.returncode != 0:
            raise DatabaseError(proc.stderr.strip() or "psql failed")
        return proc.stdout

    def _connect(self):
        s = self.settings
        try:
            return psycopg2.connect(host=s["host"], port=s["port"], dbname=s["dbname"],
                                    user=s["user"], password=s["password"], connect_timeout=5)
        except psycopg2.Error as exc:
            raise DatabaseError(f"Could not connect to PostgreSQL: {exc}") from None

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def is_available(self) -> bool:
        """True if a trivial query succeeds."""
        try:
            self.query("SELECT 1 AS ok")
            return True
        except DatabaseError:
            return False

    def query(self, sql: str) -> pd.DataFrame:
        """Run a SELECT and return a DataFrame (numeric columns are inferred)."""
        if self.backend == "psycopg2":
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(sql)
                    cols = [d[0] for d in cur.description]
                    rows = cur.fetchall()
            except psycopg2.Error as exc:
                raise DatabaseError(str(exc)) from None
            finally:
                conn.close()
            df = pd.DataFrame(rows, columns=cols)
            # psycopg2 returns Decimal for NUMERIC -> convert for analysis
            for col in df.columns:
                if df[col].map(lambda v: type(v).__name__).eq("Decimal").any():
                    df[col] = pd.to_numeric(df[col].astype(float))
            return df
        out = self._psql(["--csv", "-c", sql])
        return pd.read_csv(io.StringIO(out))

    def execute_script(self, path: str | Path) -> None:
        """Execute a .sql file (schema, views...). Not for files using \\copy."""
        sql = Path(path).read_text(encoding="utf-8")
        if self.backend == "psycopg2":
            conn = self._connect()
            try:
                with conn, conn.cursor() as cur:
                    cur.execute(sql)
            except psycopg2.Error as exc:
                raise DatabaseError(str(exc)) from None
            finally:
                conn.close()
        else:
            self._psql(["-f", str(path)])
        log.info("Executed %s", path)

    def copy_csv(self, table: str, csv_path: str | Path) -> int:
        """Bulk-load a CSV (with header) into ``table``; returns rows loaded."""
        csv_path = Path(csv_path)
        with open(csv_path, newline="", encoding="utf-8") as fh:
            columns = next(csv.reader(fh))
        col_list = ", ".join(columns)
        if self.backend == "psycopg2":
            conn = self._connect()
            try:
                with conn, conn.cursor() as cur, open(csv_path, encoding="utf-8") as fh:
                    cur.copy_expert(f"COPY {table} ({col_list}) FROM STDIN WITH (FORMAT csv, HEADER true)", fh)
                    return cur.rowcount
            except psycopg2.Error as exc:
                raise DatabaseError(str(exc)) from None
            finally:
                conn.close()
        out = self._psql(["-c", f"\\copy {table} ({col_list}) from '{csv_path}' with (format csv, header true)"])
        return int(out.split()[-1]) if out.strip().startswith("COPY") else -1
