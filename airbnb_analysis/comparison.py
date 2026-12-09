"""Compare the original Airbnb data with the cleaned data, as a PDF and as HTML tables."""

import html
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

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
from .palette import BABU_DARK, TEXT_ACCENT

PAGE_SIZE = (11, 8.5)
# Cleaned columns in Babu teal, changes in dark Rausch (both carry white header text).
CLEANED_COLOR = BABU_DARK
HEADER_COLOR = "#ebebeb"
CLEANED_FILL = "#e6f5f3"
CLEANED_FILL_ALT = "#d4eeea"
CHANGE_COLOR = TEXT_ACCENT
CHANGE_FILL = "#fff0f0"
CHANGE_FILL_ALT = "#ffe0e0"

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


@dataclass
class ComparisonTable:
    """One table of the comparison, drawn into the PDF and the HTML report alike."""

    title: str
    subtitle: str
    headers: list[str]
    rows: list[list[str]]
    cleaned_columns: tuple[int, ...] = ()
    change_columns: tuple[int, ...] = ()
    highlight_rows: tuple[int, ...] = ()  # 0-based row indexes to tint as changed
    column_widths: list[float] | None = None
    font_size: float = 9
    wrap: dict[int, int] = field(default_factory=dict)  # PDF only: column -> characters per line


def _overview_table(
    original: pd.DataFrame,
    cleaned: pd.DataFrame,
    deduplicated: pd.DataFrame,
) -> ComparisonTable:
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

    return ComparisonTable(
        "Original vs. Cleaned Data",
        "Comparison of the dataset as downloaded with the dataset after cleaning.",
        ["Measure", "Original", "Cleaned", "Change"], rows,
        cleaned_columns=(2,), change_columns=(3,),
        column_widths=[0.34, 0.2, 0.26, 0.2], font_size=11,
    )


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
    if "neighbourhood" in original_name.lower():
        changes.append("US spelling (neighbourhood → neighborhood)")
    return ", ".join(changes) or "normalized"


def _column_names_table(
    original_raw: pd.DataFrame,
    original: pd.DataFrame,
    cleaned: pd.DataFrame,
) -> ComparisonTable:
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
    return ComparisonTable(
        "Original vs. Cleaned Column Names",
        f"{renamed} of {len(original_raw.columns)} original column names were "
        "changed; highlighted rows differ from the original.",
        ["Original column name", "Cleaned column name", "What changed"], rows,
        cleaned_columns=(1,),
        highlight_rows=tuple(i for i, row in enumerate(rows) if row[2] != "unchanged"),
        column_widths=[0.32, 0.32, 0.36], font_size=8.5,
    )


def _column_table(
    original_raw: pd.DataFrame,
    original: pd.DataFrame,
    cleaned: pd.DataFrame,
) -> ComparisonTable:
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

    return ComparisonTable(
        "Column-by-Column Comparison",
        "Names, data types, missing values, and distinct values before and after cleaning.",
        ["Original name", "Cleaned name", "Original type", "Cleaned type",
         "Missing (orig.)", "Missing (clean)", "Distinct (orig.)", "Distinct (clean)"], rows,
        cleaned_columns=(1, 3, 5, 7),
        column_widths=[0.19, 0.19, 0.1, 0.1, 0.105, 0.105, 0.105, 0.105], font_size=7.5,
    )


def _statistics_table(original: pd.DataFrame, cleaned: pd.DataFrame) -> ComparisonTable:
    """Compare summary statistics for the main numeric columns."""
    rows = []
    for column in STATISTIC_COLUMNS:
        if column not in original.columns or column not in cleaned.columns:
            continue
        before = _to_numbers(original, column)
        after = _to_numbers(cleaned, column)
        for label in ("count", "mean", "median", "min", "max"):
            original_value = getattr(before, label)()
            cleaned_value = getattr(after, label)()
            rows.append([
                column if label == "count" else "",
                label,
                _format_number(original_value),
                _format_number(cleaned_value),
                _format_change(original_value, cleaned_value),
            ])

    return ComparisonTable(
        "Numeric Summary Statistics",
        "Original price and service fee text (e.g. \"$966 \") is converted to numbers "
        "so both datasets can be compared.",
        ["Column", "Statistic", "Original", "Cleaned", "Change"], rows,
        cleaned_columns=(3,), change_columns=(4,),
        column_widths=[0.26, 0.14, 0.2, 0.2, 0.2], font_size=7.5,
    )


def _category_tables(original: pd.DataFrame, cleaned: pd.DataFrame) -> list[ComparisonTable]:
    """How category labels were normalized: one table per category column."""
    tables = []
    for column in (BOROUGH_COLUMN, ROOM_TYPE_COLUMN):
        if column not in original.columns or column not in cleaned.columns:
            continue
        before = original[column].fillna("(missing)").value_counts()
        after = cleaned[column].fillna("(missing)").value_counts()
        rows = []
        for index in range(max(len(before), len(after))):
            rows.append([
                str(before.index[index]) if index < len(before) else "",
                f"{before.iloc[index]:,}" if index < len(before) else "",
                str(after.index[index]) if index < len(after) else "",
                f"{after.iloc[index]:,}" if index < len(after) else "",
            ])
        tables.append(ComparisonTable(
            f"'{column}'", "",
            ["Original value", "Count", "Cleaned value", "Count"], rows,
            cleaned_columns=(2, 3), column_widths=[0.35, 0.15, 0.35, 0.15],
        ))
    return tables


