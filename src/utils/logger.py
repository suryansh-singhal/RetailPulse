"""Logging setup shared by the pipeline, CLI and tests."""
from __future__ import annotations

import logging
from pathlib import Path

_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_configured = False


def get_logger(name: str, log_file: str | Path | None = None) -> logging.Logger:
    """Return a logger; the first call configures console (+ optional file) output."""
    global _configured
    root = logging.getLogger("retailpulse")
    if not _configured:
        root.setLevel(logging.INFO)
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter(_FORMAT))
        root.addHandler(console)
        if log_file:
            Path(log_file).parent.mkdir(parents=True, exist_ok=True)
            fh = logging.FileHandler(log_file, encoding="utf-8")
            fh.setFormatter(logging.Formatter(_FORMAT))
            root.addHandler(fh)
        root.propagate = False
        _configured = True
    return logging.getLogger(f"retailpulse.{name}")
