"""Shared chart style (colours validated with the dataviz skill's method).

Categorical slots are assigned in fixed order; magnitude uses one hue (blue);
polarity uses blue/orange around a neutral grey; grid and axes recede.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
GRID = "#e4e3df"
# categorical slots 1-8 (blue, orange, aqua, yellow, magenta, green, violet, red)
CAT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
BLUE, ORANGE, GREY = CAT[0], CAT[1], "#8a8985"
SEQ = LinearSegmentedColormap.from_list("seq_blue", ["#eaf2fb", "#a9c9f0", "#2a78d6", "#123f7a"])
DIV = LinearSegmentedColormap.from_list("div_orange_blue", ["#eb6834", "#f3f2ef", "#2a78d6"])


def apply_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": INK_2, "axes.titlecolor": INK,
        "axes.titleweight": "bold", "axes.titlesize": 13, "axes.titlelocation": "left",
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
        "xtick.color": INK_2, "ytick.color": INK_2, "text.color": INK,
        "font.family": "DejaVu Sans", "font.size": 10, "legend.frameon": False,
        "lines.linewidth": 2, "figure.dpi": 100, "savefig.dpi": 140,
    })


def rupee_formatter(unit: str = "L") -> FuncFormatter:
    """Axis formatter: L = lakh (1e5), Cr = crore (1e7)."""
    div, fmt = (1e5, ",.0f") if unit == "L" else (1e7, ",.1f")
    return FuncFormatter(lambda x, _p: f"₹{x / div:{fmt}}{unit}")


def save(fig, directory: Path, name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


apply_style()