def _change_log_table(change_log: pd.DataFrame) -> ComparisonTable:
    """Every cleaning step with the rows it deleted and values it updated."""
    rows = [
        [r["step"], f"{r['rows deleted']:,}" if r["rows deleted"] else "",
         f"{r['values updated']:,}" if r["values updated"] else "", r["detail"]]
        for _, r in change_log.iterrows()
    ]
    total_deleted = int(change_log["rows deleted"].sum())
    return ComparisonTable(
        "Records Deleted and Updated",
        f"Every cleaning step, in order. {total_deleted:,} rows deleted in total; "
        "updated values are cells changed, filled, or set to missing.",
        ["Cleaning step", "Rows deleted", "Values updated", "Detail"], rows,
        change_columns=(1, 2), column_widths=[0.3, 0.09, 0.1, 0.51], font_size=7,
        wrap={0: 42, 3: 78},
    )


def comparison_tables(
    original_data: pd.DataFrame,
    cleaned_data: pd.DataFrame,
    change_log: pd.DataFrame | None = None,
) -> list[tuple[str, list[ComparisonTable]]]:
    """Every section of the comparison, in report order, as (section name, tables).

    Most sections hold one table; the category section holds one per category column.
    """
    original = clean_column_names(original_data)
    deduplicated = original_data.drop_duplicates()
    sections = [("Overview", [_overview_table(original, cleaned_data, deduplicated)])]
    if change_log is not None:
        sections.append(("Records deleted and updated", [_change_log_table(change_log)]))
    sections += [
        ("Column names", [_column_names_table(original_data, original, cleaned_data)]),
        ("Column comparison", [_column_table(original_data, original, cleaned_data)]),
        ("Numeric statistics", [_statistics_table(original, cleaned_data)]),
    ]
    categories = _category_tables(original, cleaned_data)
    if categories:
        sections.append(("Category labels", categories))
    return sections


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #
def _draw_comparison_table(axis: plt.Axes, table: ComparisonTable, row_height: float) -> None:
    rows = [
        [textwrap.fill(cell, table.wrap[i]) if i in table.wrap else cell for i, cell in enumerate(row)]
        for row in table.rows
    ]
    _draw_table(axis, rows, table.headers, column_widths=table.column_widths,
                font_size=table.font_size, row_height=row_height,
                cleaned_columns=table.cleaned_columns, change_columns=table.change_columns)
    drawn = axis.tables[0]
    for row_index in table.highlight_rows:
        for column_index in range(len(table.headers)):
            if column_index not in table.cleaned_columns:
                drawn[row_index + 1, column_index].set_facecolor("#fff4d6")


def _table_page(table: ComparisonTable) -> Figure:
    """One full-page table under a title."""
    figure, axis = _new_page(table.title, table.subtitle)
    # Short tables keep a comfortable row height; long ones fill the page.
    row_height = 0.065 if len(table.rows) <= 12 else 0.95 / (len(table.rows) + 1)
    _draw_comparison_table(axis, table, row_height)
    return figure


def _category_page(tables: list[ComparisonTable]) -> Figure:
    """Category tables side by side on one page."""
    figure, axes = plt.subplots(1, len(tables), figsize=PAGE_SIZE, squeeze=False)
    figure.suptitle("Category Labels Before and After Cleaning", fontsize=16, fontweight="bold")
    for axis, table in zip(axes[0], tables):
        axis.axis("off")
        axis.set_title(table.title, fontsize=12, loc="left")
        _draw_comparison_table(axis, table, min(0.06, 0.9 / (len(table.rows) + 1)))
    figure.tight_layout()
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
    output_path = Path(output_path or COMPARISON_REPORT_PATH)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with PdfPages(output_path) as pdf:
        for name, tables in comparison_tables(original_data, cleaned_data, change_log):
            print(f"Creating comparison page: {name}", flush=True)
            figure = _category_page(tables) if name == "Category labels" else _table_page(tables[0])
            try:
                pdf.savefig(figure)
            finally:
                plt.close(figure)

    return output_path


# --------------------------------------------------------------------------- #
# HTML
# --------------------------------------------------------------------------- #
def _html_table(table: ComparisonTable) -> str:
    def cell_class(index: int) -> str:
        if index in table.cleaned_columns:
            return ' class="cleaned"'
        if index in table.change_columns:
            return ' class="change"'
        return ""

    header = "".join(f"<th{cell_class(i)}>{html.escape(h)}</th>" for i, h in enumerate(table.headers))
    body = []
    for row_index, row in enumerate(table.rows):
        row_class = ' class="highlight"' if row_index in table.highlight_rows else ""
        cells = "".join(f"<td{cell_class(i)}>{html.escape(c)}</td>" for i, c in enumerate(row))
        body.append(f"<tr{row_class}>{cells}</tr>")
    return (f'<div class="table-wrap"><table class="comparison"><thead><tr>{header}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def comparison_html(sections: list[tuple[str, list[ComparisonTable]]], anchor_prefix: str = "cleaning") -> tuple[str, str]:
    """HTML for the comparison: (navigation links, card sections)."""
    nav, cards = [], []
    for index, (name, tables) in enumerate(sections, start=1):
        anchor = f"{anchor_prefix}-{index}"
        nav.append(f'<a href="#{anchor}">{html.escape(name)}</a>')
        if len(tables) == 1:
            table = tables[0]
            heading = f"<h2>{html.escape(table.title)}</h2>"
            if table.subtitle:
                heading += f'<p class="subtitle">{html.escape(table.subtitle)}</p>'
            content = heading + _html_table(table)
        else:
            content = "<h2>Category Labels Before and After Cleaning</h2>" + '<div class="side-by-side">' + "".join(
                f"<div><h3>{html.escape(t.title)}</h3>{_html_table(t)}</div>" for t in tables
            ) + "</div>"
        cards.append(f'<section id="{anchor}"><div class="card">{content}</div></section>')
    return "".join(nav), "\n".join(cards)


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
