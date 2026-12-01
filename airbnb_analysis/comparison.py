"""Create a PDF that compares the original Airbnb data with the cleaned data."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure

from .cleaning import clean_column_names
from .config import (
    AVAILABILITY_COLUMN,
    BOROUGH_COLUMN,
    CLEAN_DATA_PATH,
    COMPARISON_REPORT_PATH,
    CURRENCY_COLUMNS,
    DATA_COLLECTION_END_DATE,
    LAST_REVIEW_COLUMN,
    MINIMUM_NIGHTS_COLUMN,
    NUMBER_OF_REVIEWS_COLUMN,
    PRICE_COLUMN,
    RAW_DATA_PATH,
    REVIEW_RATING_COLUMN,
    REVIEWS_PER_MONTH_COLUMN,
    ROOM_TYPE_COLUMN,
    SERVICE_FEE_COLUMN,
)

PAGE_SIZE = (11, 8.5)
ORIGINAL_COLOR = "#8c8c8c"
CLEANED_COLOR = "#1f77b4"
HEADER_COLOR = "#dde6f0"

STATISTIC_COLUMNS = (
    PRICE_COLUMN,
    SERVICE_FEE_COLUMN,
    MINIMUM_NIGHTS_COLUMN,
    AVAILABILITY_COLUMN,
    NUMBER_OF_REVIEWS_COLUMN,
    REVIEWS_PER_MONTH_COLUMN,
    REVIEW_RATING_COLUMN,
)
VALID_RANGES = {
    MINIMUM_NIGHTS_COLUMN: (1, 365),
    AVAILABILITY_COLUMN: (0, 365),
}


def _to_numbers(data: pd.DataFrame, column: str) -> pd.Series:
    """Read a column as numbers, removing currency symbols from price fields."""
    values = data[column]
    if column in CURRENCY_COLUMNS and not pd.api.types.is_numeric_dtype(values):
        values = values.astype("string").str.replace(r"[$,\s]", "", regex=True)
    return pd.to_numeric(values, errors="coerce")


def _format_number(value: float, decimals: int = 2) -> str:
    """Format a number for a table cell, showing missing values as a dash."""
    if pd.isna(value):
        return "–"
    if float(value).is_integer():
        return f"{value:,.0f}"
    return f"{value:,.{decimals}f}"


def _format_change(original: float, cleaned: float) -> str:
    """Describe the signed difference between an original and cleaned value."""
    if pd.isna(original) or pd.isna(cleaned):
        return "–"
    difference = cleaned - original
    if difference == 0:
        return "no change"
    sign = "+" if difference > 0 else "−"
    return f"{sign}{_format_number(abs(difference))}"


def _new_page(title: str, subtitle: str | None = None) -> tuple[Figure, plt.Axes]:
    """Create a landscape page with a title and an empty axis for a table."""
    figure = plt.figure(figsize=PAGE_SIZE)
    figure.suptitle(title, fontsize=16, fontweight="bold", x=0.05, ha="left", y=0.96)
    if subtitle:
        figure.text(0.05, 0.915, subtitle, fontsize=10, color="#555555")
    axis = figure.add_axes((0.05, 0.05, 0.9, 0.84))
    axis.axis("off")
    return figure, axis


def _draw_table(
    axis: plt.Axes,
    rows: list[list[str]],
    headers: list[str],
    column_widths: list[float] | None = None,
    font_size: float = 9,
    row_height: float = 0.04,
) -> None:
    """Draw a styled table at the top of an axis."""
    table = axis.table(
        cellText=rows,
        colLabels=headers,
        colWidths=column_widths,
        loc="upper center",
        cellLoc="left",
    )
    table.auto_set_font_size(False)
    table.set_fontsize(font_size)
    for (row, _), cell in table.get_celld().items():
        cell.set_height(row_height)
        cell.set_edgecolor("#cccccc")
        if row == 0:
            cell.set_facecolor(HEADER_COLOR)
            cell.set_text_props(fontweight="bold")
        elif row % 2 == 0:
            cell.set_facecolor("#f7f7f7")


def _overview_page(
    original: pd.DataFrame,
    cleaned: pd.DataFrame,
    deduplicated: pd.DataFrame,
) -> Figure:
    """Summarize row, column, duplicate, and missing-value totals."""
    original_columns = set(original.columns)
    cleaned_columns = set(cleaned.columns)
    dropped = sorted(original_columns - cleaned_columns)
    added = sorted(cleaned_columns - original_columns)
    original_missing = int(original.isna().sum().sum())
    cleaned_missing = int(cleaned.isna().sum().sum())

    rows = [
        ["Rows", f"{len(original):,}", f"{len(cleaned):,}",
         _format_change(len(original), len(cleaned))],
        ["Columns", f"{original.shape[1]:,}", f"{cleaned.shape[1]:,}",
         _format_change(original.shape[1], cleaned.shape[1])],
        ["Exact duplicate rows", f"{len(original) - len(deduplicated):,}",
         f"{int(cleaned.duplicated().sum()):,}", "removed"],
        ["Missing cells", f"{original_missing:,}", f"{cleaned_missing:,}",
         _format_change(original_missing, cleaned_missing)],
        ["Missing cells (%)",
         f"{original_missing / original.size:.2%}",
         f"{cleaned_missing / cleaned.size:.2%}", ""],
        ["Columns dropped", "", ", ".join(dropped) or "none", ""],
        ["Columns added", "", ", ".join(added) or "none", ""],
    ]

    for column in (BOROUGH_COLUMN, ROOM_TYPE_COLUMN):
        if column in original.columns and column in cleaned.columns:
            rows.append([
                f"Distinct '{column}' values",
                f"{original[column].nunique():,}",
                f"{cleaned[column].nunique():,}",
                _format_change(original[column].nunique(), cleaned[column].nunique()),
            ])

    figure, axis = _new_page(
        "Original vs. Cleaned Data",
        "Comparison of the dataset as downloaded with the dataset after cleaning.",
    )
    _draw_table(
        axis,
        rows,
        ["Measure", "Original", "Cleaned", "Change"],
        column_widths=[0.34, 0.2, 0.26, 0.2],
        font_size=11,
        row_height=0.065,
    )
    return figure


def _describe_name_change(original_name: str, cleaned_name: str) -> str:
    """Explain how column-name normalization changed a single name."""
    if original_name == cleaned_name:
        return "unchanged"

    changes = []
    if original_name != original_name.lower():
        changes.append("lowercased")
    if "_" in original_name:
        changes.append("underscores → spaces")
    if original_name != original_name.strip():
        changes.append("surrounding spaces removed")
    other_symbols = sorted(
        {character for character in original_name.strip()
         if not character.isalnum() and character not in " _"}
    )
    if other_symbols:
        changes.append(f"symbols {' '.join(other_symbols)} → spaces")
    return ", ".join(changes) or "normalized"


def _column_names_page(
    original_raw: pd.DataFrame,
    original: pd.DataFrame,
    cleaned: pd.DataFrame,
) -> Figure:
    """List each original column name next to its cleaned name."""
    rows = []
    for raw_name, normalized_name in zip(original_raw.columns, original.columns):
        raw_name = str(raw_name)
        if normalized_name in cleaned.columns:
            rows.append([raw_name, normalized_name,
                         _describe_name_change(raw_name, normalized_name)])
        else:
            rows.append([raw_name, "(dropped)", "column removed during cleaning"])
    for column in cleaned.columns:
        if column not in original.columns:
            rows.append(["(new)", column, "column added during cleaning"])

    renamed = sum(
        row[2] != "unchanged" and not row[2].startswith("column") for row in rows
    )
    figure, axis = _new_page(
        "Original vs. Cleaned Column Names",
        f"{renamed} of {len(original_raw.columns)} original column names were "
        "changed; highlighted rows differ from the original.",
    )
    _draw_table(
        axis,
        rows,
        ["Original column name", "Cleaned column name", "What changed"],
        column_widths=[0.32, 0.32, 0.36],
        font_size=8.5,
        row_height=0.95 / (len(rows) + 1),
    )
    table = axis.tables[0]
    for row_index, row in enumerate(rows, start=1):
        if row[2] != "unchanged":
            for column_index in range(3):
                table[row_index, column_index].set_facecolor("#fff4d6")
    return figure


def _column_page(
    original_raw: pd.DataFrame,
    original: pd.DataFrame,
    cleaned: pd.DataFrame,
) -> Figure:
    """Compare each column's name, type, missing values, and distinct values."""
    raw_names = dict(zip(original.columns, original_raw.columns))
    all_columns = list(original.columns) + [
        column for column in cleaned.columns if column not in original.columns
    ]

    rows = []
    for column in all_columns:
        in_original = column in original.columns
        in_cleaned = column in cleaned.columns
        rows.append([
            str(raw_names.get(column, "(new)")),
            column if in_cleaned else "(dropped)",
            str(original[column].dtype) if in_original else "–",
            str(cleaned[column].dtype) if in_cleaned else "–",
            f"{int(original[column].isna().sum()):,}" if in_original else "–",
            f"{int(cleaned[column].isna().sum()):,}" if in_cleaned else "–",
            f"{original[column].nunique():,}" if in_original else "–",
            f"{cleaned[column].nunique():,}" if in_cleaned else "–",
        ])

    figure, axis = _new_page(
        "Column-by-Column Comparison",
        "Names, data types, missing values, and distinct values before and after cleaning.",
    )
    _draw_table(
        axis,
        rows,
        ["Original name", "Cleaned name", "Original type", "Cleaned type",
         "Missing (orig.)", "Missing (clean)", "Distinct (orig.)", "Distinct (clean)"],
        column_widths=[0.19, 0.19, 0.1, 0.1, 0.105, 0.105, 0.105, 0.105],
        font_size=7.5,
        row_height=0.95 / (len(rows) + 1),
    )
    return figure


