"""Draw the main Airbnb listing charts with Plotly.

Every ``plot_*`` function returns a ``plotly.graph_objects.Figure``.
``create_visualization_report`` writes all of them twice: as one interactive
HTML page (hover for exact values, zoom into the maps) and as a multi-page PDF
for printing or handing in.
"""

import re
import tempfile
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots

from . import stats
from .analytics import create_report
from .config import (
    AVAILABILITY_COLUMN,
    BOROUGH_COLUMN,
    HOST_LISTING_COUNT_COLUMN,
    LAST_REVIEW_COLUMN,
    LATITUDE_COLUMN,
    LONGITUDE_COLUMN,
    NEIGHBORHOOD_COLUMN,
    PRICE_COLUMN,
    RAW_DATA_PATH,
    REVIEW_RATING_COLUMN,
    REPORT_HTML_PATH,
    REPORT_PATH,
    ROOM_TYPE_COLUMN,
)
from .palette import (
    BASELINE,
    PRIMARY,
    SEQUENTIAL_RAMP,
    BOROUGH_COLORS,
    CONTEXT,
    DIVERGING,
    GRIDLINE,
    INK,
    INK_SECONDARY,
    ACCENT,
    PRICE_BANDS,
    ROOM_TYPE_COLORS,
    SURFACE,
    TEXT_ACCENT,
    entity_color,
    with_alpha,
)

FONT = "Helvetica Neue, Helvetica, Arial, sans-serif"
# Page size in layout pixels; 100 px per inch matches the other 11 x 7 in PDFs.
PAGE_WIDTH, PAGE_HEIGHT = 1100, 700
MAP_SIZE = 900


def _colorscale(colors) -> list[list]:
    """Spread a list of colors evenly over a Plotly colorscale."""
    return [[i / (len(colors) - 1), color] for i, color in enumerate(colors)]


# Small marks on white need their lightest step to stay visible.
VISIBLE_RAMP = SEQUENTIAL_RAMP[3:]

# Degrees of longitude are shorter than degrees of latitude at NYC's latitude.
NYC_ASPECT = 1 / np.cos(np.radians(40.7))
PRICE_TICKS = (50, 100, 200, 400, 800, 1600, 3200)
DOLLAR_TICKS = dict(tickprefix="$", tickformat=",.0f")

_AXIS = dict(
    showline=True,
    linecolor=BASELINE,
    linewidth=0.8,
    ticks="",
    tickfont=dict(size=11, color=INK_SECONDARY),
    title=dict(font=dict(size=12, color=INK_SECONDARY), standoff=10),
    gridcolor=GRIDLINE,
    gridwidth=0.8,
    zeroline=False,
    automargin=True,
)

pio.templates["airbnb"] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, size=12, color=INK),
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        colorway=[PRIMARY, ACCENT],
        xaxis=dict(_AXIS, showgrid=False),
        yaxis=dict(_AXIS, showgrid=True),
        legend=dict(
            orientation="h", x=0, xanchor="left", y=1.02, yanchor="bottom",
            font=dict(size=11), bgcolor="rgba(0,0,0,0)",
        ),
        hoverlabel=dict(
            bgcolor=SURFACE, bordercolor=BASELINE,
            font=dict(family=FONT, size=12, color=INK),
        ),
        margin=dict(l=70, r=40, t=110, b=70),
        bargap=0.38,
    )
)


# --------------------------------------------------------------------------- #
# Shared helpers
# --------------------------------------------------------------------------- #
def _finish(
    figure: go.Figure,
    title: str,
    subtitle: str | None = None,
    width: int = PAGE_WIDTH,
    height: int = PAGE_HEIGHT,
) -> go.Figure:
    """Apply the report style, a left-aligned title and subtitle, and the page size.

    The height is fixed; the width is kept in ``layout.meta`` and only applied
    when exporting the PDF, so the HTML report stretches to the browser window.
    """
    figure.update_layout(
        template="airbnb",
        height=height,
        meta={"page_width": width},
        title=dict(
            text=f"<b>{title}</b>",
            subtitle=dict(text=subtitle or "", font=dict(size=13.5, color=INK_SECONDARY)),
            x=0.035, xanchor="left", y=0.965, yanchor="top",
            font=dict(size=22, color=INK),
        ),
    )
    return figure


def _room_label(value: object) -> str:
    """Format a room type for display."""
    return "Missing" if pd.isna(value) else str(value).capitalize()


def _place_name(value: object) -> str:
    """Capitalize a neighborhood name: 'hell's kitchen' -> "Hell's Kitchen", 'bedford-stuyvesant' -> 'Bedford-Stuyvesant'."""
    return re.sub(r"(^|[\s\-/(])([a-z])", lambda m: m.group(1) + m.group(2).upper(), str(value))


def _require_columns(data: pd.DataFrame, columns: tuple[str, ...]) -> None:
    """Raise a clear error if a chart's input columns are unavailable."""
    missing_columns = [column for column in columns if column not in data.columns]
    if missing_columns:
        raise ValueError(f"Chart requires columns: {', '.join(missing_columns)}")


def _numeric(data: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """The given columns as floats, with rows missing any of them dropped."""
    return data[columns].apply(pd.to_numeric, errors="coerce").dropna().astype(float)


def _log_price_axis(**axis_selector) -> dict:
    """Settings for a log-scale price axis labeled with a few round dollar values."""
    return dict(
        type="log",
        tickvals=PRICE_TICKS,
        ticktext=[f"${tick:,}" for tick in PRICE_TICKS],
        **axis_selector,
    )


def _price_bands(prices: pd.Series) -> tuple[np.ndarray, list[str]]:
    """Split prices into quartiles: each price's band (0-3) and each band's label."""
    edges = prices.quantile([0, 0.25, 0.5, 0.75, 1]).to_numpy()
    bands = np.searchsorted(edges[1:-1], prices.to_numpy(), side="right")
    names = ("Cheapest quarter", "Second quarter", "Third quarter", "Priciest quarter")
    # "&#36;" is a dollar sign: two plain "$" in one label read as a LaTeX formula.
    labels = [f"{name}: &#36;{low:,.0f}–&#36;{high:,.0f}"
              for name, low, high in zip(names, edges[:-1], edges[1:])]
    return bands, labels


def _stepped_colorscale(colors) -> list[list]:
    """A colorscale of flat steps, one per color, for values 0, 1, 2, ..."""
    scale = []
    for index, color in enumerate(colors):
        scale += [[index / len(colors), color], [(index + 1) / len(colors), color]]
    return scale


def _horizontal_bars(labels, values, value_labels, hover_text, colors=PRIMARY) -> go.Figure:
    """Sorted horizontal bars (largest on top) with a direct value label on each."""
    figure = go.Figure(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            width=0.62,
            marker=dict(color=colors, cornerradius=4),
            text=value_labels,
            textposition="outside",
            textfont=dict(size=12, color=INK_SECONDARY),
            cliponaxis=False,
            hovertext=hover_text,
            hovertemplate="%{hovertext}<extra></extra>",
        )
    )
    figure.update_yaxes(autorange="reversed", showgrid=False, showline=False,
                        ticklabelstandoff=10, tickfont=dict(size=13, color=INK))
    figure.update_xaxes(showgrid=True, showline=False, range=[0, max(values) * 1.15])
    return figure


