"""PDF of the statistical analysis (project Step 3): tables and charts from stats.py."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure

from . import stats
from .comparison import _draw_table
from .config import (
    AVAILABILITY_COLUMN,
    MINIMUM_NIGHTS_COLUMN,
    NUMBER_OF_REVIEWS_COLUMN,
    PRICE_COLUMN,
    REVIEW_RATING_COLUMN,
    REVIEWS_PER_MONTH_COLUMN,
    SERVICE_FEE_COLUMN,
    STATISTICS_REPORT_PATH,
)
from .matplotlib_style import PAGE_SIZE, finish as _finish, styled as _styled
from .palette import BLUE, INK, INK_SECONDARY, ORANGE

# Diverging ramp for correlations: orange (negative) -> white (0) -> blue (positive).
DIVERGING = LinearSegmentedColormap.from_list(
    "correlation", ["#b8541f", ORANGE, "#fbd3bd", "#ffffff", "#b6d5f8", BLUE, "#0e3d7e"]
)
SAMPLE_SIZE = 6_000  # points drawn in scatter plots (all rows are used in the fits)


def _fmt(value: float, decimals: int = 2, year: bool = False) -> str:
    if pd.isna(value):
        return "—"
    if year:
        return f"{value:.0f}"
    if abs(value) >= 1000 or float(value).is_integer():
        return f"{value:,.0f}"
    return f"{value:,.{decimals}f}"


def _is_year(column: str) -> bool:
    return column == stats.CONSTRUCTION_YEAR_COLUMN


def _label(column: str) -> str:
    return column.capitalize()


def _sample(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.sample(min(SAMPLE_SIZE, len(frame)), random_state=7)


@_styled
def summary_page(data: pd.DataFrame) -> Figure:
    summary = stats.summary_statistics(data)
    rows = [
        [_label(column), _fmt(r["count"]), _fmt(r["missing"]), _fmt(r["mean"], year=_is_year(column)), _fmt(r["std"]),
         _fmt(r["min"], year=_is_year(column)), _fmt(r["median"], year=_is_year(column)),
         _fmt(r["max"], year=_is_year(column)), _fmt(r["range"]), _fmt(r["skew"])]
        for column, r in summary.iterrows()
    ]
    figure, axis = plt.subplots(figsize=PAGE_SIZE)
    axis.axis("off")
    _draw_table(
        axis, rows,
        ["Column", "Count", "Missing", "Mean", "Std dev", "Min", "Median", "Max", "Range", "Skew"],
        column_widths=[0.25, 0.09, 0.08, 0.08, 0.08, 0.07, 0.08, 0.08, 0.08, 0.07],
        font_size=9, row_height=0.075,
    )
    axis.text(0, 0.08, (
        "Price and service fee are spread evenly (skew 0): every price from \\$50 to \\$1,200 is about equally common.\n"
        "Minimum nights, review counts and host listing counts are strongly right-skewed: most values are small, a few are very large."
    ), fontsize=10, color=INK_SECONDARY, transform=axis.transAxes, va="top")
    return _finish(figure, "Summary Statistics",
                   "Count, min, max, range, mean, standard deviation and skew for each numeric column.")


@_styled
def distribution_page(data: pd.DataFrame) -> Figure:
    columns = [PRICE_COLUMN, AVAILABILITY_COLUMN, REVIEW_RATING_COLUMN,
               MINIMUM_NIGHTS_COLUMN, NUMBER_OF_REVIEWS_COLUMN, REVIEWS_PER_MONTH_COLUMN]
    figure, axes = plt.subplots(2, 3, figsize=PAGE_SIZE)
    for axis, column in zip(axes.flat, columns):
        values = pd.to_numeric(data[column], errors="coerce").dropna()
        # Long-tailed columns: show up to the 99th percentile so the bulk is visible.
        clipped = values[values <= values.quantile(0.99)] if values.skew() > 2 else values
        bins = np.arange(0.5, 6) if column == REVIEW_RATING_COLUMN else 40
        axis.hist(clipped, bins=bins, color=BLUE, alpha=0.85, edgecolor="white", linewidth=0.4)
        axis.axvline(values.mean(), color=ORANGE, linewidth=1.6, label=f"mean {values.mean():,.1f}")
        axis.axvline(values.median(), color=INK, linewidth=1.2, linestyle="--", label=f"median {values.median():,.1f}")
        note = " (to 99th pct.)" if len(clipped) < len(values) else ""
        axis.set_title(_label(column) + note, fontsize=10)
        axis.legend(fontsize=8, loc="upper right", frameon=True, facecolor="white", edgecolor="none", framealpha=0.92)
        axis.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    return _finish(figure, "Distributions",
                   "Histograms with mean (orange) and median (dashed). Skewed columns have a mean well above the median.")


@_styled
def outlier_page(data: pd.DataFrame) -> Figure:
    table = stats.outlier_summary(data)
    rows = [
        [_label(column), _fmt(r["Q1"], year=_is_year(column)), _fmt(r["Q3"], year=_is_year(column)), _fmt(r["IQR"]),
         _fmt(r["upper fence"], year=_is_year(column)), _fmt(r["IQR outliers"]), f"{r['IQR outliers %']:.1%}",
         _fmt(r["z-score outliers"]), _fmt(r["max"], year=_is_year(column))]
        for column, r in table.iterrows()
    ]
    figure = plt.figure(figsize=PAGE_SIZE)
    grid = figure.add_gridspec(2, 4, height_ratios=[1.25, 1])
    table_axis = figure.add_subplot(grid[0, :])
    table_axis.axis("off")
    _draw_table(
        table_axis, rows,
        ["Column", "Q1", "Q3", "IQR", "Upper fence", "IQR outliers", "% of rows", "|z| > 3", "Max"],
        column_widths=[0.26, 0.08, 0.08, 0.08, 0.1, 0.11, 0.09, 0.09, 0.08],
        font_size=8.5, row_height=0.098,
    )
    for i, column in enumerate([MINIMUM_NIGHTS_COLUMN, NUMBER_OF_REVIEWS_COLUMN,
                                REVIEWS_PER_MONTH_COLUMN, "calculated host listings count"]):
        axis = figure.add_subplot(grid[1, i])
        values = pd.to_numeric(data[column], errors="coerce").dropna()
        axis.boxplot(values, vert=True, widths=0.5, patch_artist=True,
                     boxprops=dict(facecolor="#cce3fd", edgecolor=BLUE),
                     medianprops=dict(color=INK), whiskerprops=dict(color=BLUE), capprops=dict(color=BLUE),
                     flierprops=dict(marker="o", markersize=2.5, markerfacecolor=ORANGE,
                                     markeredgecolor="none", alpha=0.35))
        axis.set_yscale("symlog", linthresh=1)
        axis.set_xticks([])
        axis.set_title(_label(column), fontsize=9.5)
    return _finish(figure, "Outliers",
                   "IQR rule: a value is an outlier beyond Q3 + 1.5 × IQR (or below Q1 − 1.5 × IQR). Box plots use a log scale.")


@_styled
def correlation_page(data: pd.DataFrame) -> Figure:
    matrix = stats.correlation_matrix(data)
    labels = [_label(c) for c in matrix.columns]
    figure, axis = plt.subplots(figsize=PAGE_SIZE)
    image = axis.imshow(matrix.to_numpy(), cmap=DIVERGING, vmin=-1, vmax=1)
    axis.set_xticks(range(len(labels)), labels, rotation=35, ha="right")
    axis.set_yticks(range(len(labels)), labels)
    axis.grid(False)
    for i in range(len(labels)):
        for j in range(len(labels)):
            value = matrix.iat[i, j]
            axis.text(j, i, f"{value:.2f}", ha="center", va="center", fontsize=8,
                      color="white" if abs(value) > 0.6 else INK)
    colorbar = figure.colorbar(image, ax=axis, fraction=0.03, pad=0.02)
    colorbar.outline.set_visible(False)
    return _finish(figure, "Correlation Matrix",
                   "Pearson correlation. Price moves only with service fee (r = 1.00); review count and reviews per month are related (r = 0.62).")


def _coefficient_rows(result: stats.RegressionResult) -> list[list[str]]:
    return [
        [name, f"{r['estimate']:,.4f}", f"{r['std error']:,.4f}", f"{r['t value']:,.1f}"]
        for name, r in result.coefficients.iterrows()
    ]


@_styled
def fee_regression_page(data: pd.DataFrame, result: stats.RegressionResult) -> Figure:
    figure, axis = plt.subplots(figsize=PAGE_SIZE)
    points = _sample(data[[PRICE_COLUMN, SERVICE_FEE_COLUMN]].dropna())
    axis.scatter(points[PRICE_COLUMN], points[SERVICE_FEE_COLUMN], s=6, color=BLUE, alpha=0.35, linewidths=0)
    x = np.array([points[PRICE_COLUMN].min(), points[PRICE_COLUMN].max()])
    intercept, slope = result.coefficients["estimate"]
    axis.plot(x, intercept + slope * x, color=ORANGE, linewidth=2, label=result.equation(3))
    axis.set_xlabel("Nightly price ($)")
    axis.set_ylabel("Service fee ($)")
    axis.legend(loc="upper left", fontsize=10)
    axis.text(0.98, 0.04, f"R² = {result.r_squared:.4f}   ·   n = {result.observations:,}",
              transform=axis.transAxes, ha="right", fontsize=10, color=INK_SECONDARY)
    return _finish(figure, "Regression 1: Service Fee on Price",
                   "The service fee is a fixed 20% of the nightly price, so it carries no information of its own.")


@_styled
def reviews_regression_page(data: pd.DataFrame, result: stats.RegressionResult) -> Figure:
    figure, (scatter_axis, table_axis) = plt.subplots(1, 2, figsize=PAGE_SIZE, gridspec_kw={"width_ratios": [1.3, 1]})
    points = _sample(pd.DataFrame({"actual": result.actual, "fitted": result.fitted}))
    scatter_axis.scatter(points["fitted"], points["actual"], s=6, color=BLUE, alpha=0.35, linewidths=0)
    limit = float(np.quantile(points["actual"], 0.995))
    scatter_axis.plot([0, limit], [0, limit], color=ORANGE, linewidth=1.6, label="perfect prediction")
    scatter_axis.set_xlim(0, limit)
    scatter_axis.set_ylim(0, limit)
    scatter_axis.set_xlabel("Predicted reviews per month")
    scatter_axis.set_ylabel("Actual reviews per month")
    scatter_axis.legend(loc="upper left")
    table_axis.axis("off")
    _draw_table(table_axis, _coefficient_rows(result), ["Term", "Estimate", "Std error", "t value"],
                column_widths=[0.42, 0.2, 0.2, 0.18], font_size=9, row_height=0.07)
    table_axis.text(0, 0.55, (
        f"R² = {result.r_squared:.3f}   ·   RMSE = {result.rmse:.2f}\n"
        f"n = {result.observations:,} listings\n\n"
        "Each additional review adds about 0.02 reviews\n"
        "per month; each extra required night removes\n"
        "about 0.01. The model explains about 40% of\n"
        "the variation in review activity."
    ), fontsize=10, color=INK, transform=table_axis.transAxes, va="top")
    return _finish(figure, "Regression 2: Reviews per Month",
                   "Reviews per month on number of reviews, minimum nights and availability (multiple linear regression).")


@_styled
def price_regression_page(data: pd.DataFrame, result: stats.RegressionResult) -> Figure:
    figure, (table_axis, chart_axis) = plt.subplots(1, 2, figsize=PAGE_SIZE, gridspec_kw={"width_ratios": [1.25, 1]})
    table_axis.axis("off")
    _draw_table(table_axis, _coefficient_rows(result), ["Term", "Estimate", "Std error", "t value"],
                column_widths=[0.5, 0.18, 0.17, 0.15], font_size=8, row_height=0.058)
    groups = stats.price_by_group(data, "neighbourhood group")
    chart_axis.barh([g.title() for g in groups.index][::-1], groups["mean"][::-1], color=BLUE, height=0.6)
    for y, value in enumerate(groups["mean"][::-1]):
        chart_axis.text(value + 8, y, f"${value:,.0f}", va="center", fontsize=9, color=INK_SECONDARY)
    chart_axis.set_xlim(0, groups["mean"].max() * 1.18)
    chart_axis.set_title("Average price by borough", fontsize=10)
    chart_axis.grid(axis="x")
    chart_axis.grid(axis="y", visible=False)
    chart_axis.text(0, -0.16, (
        f"R² = {result.r_squared:.4f}: room type, borough, reviews, minimum stay,\n"
        "availability, host size and building age together explain\n"
        "almost none of the variation in price."
    ), transform=chart_axis.transAxes, fontsize=9.5, color=INK, va="top")
    return _finish(figure, "Regression 3: Price on Listing Features",
                   "Baselines: entire home/apt and Manhattan. Every effect is a few dollars on a ~\\$625 average price.")


def create_statistics_report(data: pd.DataFrame, output_path: str | Path | None = None) -> Path:
    """Write the statistical analysis PDF and return its path."""
    output_path = Path(output_path or STATISTICS_REPORT_PATH)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    regressions = stats.project_regressions(data)
    pages = (
        ("Summary statistics", lambda: summary_page(data)),
        ("Distributions", lambda: distribution_page(data)),
        ("Outliers", lambda: outlier_page(data)),
        ("Correlation matrix", lambda: correlation_page(data)),
        ("Regression: service fee", lambda: fee_regression_page(data, regressions["service fee ~ price"])),
        ("Regression: reviews per month", lambda: reviews_regression_page(data, regressions["reviews per month ~ activity"])),
        ("Regression: price", lambda: price_regression_page(data, regressions["price ~ listing features"])),
    )
    with PdfPages(output_path) as pdf:
        for title, make_page in pages:
            print(f"Creating statistics page: {title}", flush=True)
            figure = make_page()
            try:
                pdf.savefig(figure, dpi=200)
            finally:
                plt.close(figure)
    return output_path