def _missing_values_page(original: pd.DataFrame, cleaned: pd.DataFrame) -> Figure:
    """Plot missing values per column for both datasets."""
    columns = [
        column for column in dict.fromkeys([*original.columns, *cleaned.columns])
        if (column in original.columns and original[column].isna().any())
        or (column in cleaned.columns and cleaned[column].isna().any())
    ]
    original_missing = np.array([
        original[column].isna().sum() if column in original.columns else 0
        for column in columns
    ])
    cleaned_missing = np.array([
        cleaned[column].isna().sum() if column in cleaned.columns else 0
        for column in columns
    ])

    figure, axis = plt.subplots(figsize=PAGE_SIZE)
    positions = np.arange(len(columns))
    bar_height = 0.4
    axis.barh(positions - bar_height / 2, original_missing, bar_height,
              label="Original", color=ORIGINAL_COLOR)
    axis.barh(positions + bar_height / 2, cleaned_missing, bar_height,
              label="Cleaned", color=CLEANED_COLOR)
    for position, value in zip(positions, original_missing):
        axis.text(max(value, 1) * 1.08, position - bar_height / 2,
                  f"{value:,}", va="center", fontsize=7, color="#555555")
    for position, value in zip(positions, cleaned_missing):
        if columns[position] in cleaned.columns:
            axis.text(max(value, 1) * 1.08, position + bar_height / 2,
                      f"{value:,}", va="center", fontsize=7, color=CLEANED_COLOR)
    labels = [
        column if column in cleaned.columns else f"{column} (dropped)"
        for column in columns
    ]

    axis.set_xscale("log")
    axis.set_xlim(left=1, right=max(original_missing.max(), cleaned_missing.max()) * 4)
    axis.set(
        title="Missing Values per Column (log scale)",
        xlabel="Number of missing values",
        yticks=positions,
        yticklabels=labels,
    )
    axis.invert_yaxis()
    axis.legend(loc="upper right")
    figure.tight_layout()
    return figure