def _hide_map_axes(figure: go.Figure) -> None:
    """Remove axes from a map and give it NYC's true aspect ratio."""
    figure.update_xaxes(visible=False)
    figure.update_yaxes(visible=False, scaleanchor="x", scaleratio=NYC_ASPECT)
    figure.update_layout(margin=dict(l=30, r=30, t=110, b=30))


def _colorbar(title: str, **settings) -> dict:
    """A thin, borderless colorbar."""
    return dict(
        title=dict(text=title, side="right", font=dict(size=11.5, color=INK_SECONDARY)),
        **{"thickness": 10, "len": 0.75, "outlinewidth": 0,
           "tickfont": dict(size=11, color=INK_SECONDARY), **settings},
    )


# --------------------------------------------------------------------------- #
# Charts
# --------------------------------------------------------------------------- #
def plot_price_by_room_type(
    data: pd.DataFrame,
    report: dict[str, pd.DataFrame] | None = None,
) -> go.Figure:
    """Compare median nightly prices for the different room types."""
    if report is None:
        report = create_report(data)

    room_types = report["room types"].sort_values("median_price", ascending=False)
    labels = [_room_label(value) for value in room_types[ROOM_TYPE_COLUMN]]
    prices = room_types["median_price"].to_numpy(dtype=float)
    counts = room_types["listings"].to_numpy()

    figure = _horizontal_bars(
        labels,
        prices,
        [f"${price:,.0f}" for price in prices],
        [f"<b>{label}</b><br>Median ${price:,.0f} per night<br>{count:,} listings"
         for label, price, count in zip(labels, prices, counts)],
        [entity_color(ROOM_TYPE_COLORS, value) for value in room_types[ROOM_TYPE_COLUMN]],
    )
    figure.update_xaxes(title_text="Median price per night", **DOLLAR_TICKS)
    return _finish(figure, "Median Nightly Price by Room Type",
                   "Half of the listings of each room type cost less than this.")


def plot_listings_by_borough(
    data: pd.DataFrame,
    report: dict[str, pd.DataFrame] | None = None,
) -> go.Figure:
    """Compare the number of listings in each borough."""
    if report is None:
        report = create_report(data)

    boroughs = report["boroughs"].sort_values("listings", ascending=False)
    labels = list(boroughs[BOROUGH_COLUMN].fillna("Missing").astype(str).str.title())
    counts = boroughs["listings"].to_numpy(dtype=float)
    shares = counts / counts.sum()
    medians = boroughs["median_price"].to_numpy(dtype=float)

    figure = _horizontal_bars(
        labels,
        counts,
        [f"{count:,.0f}  ({share:.0%})" for count, share in zip(counts, shares)],
        [f"<b>{label}</b><br>{count:,.0f} listings ({share:.1%})<br>"
         f"Median ${median:,.0f} per night"
         for label, count, share, median in zip(labels, counts, shares, medians)],
        [entity_color(BOROUGH_COLORS, value) for value in boroughs[BOROUGH_COLUMN]],
    )
    figure.update_xaxes(title_text="Number of listings", tickformat=",.0f")
    return _finish(figure, "Airbnb Listings by Borough",
                   f"{counts.sum():,.0f} listings across New York City.")


def plot_price_distribution(data: pd.DataFrame) -> go.Figure:
    """Show how nightly listing prices are distributed."""
    prices = pd.to_numeric(data[PRICE_COLUMN], errors="coerce").dropna()
    if prices.empty:
        raise ValueError("No prices are available for the price distribution")
    median = prices.median()
    counts, edges = np.histogram(prices, bins=40)
    centers = (edges[:-1] + edges[1:]) / 2
    # Color each band by price quartile, matching the price map.
    quartiles = prices.quantile([0.25, 0.5, 0.75]).to_numpy()
    band_colors = [PRICE_BANDS[i] for i in np.searchsorted(quartiles, centers, side="right")]

    figure = go.Figure(
        go.Bar(
            x=centers,
            y=counts,
            width=np.diff(edges),
            marker=dict(color=band_colors, line=dict(color=SURFACE, width=1.5)),
            customdata=np.column_stack([edges[:-1], edges[1:]]),
            hovertemplate="$%{customdata[0]:,.0f} – $%{customdata[1]:,.0f}"
                          "<br>%{y:,} listings<extra></extra>",
        )
    )
    figure.add_vline(
        x=median, line=dict(color=INK, width=1.2, dash="dash"),
        annotation=dict(text=f"Median ${median:,.0f}", font=dict(size=12, color=INK)),
        annotation_position="top right",
    )
    figure.update_xaxes(title_text="Price per night", **DOLLAR_TICKS)
    figure.update_yaxes(title_text="Number of listings", tickformat=",.0f")
    return _finish(figure, "Nightly Price Distribution",
                   f"{len(prices):,} listings grouped into 40 price bands, colored by "
                   "price quarter from cheapest (dark teal) to priciest (dark red).")


def plot_price_map(data: pd.DataFrame) -> go.Figure:
    """Plot listing locations with color representing nightly price."""
    _require_columns(data, (LATITUDE_COLUMN, LONGITUDE_COLUMN, PRICE_COLUMN))
    map_data = _numeric(data, [LATITUDE_COLUMN, LONGITUDE_COLUMN, PRICE_COLUMN])
    map_data = map_data[
        map_data[PRICE_COLUMN].gt(0)
        & map_data[LATITUDE_COLUMN].between(-90, 90)
        & map_data[LONGITUDE_COLUMN].between(-180, 180)
    ]
    if map_data.empty:
        raise ValueError("No valid coordinates and prices are available for the map")

    # Random draw order, so neither cheap nor expensive listings hide the other.
    map_data = map_data.sample(frac=1, random_state=0)
    bands, band_labels = _price_bands(map_data[PRICE_COLUMN])
    figure = go.Figure(
        # WebGL keeps ~100k points responsive and is rasterized in the PDF.
        go.Scattergl(
            x=map_data[LONGITUDE_COLUMN].round(5),
            y=map_data[LATITUDE_COLUMN].round(5),
            mode="markers",
            marker=dict(
                size=4,
                opacity=0.8,
                color=bands,
                cmin=-0.5,
                cmax=len(PRICE_BANDS) - 0.5,
                colorscale=_stepped_colorscale(PRICE_BANDS),
                colorbar=_colorbar("Nightly price", tickvals=list(range(len(PRICE_BANDS))),
                                   ticktext=[label.replace(": ", "<br>") for label in band_labels],
                                   len=0.5),
            ),
            customdata=map_data[PRICE_COLUMN],
            hovertemplate="$%{customdata:,.0f} per night<extra></extra>",
        )
    )
    _hide_map_axes(figure)
    return _finish(figure, "Where Listings Are, and What They Cost",
                   "Each dot is one listing, colored by price quarter: teal is cheaper, red is pricier.",
                   width=MAP_SIZE, height=MAP_SIZE)


