"""Build executed Jupyter notebooks from percent-format Python sources.

Why: Jupyter is not required to *create* the .ipynb files. Each source in
``notebooks/_sources/*.py`` uses ``# %%`` (code) and ``# %% [markdown]`` cell markers.
This script runs the cells in order (capturing printed output, the last expression's
value and matplotlib figures) and writes a standard nbformat-4 notebook with the outputs
embedded, so the notebooks render on GitHub with results visible.

    python scripts/build_notebooks.py            # builds every notebook
"""
from __future__ import annotations

import ast
import base64
import contextlib
import io
import json
import re
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

SOURCES = ROOT / "notebooks" / "_sources"
pd.set_option("display.width", 160)
pd.set_option("display.max_columns", 30)


def split_cells(text: str) -> list[tuple[str, str]]:
    cells, kind, buf = [], None, []
    for line in text.splitlines():
        m = re.match(r"# %%(\s*\[markdown\])?\s*$", line)
        if m:
            if kind is not None:
                cells.append((kind, "\n".join(buf).strip("\n")))
            kind, buf = ("markdown" if m.group(1) else "code"), []
        else:
            buf.append(line)
    if kind is not None:
        cells.append((kind, "\n".join(buf).strip("\n")))
    return cells


def markdown_source(body: str) -> str:
    return "\n".join(l[2:] if l.startswith("# ") else l.lstrip("#") for l in body.splitlines())


def run_code(code: str, ns: dict, counter: int) -> list[dict]:
    outputs: list[dict] = []
    stdout = io.StringIO()
    last_value = None
    try:
        tree = ast.parse(code)
        body, last = tree.body, None
        if body and isinstance(body[-1], ast.Expr):
            last = ast.Expression(body[-1].value)
            body = body[:-1]
        with contextlib.redirect_stdout(stdout):
            exec(compile(ast.Module(body, []), "<cell>", "exec"), ns)
            if last is not None:
                last_value = eval(compile(last, "<cell>", "eval"), ns)
    except Exception:  # noqa: BLE001 - record the error in the notebook and stop the build
        tb = traceback.format_exc()
        raise RuntimeError(f"Notebook cell failed:\n{code}\n\n{tb}") from None
    if stdout.getvalue():
        outputs.append({"output_type": "stream", "name": "stdout", "text": stdout.getvalue().splitlines(True)})
    for num in plt.get_fignums():
        buf = io.BytesIO()
        plt.figure(num).savefig(buf, format="png", bbox_inches="tight", dpi=110)
        outputs.append({"output_type": "display_data", "metadata": {},
                        "data": {"image/png": base64.b64encode(buf.getvalue()).decode(),
                                 "text/plain": ["<Figure>"]}})
    plt.close("all")
    if last_value is not None:
        data = {"text/plain": repr(last_value).splitlines(True)}
        if isinstance(last_value, (pd.DataFrame, pd.Series)):
            frame = last_value.to_frame() if isinstance(last_value, pd.Series) else last_value
            data["text/html"] = frame.to_html(max_rows=40, border=0).splitlines(True)
            data["text/plain"] = frame.to_string(max_rows=40).splitlines(True)
        outputs.append({"output_type": "execute_result", "execution_count": counter, "metadata": {}, "data": data})
    return outputs


def build(source: Path) -> Path:
    ns: dict = {"__name__": "__notebook__"}
    cells, count = [], 0
    for kind, body in split_cells(source.read_text(encoding="utf-8")):
        if kind == "markdown":
            cells.append({"cell_type": "markdown", "metadata": {}, "source": markdown_source(body).splitlines(True)})
        else:
            count += 1
            outs = run_code(body, ns, count)
            cells.append({"cell_type": "code", "metadata": {}, "execution_count": count,
                          "outputs": outs, "source": body.splitlines(True)})
    nb = {"cells": cells, "nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}}}
    out = ROOT / "notebooks" / (source.stem + ".ipynb")
    out.write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
    return out


if __name__ == "__main__":
    import os
    os.chdir(ROOT)
    for src in sorted(SOURCES.glob("*.py")):
        print("built", build(src).name)