def _statistics_page(original: pd.DataFrame, cleaned: pd.DataFrame) -> Figure:
    """Compare summary statistics for the main numeric columns."""
    rows = []
    for column in STATISTIC_COLUMNS:
        if column not in original.columns or column not in cleaned.columns:
            continue
        before = _to_numbers(original, column)
        after = _to_numbers(cleaned, column)
        for label, function in (
            ("count", "count"),
            ("mean", "mean"),
            ("median", "median"),
            ("min", "min"),
            ("max", "max"),
        ):
            original_value = getattr(before, function)()
            cleaned_value = getattr(after, function)()
            rows.append([
                column if label == "count" else "",
                label,
                _format_number(original_value),
                _format_number(cleaned_value),
                _format_change(original_value, cleaned_value),
            ])

    figure, axis = _new_page(
        "Numeric Summary Statistics",
        "Original price and service fee text (e.g. \"$966 \") is converted to numbers "
        "so both datasets can be compared.",
    )
    _draw_table(
        axis,
        rows,
        ["Column", "Statistic", "Original", "Cleaned", "Change"],
        column_widths=[0.26, 0.14, 0.2, 0.2, 0.2],
        font_size=7.5,
        row_height=0.95 / (len(rows) + 1),
    )
    return figure


def _range_histogram(
    axis: plt.Axes,
    original: pd.DataFrame,
    cleaned: pd.DataFrame,
    column: str,
) -> None:
    """Overlay original and cleaned histograms for a range-limited column."""
    minimum, maximum = VALID_RANGES[column]
    before = _to_numbers(original, column).dropna()
    after = _to_numbers(cleaned, column).dropna()
    below = int((before < minimum).sum())
    above = int((before > maximum).sum())

    display_upper = max(maximum, before.quantile(0.995))
    bins = np.linspace(min(minimum, before.quantile(0.005)), display_upper, 50)
    axis.hist(before.clip(bins[0], bins[-1]), bins=bins, alpha=0.55,
              color=ORIGINAL_COLOR, label="Original")
    axis.hist(after, bins=bins, histtype="step", linewidth=1.6,
              color=CLEANED_COLOR, label="Cleaned")
    axis.axvspan(minimum, maximum, color="#2ca02c", alpha=0.06,
                 label=f"Valid range ({minimum}–{maximum})")
    axis.set_yscale("log")
    axis.set(
        title=f"{column.title()}\n{below + above:,} out-of-range values set to missing",
        xlabel=f"{column} (outliers shown at the edges)",
        ylabel="Listings (log scale)",
    )
    axis.legend(fontsize=8)