def _hexagon_bins(x: np.ndarray, y: np.ndarray, radius: float) -> pd.DataFrame:
    """Count points in pointy-top hexagons of the given radius.

    Returns one row per non-empty hexagon with its center (``x``, ``y``) and
    ``count``. Uses axial hex coordinates with cube rounding.
    """
    q = (np.sqrt(3) / 3 * x - y / 3) / radius
    r = (2 / 3 * y) / radius
    s = -q - r
    rq, rr, rs = np.round(q), np.round(r), np.round(s)
    dq, dr, ds = np.abs(rq - q), np.abs(rr - r), np.abs(rs - s)
    fix_q = (dq > dr) & (dq > ds)
    fix_r = ~fix_q & (dr > ds)
    rq[fix_q] = -rr[fix_q] - rs[fix_q]
    rr[fix_r] = -rq[fix_r] - rs[fix_r]

    bins = pd.DataFrame({"q": rq, "r": rr}).value_counts().rename("count").reset_index()
    bins["x"] = radius * np.sqrt(3) * (bins["q"] + bins["r"] / 2)
    bins["y"] = radius * 1.5 * bins["r"]
    return bins


def plot_listing_density_hexbin(data: pd.DataFrame, gridsize: int = 55) -> go.Figure:
    """Show listing density by location using hexagonal bins."""
    _require_columns(data, (LATITUDE_COLUMN, LONGITUDE_COLUMN))
    coordinates = _numeric(data, [LATITUDE_COLUMN, LONGITUDE_COLUMN])
    coordinates = coordinates[
        coordinates[LATITUDE_COLUMN].between(-90, 90)
        & coordinates[LONGITUDE_COLUMN].between(-180, 180)
    ]
    if coordinates.empty:
        raise ValueError("No valid coordinates are available for the density map")

    # Bin in on-screen units (latitude stretched by the map's aspect ratio) so
    # the hexagons come out regular; `gridsize` hexagons span the map's width.
    longitude, latitude = coordinates[LONGITUDE_COLUMN], coordinates[LATITUDE_COLUMN]
    x0, y0 = longitude.min(), latitude.min()
    x = (longitude - x0).to_numpy()
    y = ((latitude - y0) * NYC_ASPECT).to_numpy()
    radius = max(x.max(), 1e-9) / gridsize / np.sqrt(3)
    bins = _hexagon_bins(x, y, radius)

    log_counts = np.log10(bins["count"].to_numpy(dtype=float))
    top = max(log_counts.max(), 1e-9)
    levels = np.minimum((log_counts / top * len(VISIBLE_RAMP)).astype(int), len(VISIBLE_RAMP) - 1)

    # Corners of a pointy-top hexagon, shrunk slightly to leave a white seam.
    angles = np.radians(30 + 60 * np.arange(7))
    corner_x = radius * 0.94 * np.cos(angles)
    corner_y = radius * 0.94 * np.sin(angles)

    figure = go.Figure()
    # One filled trace per color step: each holds many hexagons separated by gaps.
    for level, color in enumerate(VISIBLE_RAMP):
        cells = bins[levels == level]
        if cells.empty:
            continue
        gap = np.full((len(cells), 1), np.nan)  # NaN breaks the line between hexagons
        xs = np.hstack([cells["x"].to_numpy()[:, None] + corner_x, gap]).ravel()
        ys = np.hstack([cells["y"].to_numpy()[:, None] + corner_y, gap]).ravel()
        figure.add_trace(go.Scatter(
            x=xs + x0,
            y=ys / NYC_ASPECT + y0,
            mode="lines", fill="toself", fillcolor=color, line=dict(width=0),
            hoverinfo="skip", showlegend=False,
        ))

    # Invisible markers at the centers carry the hover text and the colorbar.
    ticks = [10 ** p for p in range(int(top) + 1)]
    figure.add_trace(go.Scatter(
        x=bins["x"] + x0,
        y=bins["y"] / NYC_ASPECT + y0,
        mode="markers",
        marker=dict(
            size=9, opacity=0, color=log_counts, cmin=0, cmax=top,
            colorscale=_colorscale(VISIBLE_RAMP),
            colorbar=_colorbar("Listings per hexagon (log scale)",
                               tickvals=np.log10(ticks), ticktext=[f"{t:,}" for t in ticks]),
        ),
        customdata=bins["count"],
        hovertemplate="%{customdata:,} listings<extra></extra>",
        showlegend=False,
    ))
    _hide_map_axes(figure)
    return _finish(figure, "NYC Airbnb Listing Density",
                   "Darker hexagons hold more listings.",
                   width=MAP_SIZE, height=MAP_SIZE)


def plot_neighborhood_price_heatmap(data: pd.DataFrame) -> go.Figure:
    """Compare median prices by room type across the 12 busiest neighborhoods."""
    _require_columns(data, (NEIGHBORHOOD_COLUMN, ROOM_TYPE_COLUMN, PRICE_COLUMN))
    chart_data = data[[NEIGHBORHOOD_COLUMN, ROOM_TYPE_COLUMN, PRICE_COLUMN]].copy()
    chart_data[PRICE_COLUMN] = pd.to_numeric(chart_data[PRICE_COLUMN], errors="coerce")
    chart_data = chart_data.dropna(subset=[PRICE_COLUMN, NEIGHBORHOOD_COLUMN])
    busiest_neighborhoods = chart_data[NEIGHBORHOOD_COLUMN].value_counts().head(12).index
    chart_data = chart_data[chart_data[NEIGHBORHOOD_COLUMN].isin(busiest_neighborhoods)]
    median_prices = chart_data.pivot_table(
        index=ROOM_TYPE_COLUMN,
        columns=NEIGHBORHOOD_COLUMN,
        values=PRICE_COLUMN,
        aggfunc="median",
    )
    if median_prices.empty:
        raise ValueError("No neighborhood prices are available for the heatmap")

    median_prices = median_prices.reindex(columns=busiest_neighborhoods)
    price_values = median_prices.to_numpy(dtype=float, na_value=np.nan)
    neighborhoods = [_place_name(name) for name in median_prices.columns]
    room_types = [_room_label(value) for value in median_prices.index]
    labels = [[f"${price:,.0f}" if pd.notna(price) else "" for price in row]
              for row in price_values]
    # Color by distance from the city-wide median, so small differences show.
    # The scale is capped where 80% of the cells fall, keeping outliers from washing it out.
    city_median = pd.to_numeric(data[PRICE_COLUMN], errors="coerce").median()
    reach = max(np.nanquantile(np.abs(price_values - city_median), 0.8), 1.0)

    figure = go.Figure(
        go.Heatmap(
            z=price_values,
            x=neighborhoods,
            y=room_types,
            colorscale=_colorscale(DIVERGING),
            zmid=city_median,
            zmin=city_median - reach,
            zmax=city_median + reach,
            xgap=2.5,
            ygap=2.5,
            text=labels,
            texttemplate="%{text}",
            textfont=dict(size=11),
            hoverongaps=False,
            hovertemplate="<b>%{y}</b> in %{x}<br>Median $%{z:,.0f} per night<extra></extra>",
            colorbar=_colorbar(f"Median nightly price (city median ${city_median:,.0f})",
                               **DOLLAR_TICKS),
        )
    )
    # Plotly leaves empty cells blank; mark them with a dash instead.
    for row, column in zip(*np.where(np.isnan(price_values))):
        figure.add_annotation(x=neighborhoods[column], y=room_types[row], text="–",
                              showarrow=False, font=dict(color=INK_SECONDARY, size=12))
    figure.update_xaxes(tickangle=-35, showline=False, tickfont=dict(color=INK))
    figure.update_yaxes(autorange="reversed", showgrid=False, showline=False,
                        tickfont=dict(size=12, color=INK))
    return _finish(figure, "Median Nightly Price by Room Type and Neighborhood",
                   "The 12 busiest neighborhoods, busiest on the left. Red is pricier and "
                   "teal cheaper than the city median; – means no listings of that type.",
                   width=1300, height=650)


