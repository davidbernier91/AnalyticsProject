"""Shared Matplotlib page style for the PDF reports still drawn with Matplotlib."""

from functools import wraps

import matplotlib.pyplot as plt
from cycler import cycler
from matplotlib.figure import Figure

from .palette import BASELINE, PRIMARY, GRIDLINE, INK, INK_SECONDARY, ACCENT, SURFACE

PAGE_SIZE = (11, 7)
STYLE = {
    "figure.figsize": PAGE_SIZE,
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE,
    "font.family": "sans-serif",
    "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "text.color": INK,
    "axes.edgecolor": BASELINE,
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.grid.axis": "y",
    "axes.axisbelow": True,
    "grid.color": GRIDLINE,
    "grid.linewidth": 0.8,
    "axes.labelcolor": INK_SECONDARY,
    "axes.labelsize": 10,
    "axes.labelpad": 8,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.titlecolor": INK,
    "axes.prop_cycle": cycler(color=[PRIMARY, ACCENT]),
    "xtick.color": INK_SECONDARY,
    "ytick.color": INK_SECONDARY,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "xtick.major.pad": 6,
    "ytick.major.pad": 6,
    "legend.frameon": False,
    "legend.fontsize": 9,
    "lines.linewidth": 2,
    "lines.solid_capstyle": "round",
}


def styled(plot_function):
    """Draw a chart inside the report's shared style."""
    @wraps(plot_function)
    def wrapper(*args, **kwargs):
        with plt.rc_context(STYLE):
            return plot_function(*args, **kwargs)
    return wrapper


def finish(figure: Figure, title: str, subtitle: str | None = None) -> Figure:
    """Add a left-aligned title and subtitle, then lay out the page."""
    figure.suptitle(title, x=0.04, y=0.965, ha="left", fontsize=17,
                    fontweight="bold", color=INK)
    if subtitle:
        figure.text(0.04, 0.905, subtitle, ha="left", fontsize=10.5,
                    color=INK_SECONDARY)
    figure.tight_layout(rect=(0.02, 0.02, 0.98, 0.9))
    return figure