def _review_year_counts(data: pd.DataFrame) -> pd.Series:
    """Count listings by the year of their last review."""
    dates = pd.to_datetime(data[LAST_REVIEW_COLUMN], errors="coerce")
    return dates.dt.year.dropna().astype(int).value_counts().sort_index()


def _changed_values_page(original: pd.DataFrame, cleaned: pd.DataFrame) -> Figure | None:
    """Plot the columns whose values were limited or removed by cleaning."""
    panels = [column for column in VALID_RANGES
              if column in original.columns and column in cleaned.columns]
    has_reviews = (LAST_REVIEW_COLUMN in original.columns
                   and LAST_REVIEW_COLUMN in cleaned.columns)
    if not panels and not has_reviews:
        return None

    panel_count = len(panels) + int(has_reviews)
    figure, axes = plt.subplots(1, panel_count, figsize=PAGE_SIZE, squeeze=False)
    axes = axes[0]
    figure.subplots_adjust(wspace=0.35)
    for axis, column in zip(axes, panels):
        _range_histogram(axis, original, cleaned, column)

    if has_reviews:
        axis = axes[-1]
        before = _review_year_counts(original)
        after = _review_year_counts(cleaned)
        years = before.index.union(after.index)
        before = before.reindex(years, fill_value=0)
        after = after.reindex(years, fill_value=0)
        end_year = pd.Timestamp(DATA_COLLECTION_END_DATE).year
        future = int(before[before.index > end_year].sum())
        positions = np.arange(len(years))
        axis.bar(positions - 0.2, before.values, 0.4,
                 color=ORIGINAL_COLOR, label="Original")
        axis.bar(positions + 0.2, after.values, 0.4,
                 color=CLEANED_COLOR, label="Cleaned")
        axis.set_yscale("log")
        axis.set(
            title=f"Last Review Year\n{future:,} dates after {end_year} removed",
            xlabel="Year",
            ylabel="Listings (log scale)",
            xticks=positions,
            xticklabels=years,
        )
        axis.tick_params(axis="x", labelrotation=60, labelsize=7)
        axis.legend(fontsize=8)

    figure.suptitle("Values Corrected During Cleaning", fontsize=16, fontweight="bold")
    figure.tight_layout()
    return figure