def plot_price_spread_by_room_type(data: pd.DataFrame) -> go.Figure:
    """Show price variation by room type on a log scale, excluding extreme tails."""
    _require_columns(data, (ROOM_TYPE_COLUMN, PRICE_COLUMN))
    chart_data = data[[ROOM_TYPE_COLUMN, PRICE_COLUMN]].copy()
    chart_data[PRICE_COLUMN] = pd.to_numeric(chart_data[PRICE_COLUMN], errors="coerce")
    chart_data = chart_data.dropna()
    chart_data = chart_data[chart_data[PRICE_COLUMN] > 0]
    if chart_data.empty:
        raise ValueError("No positive prices are available for the room type plot")

    upper_limit = chart_data[PRICE_COLUMN].quantile(0.99)
    chart_data = chart_data[chart_data[PRICE_COLUMN] <= upper_limit]
    room_types = (
        chart_data.groupby(ROOM_TYPE_COLUMN)[PRICE_COLUMN]
        .median()
        .sort_values(ascending=False)
        .index.tolist()
    )

    # Precompute the box statistics so the page doesn't carry every price.
    figure = go.Figure()
    for room_type in room_types:
        prices = chart_data.loc[chart_data[ROOM_TYPE_COLUMN] == room_type, PRICE_COLUMN]
        q1, median, q3 = prices.quantile([0.25, 0.5, 0.75])
        reach = 1.5 * (q3 - q1)
        # Whiskers stop at the furthest price within 1.5x the box height.
        color = entity_color(ROOM_TYPE_COLORS, room_type)
        figure.add_trace(go.Box(
            x=[f"{_room_label(room_type)}<br>{len(prices):,} listings"],
            q1=[q1], median=[median], q3=[q3],
            lowerfence=[prices[prices >= q1 - reach].min()],
            upperfence=[prices[prices <= q3 + reach].max()],
            width=0.5,
            fillcolor=with_alpha(color, 0.35),
            line=dict(color=color, width=2),
            hoverinfo="y",
            showlegend=False,
        ))
    figure.update_yaxes(title_text="Price per night (log scale)", **_log_price_axis())
    figure.update_xaxes(tickfont=dict(size=12, color=INK))
    return _finish(figure, "Nightly Price Spread by Room Type",
                   "Boxes cover the middle half of prices; whiskers extend to 1.5× "
                   "that range. Top 1% of prices excluded.")


def plot_availability_vs_price(data: pd.DataFrame) -> go.Figure:
    """Compare listing availability and price, one panel per room type."""
    _require_columns(data, (AVAILABILITY_COLUMN, PRICE_COLUMN, ROOM_TYPE_COLUMN))
    chart_data = data[[AVAILABILITY_COLUMN, PRICE_COLUMN, ROOM_TYPE_COLUMN]].copy()
    for column in (AVAILABILITY_COLUMN, PRICE_COLUMN):
        chart_data[column] = pd.to_numeric(chart_data[column], errors="coerce")
    chart_data = chart_data.dropna()
    chart_data = chart_data[
        chart_data[PRICE_COLUMN].gt(0) & chart_data[AVAILABILITY_COLUMN].between(0, 365)
    ]
    if chart_data.empty:
        raise ValueError("No valid price and availability rows are available")

    context = chart_data.sample(min(len(chart_data), 4000), random_state=0)
    room_types = chart_data[ROOM_TYPE_COLUMN].value_counts().index.tolist()
    totals = chart_data[ROOM_TYPE_COLUMN].value_counts()

    figure = make_subplots(
        rows=1, cols=len(room_types), shared_xaxes=True, shared_yaxes=True,
        horizontal_spacing=0.025,
        subplot_titles=[f"<b>{_room_label(t)}</b>  ·  {totals[t]:,}" for t in room_types],
    )
    for column, room_type in enumerate(room_types, start=1):
        group = chart_data[chart_data[ROOM_TYPE_COLUMN] == room_type]
        if len(group) > 1500:
            group = group.sample(1500, random_state=0)
        figure.add_trace(go.Scattergl(
            x=context[AVAILABILITY_COLUMN], y=context[PRICE_COLUMN], mode="markers",
            marker=dict(size=4, color=CONTEXT, opacity=0.5),
            hoverinfo="skip", showlegend=False,
        ), row=1, col=column)
        figure.add_trace(go.Scattergl(
            x=group[AVAILABILITY_COLUMN], y=group[PRICE_COLUMN], mode="markers",
            marker=dict(size=6, color=entity_color(ROOM_TYPE_COLORS, room_type), opacity=0.7),
            name=_room_label(room_type), showlegend=False,
            hovertemplate="%{x:.0f} days available<br>$%{y:,.0f} per night<extra></extra>",
        ), row=1, col=column)

    figure.update_xaxes(range=[-10, 375], tickvals=[0, 90, 180, 270, 365], showgrid=True)
    figure.update_yaxes(**_log_price_axis())
    figure.update_yaxes(title_text="Price per night (log scale)", row=1, col=1)
    # Left-align the panel titles like the matplotlib versions.
    for annotation, axis in zip(figure.layout.annotations, range(1, len(room_types) + 1)):
        domain = figure.layout[f"xaxis{axis if axis > 1 else ''}"].domain
        annotation.update(x=domain[0], xanchor="left", font=dict(size=13, color=INK))
    figure.add_annotation(text="Days available in a year", showarrow=False,
                          x=0.5, y=-0.11, xref="paper", yref="paper",
                          font=dict(size=12, color=INK_SECONDARY))
    figure.update_layout(margin=dict(b=90))
    return _finish(figure, "Availability and Nightly Price by Room Type",
                   "Colored dots are listings of that room type; gray dots show all "
                   "listings for comparison.",
                   width=1300, height=600)


