"""Create a PDF that compares the original Airbnb data with the cleaned data."""

from pathlib import Path
import textwrap

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure

from .cleaning import clean_airbnb_data_with_log, clean_column_names
from .config import (
    AVAILABILITY_COLUMN,
    BOROUGH_COLUMN,
    CLEAN_DATA_PATH,
    COMPARISON_REPORT_PATH,
    CURRENCY_COLUMNS,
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
CLEANED_FILL = "#eaf2fb"
CLEANED_FILL_ALT = "#dbe8f6"
CHANGE_COLOR = "#d9822b"
CHANGE_FILL = "#fdf0e2"
CHANGE_FILL_ALT = "#f9e3cc"

STATISTIC_COLUMNS = (
    PRICE_COLUMN,
    SERVICE_FEE_COLUMN,
    MINIMUM_NIGHTS_COLUMN,
    AVAILABILITY_COLUMN,
    NUMBER_OF_REVIEWS_COLUMN,
    REVIEWS_PER_MONTH_COLUMN,
    REVIEW_RATING_COLUMN,
)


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
    cleaned_columns: tuple[int, ...] = (),
    change_columns: tuple[int, ...] = (),
) -> None:
    """Draw a styled table at the top of an axis.

    Columns listed in ``cleaned_columns`` and ``change_columns`` are tinted so
    cleaned values and changes stand out.
    """
    table = axis.table(
        cellText=rows,
        colLabels=headers,
        colWidths=column_widths,
        loc="upper center",
        cellLoc="left",
    )
    table.auto_set_font_size(False)
    table.set_fontsize(font_size)
    for (row, column), cell in table.get_celld().items():
        cell.set_height(row_height)
        cell.set_edgecolor("#cccccc")
        if column in cleaned_columns:
            colors = (CLEANED_COLOR, CLEANED_FILL, CLEANED_FILL_ALT)
        elif column in change_columns:
            colors = (CHANGE_COLOR, CHANGE_FILL, CHANGE_FILL_ALT)
        else:
            colors = None
        if row == 0:
            cell.set_facecolor(colors[0] if colors else HEADER_COLOR)
            cell.set_text_props(fontweight="bold",
                                color="white" if colors else "black")
        elif colors:
            cell.set_facecolor(colors[2] if row % 2 == 0 else colors[1])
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
        cleaned_columns=(2,),
        change_columns=(3,),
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
        cleaned_columns=(1,),
    )
    table = axis.tables[0]
    for row_index, row in enumerate(rows, start=1):
        if row[2] != "unchanged":
            for column_index in (0, 2):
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
        cleaned_columns=(1, 3, 5, 7),
    )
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
        cleaned_columns=(3,),
        change_columns=(4,),
    )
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
            cleaned_columns=(2, 3),
        )
    figure.tight_layout()
    return figure


def _change_log_page(change_log: pd.DataFrame) -> Figure:
    """List every cleaning step with the rows it deleted and values it updated."""
    rows = [
        [textwrap.fill(r["step"], 42), f"{r['rows deleted']:,}" if r["rows deleted"] else "",
         f"{r['values updated']:,}" if r["values updated"] else "", textwrap.fill(r["detail"], 78)]
        for _, r in change_log.iterrows()
    ]
    total_deleted = int(change_log["rows deleted"].sum())
    figure, axis = _new_page(
        "Records Deleted and Updated",
        f"Every cleaning step, in order. {total_deleted:,} rows deleted in total; "
        "updated values are cells changed, filled, or set to missing.",
    )
    _draw_table(
        axis,
        rows,
        ["Cleaning step", "Rows deleted", "Values updated", "Detail"],
        column_widths=[0.3, 0.09, 0.1, 0.51],
        font_size=7,
        row_height=0.95 / (len(rows) + 1),
        change_columns=(1, 2),
    )
    return figure


def create_comparison_report(
    original_data: pd.DataFrame,
    cleaned_data: pd.DataFrame,
    output_path: str | Path | None = None,
    change_log: pd.DataFrame | None = None,
) -> Path:
    """Create a PDF comparing the original dataset with the cleaned dataset.

    ``change_log`` (from clean_airbnb_data_with_log) adds a page listing the
    rows deleted and values updated by each cleaning step.
    """
    if output_path is None:
        output_path = COMPARISON_REPORT_PATH

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    original = clean_column_names(original_data)
    deduplicated = original_data.drop_duplicates()

    pages = (
        ("Overview", lambda: _overview_page(original, cleaned_data, deduplicated)),
        ("Records deleted and updated",
         lambda: _change_log_page(change_log) if change_log is not None else None),
        ("Column names",
         lambda: _column_names_page(original_data, original, cleaned_data)),
        ("Column comparison",
         lambda: _column_page(original_data, original, cleaned_data)),
        ("Numeric statistics", lambda: _statistics_page(original, cleaned_data)),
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
    raw = _read_saved_csv(RAW_DATA_PATH)
    report_path = create_comparison_report(
        raw,
        _read_saved_csv(CLEAN_DATA_PATH),
        change_log=clean_airbnb_data_with_log(raw)[1],
    )
    print(f"Comparison report saved to: {report_path}")