def _category_page(original: pd.DataFrame, cleaned: pd.DataFrame) -> Figure | None:
    """Show how category labels were normalized, side by side."""
    columns = [column for column in (BOROUGH_COLUMN, ROOM_TYPE_COLUMN)
               if column in original.columns and column in cleaned.columns]
    if not columns:
        return None

    figure, axes = plt.subplots(1, len(columns), figsize=PAGE_SIZE, squeeze=False)
    figure.suptitle("Category Labels Before and After Cleaning",
                    fontsize=16, fontweight="bold")
    for axis, column in zip(axes[0], columns):
        axis.axis("off")
        before = original[column].fillna("(missing)").value_counts()
        after = cleaned[column].fillna("(missing)").value_counts()
        row_count = max(len(before), len(after))
        rows = []
        for index in range(row_count):
            rows.append([
                str(before.index[index]) if index < len(before) else "",
                f"{before.iloc[index]:,}" if index < len(before) else "",
                str(after.index[index]) if index < len(after) else "",
                f"{after.iloc[index]:,}" if index < len(after) else "",
            ])
        axis.set_title(f"'{column}'", fontsize=12, loc="left")
        _draw_table(
            axis,
            rows,
            ["Original value", "Count", "Cleaned value", "Count"],
            column_widths=[0.35, 0.15, 0.35, 0.15],
            font_size=9,
            row_height=min(0.06, 0.9 / (row_count + 1)),
        )
    figure.tight_layout()
    return figure


def create_comparison_report(
    original_data: pd.DataFrame,
    cleaned_data: pd.DataFrame,
    output_path: str | Path | None = None,
) -> Path:
    """Create a PDF comparing the original dataset with the cleaned dataset."""
    if output_path is None:
        output_path = COMPARISON_REPORT_PATH

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    original = clean_column_names(original_data)
    deduplicated = original_data.drop_duplicates()

    pages = (
        ("Overview", lambda: _overview_page(original, cleaned_data, deduplicated)),
        ("Column names",
         lambda: _column_names_page(original_data, original, cleaned_data)),
        ("Column comparison",
         lambda: _column_page(original_data, original, cleaned_data)),
        ("Missing values", lambda: _missing_values_page(original, cleaned_data)),
        ("Numeric statistics", lambda: _statistics_page(original, cleaned_data)),
        ("Corrected values", lambda: _changed_values_page(original, cleaned_data)),
        ("Category labels", lambda: _category_page(original, cleaned_data)),
    )

    with PdfPages(output_path) as pdf:
        for title, create_page in pages:
            print(f"Creating comparison page: {title}", flush=True)
            figure = create_page()
            if figure is None:
                continue
            try:
                pdf.savefig(figure)
            finally:
                plt.close(figure)

    return output_path


def _read_saved_csv(path: Path) -> pd.DataFrame:
    """Load a saved CSV without treating names such as 'nan' as missing."""
    return pd.read_csv(path, keep_default_na=False, na_values=[""], low_memory=False)


if __name__ == "__main__":
    report_path = create_comparison_report(
        _read_saved_csv(RAW_DATA_PATH),
        _read_saved_csv(CLEAN_DATA_PATH),
    )
    print(f"Comparison report saved to: {report_path}")