def plot_review_activity_timeline(data: pd.DataFrame) -> go.Figure:
    """Plot monthly last-review counts and their three-month rolling average."""
    _require_columns(data, (LAST_REVIEW_COLUMN,))
    review_dates = pd.to_datetime(data[LAST_REVIEW_COLUMN], errors="coerce").dropna()
    if review_dates.empty:
        raise ValueError("No valid review dates are available for the timeline")

    monthly_reviews = review_dates.dt.to_period("M").value_counts().sort_index()
    monthly_reviews.index = monthly_reviews.index.to_timestamp()
    # Months with no reviews count as zero so the average doesn't bridge gaps.
    monthly_reviews = monthly_reviews.asfreq("MS", fill_value=0)
    rolling_average = monthly_reviews.rolling(3, min_periods=1).mean()

    figure = go.Figure()
    figure.add_trace(go.Bar(
        x=monthly_reviews.index,
        y=monthly_reviews.values,
        width=24 * 24 * 60 * 60 * 1000,  # 24 days, in milliseconds
        marker=dict(color=SEQUENTIAL_RAMP[4]),
        name="Listings last reviewed that month",
        hovertemplate="%{y:,} listings",
    ))
    figure.add_trace(go.Scatter(
        x=rolling_average.index,
        y=rolling_average.values,
        mode="lines",
        line=dict(color=ACCENT, width=2.5),
        name="Three-month average",
        hovertemplate="%{y:,.0f}",
    ))
    peak_month = monthly_reviews.idxmax()
    figure.add_annotation(
        x=peak_month, y=monthly_reviews.max(),
        text=f"Peak: {peak_month:%b %Y}<br>{monthly_reviews.max():,} listings",
        showarrow=False, xanchor="right", yanchor="top", xshift=-10, align="right",
        font=dict(size=11.5, color=INK),
    )
    figure.update_xaxes(type="date", hoverformat="%b %Y")
    figure.update_yaxes(title_text="Number of listings", tickformat=",.0f")
    figure.update_layout(
        hovermode="x unified",
        legend=dict(x=0.01, xanchor="left", y=0.98, yanchor="top"),  # inside, upper left
    )
    return _finish(figure, "Listing Last-Review Activity Over Time",
                   "When each listing received its most recent review.")


def plot_host_listing_pareto(data: pd.DataFrame) -> go.Figure:
    """Show what share of listings belongs to single-listing hosts versus larger operators.

    Uses 'calculated host listings count' (listings the host has in NYC). The
    'host id' column cannot be used: it is unique to almost every listing, so it
    does not link a host's listings together.
    """
    _require_columns(data, (HOST_LISTING_COUNT_COLUMN,))
    counts = pd.to_numeric(data[HOST_LISTING_COUNT_COLUMN], errors="coerce").dropna()
    if counts.empty:
        raise ValueError("No host listing counts are available for the host chart")

    labels = ("1 listing", "2–3", "4–10", "11–50", "51 or more")
    groups = pd.cut(counts, (0, 1, 3, 10, 50, np.inf), labels=labels)
    group_counts = groups.value_counts().reindex(labels)
    shares = group_counts / group_counts.sum() * 100
    colors = [CONTEXT, SEQUENTIAL_RAMP[4], SEQUENTIAL_RAMP[7], SEQUENTIAL_RAMP[10], SEQUENTIAL_RAMP[12]]

    figure = go.Figure(
        go.Bar(
            x=list(labels),
            y=shares.values,
            width=0.65,
            marker=dict(color=colors, cornerradius=4),
            text=[f"{share:.1f}%" for share in shares.values],
            textposition="outside",
            textfont=dict(size=12, color=INK),
            cliponaxis=False,
            customdata=group_counts.values,
            hovertemplate="Hosts with %{x}<br>%{y:.1f}% of listings "
                          "(%{customdata:,})<extra></extra>",
        )
    )
    multi = 100 - shares.iloc[0]
    largest = int(counts.max())
    figure.add_annotation(
        text=f"{multi:.0f}% of listings belong to hosts with 2+ listings<br>"
             f"The largest host has {largest:,} listings",
        x=0.98, y=0.95, xref="paper", yref="paper", xanchor="right", yanchor="top",
        align="right", showarrow=False, font=dict(size=12, color=INK_SECONDARY),
    )
    figure.update_xaxes(title_text="Size of the listing's host (number of NYC listings)")
    figure.update_yaxes(title_text="Share of all listings", ticksuffix="%",
                        range=[0, shares.max() * 1.15])
    return _finish(figure, "Listings by Host Size",
                   "Most hosts rent a single place, but over a third of listings "
                   "come from multi-listing hosts.")


# --------------------------------------------------------------------------- #
# Research-question charts
# --------------------------------------------------------------------------- #
def _left_align_subplot_titles(figure: go.Figure, panels: int) -> None:
    """Left-align each panel title over its own panel."""
    for annotation, axis in zip(figure.layout.annotations, range(1, panels + 1)):
        domain = figure.layout[f"xaxis{axis if axis > 1 else ''}"].domain
        annotation.update(x=domain[0], xanchor="left", font=dict(size=13, color=INK))


def plot_neighborhood_rankings(data: pd.DataFrame, top: int = 15) -> go.Figure:
    """Research question 2: the neighborhoods with the most listings, and the most affordable."""
    _require_columns(data, (NEIGHBORHOOD_COLUMN, BOROUGH_COLUMN, PRICE_COLUMN))
    busiest = stats.most_listed_neighborhoods(data, top)
    cheapest = stats.most_affordable_neighborhoods(data, top)
    city_median = pd.to_numeric(data[PRICE_COLUMN], errors="coerce").median()

    figure = make_subplots(
        rows=1, cols=2, horizontal_spacing=0.2,
        subplot_titles=[
            f"<b>Most listings</b>  ·  top {top} of {data[NEIGHBORHOOD_COLUMN].nunique()}",
            f"<b>Most affordable</b>  ·  lowest median price, {stats.MIN_NEIGHBORHOOD_LISTINGS}+ listings",
        ],
    )
    for column, table, values, labels, hover in (
        (1, busiest, busiest["listings"],
         [f"{n:,.0f}  ({share:.1%})" for n, share in zip(busiest["listings"], busiest["share of listings"])],
         "%{y}, %{customdata[0]}<br>%{x:,} listings<br>Median $%{customdata[1]:,.0f} per night<extra></extra>"),
        (2, cheapest, cheapest["median_price"],
         [f"${v:,.0f}" for v in cheapest["median_price"]],
         "%{y}, %{customdata[0]}<br>Median $%{x:,.0f} per night<br>%{customdata[2]:,} listings<extra></extra>"),
    ):
        names = [_place_name(name) for name in table.index]
        figure.add_trace(go.Bar(
            x=values, y=names, orientation="h", width=0.66,
            marker=dict(color=[entity_color(BOROUGH_COLORS, b) for b in table["borough"]], cornerradius=3),
            text=labels, textposition="outside", textfont=dict(size=11, color=INK_SECONDARY),
            cliponaxis=False, showlegend=False,
            customdata=np.column_stack([table["borough"].astype(str).str.title(),
                                        table["median_price"], table["listings"]]),
            hovertemplate=hover,
        ), row=1, col=column)
        figure.update_yaxes(autorange="reversed", showgrid=False, showline=False,
                            tickfont=dict(size=11.5, color=INK), row=1, col=column)
    figure.add_vline(x=city_median, line=dict(color=ACCENT, width=1.5, dash="dash"), row=1, col=2)
    figure.add_annotation(x=city_median, y=1.0, yref="y2 domain", xref="x2", yanchor="bottom",
                          text=f"city median ${city_median:,.0f}", showarrow=False,
                          font=dict(size=11, color=ACCENT))
    figure.update_xaxes(showgrid=True, showline=False)
    figure.update_xaxes(title_text="Number of listings", tickformat=",.0f",
                        range=[0, busiest["listings"].max() * 1.3], row=1, col=1)
    figure.update_xaxes(title_text="Median price per night", range=[0, city_median * 1.25],
                        row=1, col=2, **DOLLAR_TICKS)
    # One legend entry per borough shown, drawn as empty traces.
    shown = pd.concat([busiest["borough"], cheapest["borough"]]).dropna().unique()
    for borough in sorted(shown):
        figure.add_trace(go.Bar(x=[None], y=[None], name=str(borough).title(), showlegend=True,
                                marker=dict(color=entity_color(BOROUGH_COLORS, borough))))
    _left_align_subplot_titles(figure, 2)
    figure.update_layout(legend=dict(y=-0.12, yanchor="top"), margin=dict(b=110))
    return _finish(figure, "Where the Listings Are, and Where They Are Cheapest",
                   f"Bars are colored by borough. The top {top} neighborhoods hold "
                   f"{busiest['share of listings'].sum():.0%} of all listings; the cheapest are mostly small "
                   "neighborhoods outside Manhattan.",
                   width=1300, height=720)


def plot_rating_by_room_type(data: pd.DataFrame) -> go.Figure:
    """Research question 3: how star ratings are spread within each room type."""
    _require_columns(data, (ROOM_TYPE_COLUMN, REVIEW_RATING_COLUMN))
    frame = data[[ROOM_TYPE_COLUMN]].assign(
        rating=pd.to_numeric(data[REVIEW_RATING_COLUMN], errors="coerce")).dropna()
    summary = stats.rating_by_group(data, ROOM_TYPE_COLUMN)
    order = list(summary.index)
    shares = (pd.crosstab(frame[ROOM_TYPE_COLUMN], frame["rating"], normalize="index")
              .reindex(index=order, columns=[1.0, 2.0, 3.0, 4.0, 5.0], fill_value=0) * 100)
    labels = [f"<b>{_room_label(t)}</b>  avg {summary.loc[t, 'average_rating']:.2f}★"
              f"  ·  {summary.loc[t, 'rated_listings']:,.0f} rated" for t in order]
    star_colors = (DIVERGING[0], DIVERGING[1], CONTEXT, SEQUENTIAL_RAMP[5], SEQUENTIAL_RAMP[9])

    figure = go.Figure()
    for stars, color in zip(shares.columns, star_colors):
        figure.add_trace(go.Bar(
            x=shares[stars], y=labels, orientation="h", name=f"{stars:.0f} star{'s' if stars > 1 else ''}",
            marker=dict(color=color, line=dict(color=SURFACE, width=1)), width=0.6,
            text=[f"{v:.0f}%" for v in shares[stars]], textposition="inside", insidetextanchor="middle",
            textfont=dict(size=12, color=INK if stars in (2.0, 3.0, 4.0) else SURFACE),
            hovertemplate=f"%{{y}}<br>{stars:.0f} stars: %{{x:.1f}}% of rated listings<extra></extra>",
        ))
    figure.update_layout(barmode="stack", legend=dict(traceorder="normal", y=-0.14, yanchor="top"),
                         margin=dict(b=110))
    figure.update_xaxes(range=[0, 100], ticksuffix="%", showgrid=False, showline=False,
                        title_text="Share of the room type's rated listings")
    figure.update_yaxes(autorange="reversed", showgrid=False, showline=False,
                        ticklabelstandoff=10, tickfont=dict(size=12.5, color=INK))
    spread = summary["average_rating"].max() - summary["average_rating"].min()
    return _finish(figure, "Star Ratings by Room Type",
                   f"Every room type is rated about the same: averages differ by {spread:.2f} stars, "
                   "and hotel rooms, the highest, have only 115 listings.")


def plot_host_type_comparison(data: pd.DataFrame) -> go.Figure:
    """Research question 4: how listings of single- and multi-listing hosts perform."""
    _require_columns(data, (HOST_LISTING_COUNT_COLUMN, AVAILABILITY_COLUMN, PRICE_COLUMN))
    table = stats.host_type_comparison(data)
    panels = (
        ("average_rating", "Average star rating", "{:.2f}★", [0, 5]),
        ("average_reviews_per_month", "Reviews per month (average)", "{:.2f}", None),
        ("average_reviews", "Total reviews (average)", "{:.1f}", None),
        ("median_availability", "Days available per year (median)", "{:.0f} days", [0, 365]),
        ("median_price", "Nightly price (median)", "${:,.0f}", None),
    )
    figure = make_subplots(rows=1, cols=len(panels), horizontal_spacing=0.05,
                           subplot_titles=[f"<b>{title}</b>" for _, title, _, _ in panels])
    colors = {stats.SINGLE_HOST: CONTEXT, stats.MULTI_HOST: PRIMARY}
    names = {stats.SINGLE_HOST: "1 listing", stats.MULTI_HOST: "2+ listings"}
    for column, (field, title, fmt, value_range) in enumerate(panels, start=1):
        values = table[field]
        figure.add_trace(go.Bar(
            x=[names[h] for h in table.index], y=values, width=0.6,
            marker=dict(color=[colors[h] for h in table.index], cornerradius=3),
            text=[fmt.format(v) for v in values], textposition="outside",
            textfont=dict(size=12, color=INK), cliponaxis=False, showlegend=False,
            hovertemplate=f"Hosts with %{{x}}<br>{title}: %{{text}}<extra></extra>",
        ), row=1, col=column)
        figure.update_yaxes(range=value_range or [0, values.max() * 1.2], row=1, col=column)
    figure.update_yaxes(showticklabels=False, showgrid=False, showline=False)
    figure.update_xaxes(tickfont=dict(size=12, color=INK))
    _left_align_subplot_titles(figure, len(panels))
    for annotation in figure.layout.annotations:
        annotation.update(font=dict(size=12, color=INK))
    single, multi = table.loc[stats.SINGLE_HOST], table.loc[stats.MULTI_HOST]
    figure.add_annotation(
        text=(f"{multi['share of listings']:.0%} of listings ({multi['listings']:,.0f}) belong to hosts with 2+ "
              f"listings. Their listings are open {multi['median_availability'] - single['median_availability']:.0f} "
              f"more days a year (median) and get {multi['average_reviews_per_month'] / single['average_reviews_per_month'] - 1:.0%} "
              f"more reviews a month; rating is {multi['average_rating'] - single['average_rating']:+.2f} stars and price "
              "is the same."),
        x=0, y=-0.13, xref="paper", yref="paper", xanchor="left", yanchor="top", align="left",
        showarrow=False, font=dict(size=12, color=INK_SECONDARY),
    )
    figure.update_layout(margin=dict(b=100))
    return _finish(figure, "Single-Listing vs. Multi-Listing Hosts",
                   "Gray: hosts with one listing. Red: hosts with two or more. Multi-listing hosts run "
                   "busier, more available listings, but their guests rate them about the same.",
                   width=1300, height=620)


def plot_availability_heatmap(data: pd.DataFrame, top: int = 15, min_listings: int = 10) -> go.Figure:
    """Research question 6: median days available per year by neighborhood and room type."""
    _require_columns(data, (NEIGHBORHOOD_COLUMN, ROOM_TYPE_COLUMN, AVAILABILITY_COLUMN))
    table = stats.availability_by_neighborhood_and_room_type(data, top)
    frame = data[[NEIGHBORHOOD_COLUMN, ROOM_TYPE_COLUMN]].assign(
        days=pd.to_numeric(data[AVAILABILITY_COLUMN], errors="coerce")).dropna()
    counts = (frame.pivot_table(index=NEIGHBORHOOD_COLUMN, columns=ROOM_TYPE_COLUMN, values="days",
                                aggfunc="size")
              .reindex(index=table.index, columns=table.columns.drop("all room types")).fillna(0))
    counts["all room types"] = frame[NEIGHBORHOOD_COLUMN].value_counts().reindex(table.index)
    room_order = [c for c in ("entire home/apt", "private room", "shared room", "hotel room") if c in table]
    columns = [*room_order, "all room types"]
    values = table[columns].where(counts[columns] >= min_listings)
    x_labels = [_room_label(c) if c != "all room types" else "<b>All room types</b>" for c in columns]
    y_labels = [_place_name(n) for n in table.index]
    text = [[f"{v:.0f}" if pd.notna(v) else "" for v in row] for row in values.to_numpy()]

    figure = go.Figure(go.Heatmap(
        z=values.to_numpy(dtype=float), x=x_labels, y=y_labels,
        colorscale=_colorscale(SEQUENTIAL_RAMP[1:]), zmin=0, zmax=365, xgap=2.5, ygap=2.5,
        text=text, texttemplate="%{text}", textfont=dict(size=11.5),
        customdata=counts[columns].to_numpy(), hoverongaps=False,
        hovertemplate="<b>%{y}</b>, %{x}<br>Median %{z:.0f} days available a year"
                      "<br>%{customdata:,.0f} listings<extra></extra>",
        colorbar=_colorbar("Median days available per year", tickvals=[0, 90, 180, 270, 365]),
    ))
    for row, column in zip(*np.where(values.isna().to_numpy())):
        figure.add_annotation(x=x_labels[column], y=y_labels[row], text="–", showarrow=False,
                              font=dict(color=INK_SECONDARY, size=12))
    figure.update_xaxes(side="top", showline=False, tickfont=dict(size=12, color=INK))
    figure.update_yaxes(autorange="reversed", showgrid=False, showline=False, tickfont=dict(size=12, color=INK))
    figure.update_layout(margin=dict(t=150))
    return _finish(figure, "How Many Days a Year Listings Are Available",
                   f"The {top} busiest neighborhoods, busiest at the top. Darker means available more of the year; "
                   f"– means fewer than {min_listings} listings of that type.",
                   width=1100, height=760)


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def create_charts(data: pd.DataFrame) -> list[tuple[str, go.Figure]]:
    """Draw every report chart, in report order, as (name, figure) pairs."""
    report = create_report(data)
    plot_functions: tuple[tuple[str, Callable[[], go.Figure]], ...] = (
        ("Median price by room type", lambda: plot_price_by_room_type(data, report)),
        ("Listings by borough", lambda: plot_listings_by_borough(data, report)),
        ("Price distribution", lambda: plot_price_distribution(data)),
        ("Price map", lambda: plot_price_map(data)),
        ("Listing density map", lambda: plot_listing_density_hexbin(data)),
        ("Neighborhood price heatmap", lambda: plot_neighborhood_price_heatmap(data)),
        ("Price spread by room type", lambda: plot_price_spread_by_room_type(data)),
        ("Availability versus price", lambda: plot_availability_vs_price(data)),
        ("Review activity timeline", lambda: plot_review_activity_timeline(data)),
        ("Host listing concentration", lambda: plot_host_listing_pareto(data)),
        ("Neighborhood rankings", lambda: plot_neighborhood_rankings(data)),
        ("Ratings by room type", lambda: plot_rating_by_room_type(data)),
        ("Single vs. multi-listing hosts", lambda: plot_host_type_comparison(data)),
        ("Availability by neighborhood and room type", lambda: plot_availability_heatmap(data)),
    )
    charts = []
    for name, create_plot in plot_functions:
        print(f"Creating chart: {name}", flush=True)
        charts.append((name, create_plot()))
    return charts


_HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Airbnb Listings: Charts</title>
<style>
  body {{ margin:0; background:#f4f5f7; color:{ink}; font-family:{font}; }}
  header {{ max-width:1340px; margin:0 auto; padding:28px 24px 8px; }}
  h1 {{ margin:0 0 4px; font-size:26px; }}
  header p {{ margin:0; color:{ink_secondary}; font-size:14px; }}
  .tabs {{ display:flex; gap:4px; margin-top:18px; border-bottom:1px solid #d9dce1; }}
  .tabs button {{ font:inherit; font-size:14px; font-weight:600; padding:9px 16px; border:0;
    background:none; color:{ink_secondary}; cursor:pointer; border-bottom:3px solid transparent; margin-bottom:-1px; }}
  .tabs button:hover {{ color:{ink}; }}
  .tabs button[aria-selected="true"] {{ color:{accent}; border-bottom-color:{accent}; }}
  .panel[hidden] {{ display:none; }}
  .panel > p.intro {{ max-width:1340px; margin:12px auto 0; padding:0 24px; color:{ink_secondary}; font-size:14px; }}
  nav {{ max-width:1340px; margin:14px auto 0; padding:0 24px; display:flex; flex-wrap:wrap; gap:6px 14px; font-size:13px; }}
  nav a {{ color:{accent}; text-decoration:none; }}
  nav a:hover {{ text-decoration:underline; }}
  section {{ max-width:1340px; margin:18px auto; padding:0 24px; }}
  .chart, .card {{ background:#fff; border-radius:10px; box-shadow:0 1px 3px rgba(0,0,0,.08); padding:8px; }}
  .card {{ padding:18px 20px; }}
  .card h2 {{ margin:0 0 4px; font-size:18px; }}
  .card h3 {{ margin:0 0 8px; font-size:14px; }}
  .card p.subtitle {{ margin:0 0 12px; color:{ink_secondary}; font-size:13px; }}
  .side-by-side {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(380px, 1fr)); gap:20px; margin-top:12px; }}
  .table-wrap {{ overflow-x:auto; }}
  table.comparison {{ border-collapse:collapse; width:100%; font-size:13px; }}
  table.comparison th, table.comparison td {{ text-align:left; padding:6px 10px; border:1px solid #e1e4e8; vertical-align:top; }}
  table.comparison th {{ background:#ebebeb; position:sticky; top:0; }}
  table.comparison tbody tr:nth-child(even) td {{ background:#f8f9fa; }}
  table.comparison th.cleaned {{ background:{cleaned}; color:#fff; }}
  table.comparison td.cleaned {{ background:{cleaned_fill} !important; }}
  table.comparison th.change {{ background:{change}; color:#fff; }}
  table.comparison td.change {{ background:{change_fill} !important; }}
  table.comparison tr.highlight td:not(.cleaned) {{ background:#fff4d6 !important; }}
</style>
</head>
<body>
<header>
  <h1>Airbnb Listings: Charts</h1>
  <p>Interactive charts of the cleaned listings, and how the data changed during cleaning.</p>
  <div class="tabs" role="tablist">{tab_buttons}</div>
</header>
<div class="panel" id="panel-charts" role="tabpanel">
  <p class="intro">Hover any chart for exact values; drag to zoom and double-click to reset.</p>
  <nav>{nav}</nav>
  {sections}
</div>
{cleaning_panel}
<script>
  // Tabs: the URL hash (#charts or #cleaning) remembers the open tab.
  const buttons = document.querySelectorAll(".tabs button");
  function openTab(name) {{
    if (!document.getElementById("panel-" + name)) name = "charts";
    buttons.forEach(b => b.setAttribute("aria-selected", b.dataset.tab === name));
    document.querySelectorAll(".panel").forEach(p => p.hidden = p.id !== "panel-" + name);
    window.dispatchEvent(new Event("resize"));  // Plotly resizes charts that were hidden
  }}
  buttons.forEach(b => b.addEventListener("click", () => {{
    history.replaceState(null, "", "#" + b.dataset.tab);
    openTab(b.dataset.tab);
  }}));
  // A link to a section (#chart-3, #cleaning-2) opens the tab that holds it.
  function openFromHash() {{
    const target = location.hash ? document.getElementById(location.hash.slice(1)) : null;
    const panel = target && target.closest(".panel");
    openTab(panel ? panel.id.replace("panel-", "") : location.hash.slice(1));
    // Scroll after the browser lays out the newly shown tab.
    if (target && panel) requestAnimationFrame(() => target.scrollIntoView());
  }}
  window.addEventListener("hashchange", openFromHash);
  openFromHash();
  window.addEventListener("load", openFromHash);  // the browser's own scroll ran before the tab opened
</script>
</body>
</html>
"""


def _cleaning_sections(original_data: pd.DataFrame | None, cleaned_data: pd.DataFrame,
                       change_log: pd.DataFrame | None) -> list | None:
    """The data-cleaning comparison tables, or None when the original data is unavailable.

    Without ``original_data``, the raw CSV saved by the pipeline is cleaned again:
    a cleaned CSV read back from disk loses its data types and empty values.
    """
    from .cleaning import clean_airbnb_data_with_log
    from .comparison import _read_saved_csv, comparison_tables

    if original_data is None:
        if not RAW_DATA_PATH.exists():
            return None
        original_data = _read_saved_csv(RAW_DATA_PATH)
        cleaned_data, change_log = clean_airbnb_data_with_log(original_data)
    return comparison_tables(original_data, cleaned_data, change_log)


def write_html_report(
    charts: list[tuple[str, go.Figure]],
    output_path: str | Path,
    cleaning_sections: list | None = None,
) -> Path:
    """Write every chart to one self-contained interactive HTML page.

    ``cleaning_sections`` (from comparison.comparison_tables) adds a
    "Data cleaning" tab comparing the original and cleaned data.
    """
    from .comparison import CHANGE_COLOR, CHANGE_FILL, CLEANED_COLOR, CLEANED_FILL, comparison_html

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sections, nav = [], []
    for index, (name, figure) in enumerate(charts):
        anchor = f"chart-{index + 1}"
        nav.append(f'<a href="#{anchor}">{name}</a>')
        body = figure.to_html(
            full_html=False,
            include_plotlyjs=index == 0,  # embed plotly.js once, so the page works offline
            config={"responsive": True, "displaylogo": False},
            div_id=anchor,
        )
        sections.append(f'<section><div class="chart">{body}</div></section>')

    tab_buttons = '<button role="tab" data-tab="charts">Charts</button>'
    cleaning_panel = ""
    if cleaning_sections:
        cleaning_nav, cleaning_cards = comparison_html(cleaning_sections)
        tab_buttons += '<button role="tab" data-tab="cleaning">Data cleaning comparison</button>'
        cleaning_panel = (
            '<div class="panel" id="panel-cleaning" role="tabpanel" hidden>'
            '<p class="intro">The dataset as downloaded from Kaggle next to the cleaned dataset. '
            'Teal columns show cleaned values; red columns show what changed.</p>'
            f"<nav>{cleaning_nav}</nav>{cleaning_cards}</div>"
        )
    output_path.write_text(
        _HTML_PAGE.format(
            ink=INK, ink_secondary=INK_SECONDARY, accent=TEXT_ACCENT, font=FONT,
            cleaned=CLEANED_COLOR, cleaned_fill=CLEANED_FILL, change=CHANGE_COLOR, change_fill=CHANGE_FILL,
            tab_buttons=tab_buttons, nav="".join(nav), sections="\n".join(sections),
            cleaning_panel=cleaning_panel,
        ),
        encoding="utf-8",
    )
    return output_path


def write_pdf_report(charts: list[tuple[str, go.Figure]], output_path: str | Path) -> Path:
    """Export every chart as one PDF page (via Kaleido) and merge them into one file."""
    from pypdf import PdfWriter

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figures = [figure for _, figure in charts]
    with tempfile.TemporaryDirectory() as folder:
        pages = [Path(folder) / f"page_{i:02d}.pdf" for i in range(len(figures))]
        try:
            pio.write_images(
                figures,
                pages,
                format="pdf",
                width=[figure.layout.meta["page_width"] for figure in figures],
                height=[figure.layout.height for figure in figures],
            )
        except Exception as error:  # Kaleido raises several error types
            raise RuntimeError(
                "Plotly could not export the charts to PDF. Kaleido needs Google "
                "Chrome; install it, or run `plotly_get_chrome` once."
            ) from error

        # Kaleido skips a chart that fails to render instead of raising, so check.
        missing = [name for (name, _), page in zip(charts, pages) if not page.exists()]
        if missing:
            raise RuntimeError(f"Plotly could not export these charts: {', '.join(missing)}")

        writer = PdfWriter()
        for page in pages:
            writer.append(page)
        with output_path.open("wb") as file:
            writer.write(file)
    return output_path


def create_visualization_report(
    data: pd.DataFrame,
    output_path: str | Path | None = None,
    html_path: str | Path | None = None,
    original_data: pd.DataFrame | None = None,
    change_log: pd.DataFrame | None = None,
) -> Path:
    """Create the chart report as a PDF and as an interactive HTML page.

    Returns the PDF's path; the HTML page goes to ``html_path``
    (``reports/airbnb_listings_report.html`` by default). The HTML page also
    gets a "Data cleaning comparison" tab built from ``original_data`` (the
    downloaded data) and ``change_log``, or from the saved raw CSV when
    ``original_data`` is not given.
    """
    charts = create_charts(data)
    print("Writing the interactive HTML chart report...", flush=True)
    write_html_report(charts, html_path or REPORT_HTML_PATH,
                      _cleaning_sections(original_data, data, change_log))
    print("Exporting the charts to PDF...", flush=True)
    return write_pdf_report(charts, output_path or REPORT_PATH)
