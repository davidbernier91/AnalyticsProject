from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import StrMethodFormatter

from .config import (
    AVAILABILITY_COLUMN,
    BOROUGH_COLUMN,
    HOST_ID_COLUMN,
    HOST_LISTING_COUNT_COLUMN,
    LAST_REVIEW_COLUMN,
    LATITUDE_COLUMN,
    LONGITUDE_COLUMN,
    MINIMUM_NIGHTS_COLUMN,
    NEIGHBOURHOOD_COLUMN,
    NUMBER_OF_REVIEWS_COLUMN,
    PRICE_COLUMN,
    REVIEW_RATING_COLUMN,
    REVIEWS_PER_MONTH_COLUMN,
    ROOM_TYPE_COLUMN,
    REPORT_PATH,
)
from .analytics import create_report


def _require_columns(data: pd.DataFrame, columns: tuple[str, ...]) -> None:
    """Raise a clear error if a chart's input columns are unavailable."""
    missing_columns = [column for column in columns if column not in data.columns]
    if missing_columns:
        raise ValueError(f"Chart requires columns: {', '.join(missing_columns)}")


def plot_price_by_room_type(
    data: pd.DataFrame,
    report: dict[str, pd.DataFrame] | None = None,
) -> Figure:
    """Compare median nightly prices for the different room types."""
    if report is None:
        report = create_report(data)

    room_types = report["room types"]
    labels = room_types[ROOM_TYPE_COLUMN].fillna("Missing").astype(str)

    figure, axis = plt.subplots()
    axis.bar(labels, room_types["median_price"])
    axis.set(
        title="Median Nightly Price by Room Type",
        xlabel="Room type",
        ylabel="Median price ($)",
    )
    axis.tick_params(axis="x", labelrotation=25)
    figure.tight_layout()
    return figure


def plot_listings_by_borough(
    data: pd.DataFrame,
    report: dict[str, pd.DataFrame] | None = None,
) -> Figure:
    """Compare the number of listings in each borough."""
    if report is None:
        report = create_report(data)

    boroughs = report["boroughs"]
    labels = (
        boroughs[BOROUGH_COLUMN]
        .fillna("Missing")
        .astype(str)
        .str.title()
    )

    figure, axis = plt.subplots()
    axis.bar(labels, boroughs["listings"])
    axis.set(
        title="Airbnb Listings by Borough",
        xlabel="Borough",
        ylabel="Number of listings",
    )
    axis.tick_params(axis="x", labelrotation=25)
    figure.tight_layout()
    return figure


def plot_price_distribution(data: pd.DataFrame) -> Figure:
    """Show how nightly listing prices are distributed."""
    prices = data[PRICE_COLUMN].dropna()

    figure, axis = plt.subplots()
    axis.hist(prices, bins=40)
    axis.set(
        title="Nightly Price Distribution",
        xlabel="Price per night ($)",
        ylabel="Number of listings",
    )
    axis.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    figure.tight_layout()
    return figure


def plot_price_map(data: pd.DataFrame) -> Figure:
    """Plot listing locations with color representing nightly price."""
    _require_columns(data, (LATITUDE_COLUMN, LONGITUDE_COLUMN, PRICE_COLUMN))
    map_data = data[
        [LATITUDE_COLUMN, LONGITUDE_COLUMN, PRICE_COLUMN]
    ].apply(pd.to_numeric, errors="coerce").dropna()
    map_data = map_data.astype(float)
    map_data = map_data[
        map_data[PRICE_COLUMN].gt(0)
        & map_data[LATITUDE_COLUMN].between(-90, 90)
        & map_data[LONGITUDE_COLUMN].between(-180, 180)
    ]
    if map_data.empty:
        raise ValueError("No valid coordinates and prices are available for the map")

    color_limit = map_data[PRICE_COLUMN].quantile(0.95)
    figure, axis = plt.subplots()
    points = axis.scatter(
        map_data[LONGITUDE_COLUMN],
        map_data[LATITUDE_COLUMN],
        c=map_data[PRICE_COLUMN].clip(upper=color_limit),
        s=8,
        alpha=0.55,
        cmap="viridis",
    )
    figure.colorbar(points, ax=axis, label="Nightly price ($, capped at 95th percentile)")
    axis.set(
        title="NYC Listing Locations and Nightly Prices",
        xlabel="Longitude",
        ylabel="Latitude",
        aspect="equal",
    )
    figure.tight_layout()
    return figure


def plot_listing_density_hexbin(data: pd.DataFrame) -> Figure:
    """Show listing density by location using hexagonal bins."""
    _require_columns(data, (LATITUDE_COLUMN, LONGITUDE_COLUMN))
    coordinates = data[
        [LATITUDE_COLUMN, LONGITUDE_COLUMN]
    ].apply(pd.to_numeric, errors="coerce").dropna()
    coordinates = coordinates.astype(float)
    coordinates = coordinates[
        coordinates[LATITUDE_COLUMN].between(-90, 90)
        & coordinates[LONGITUDE_COLUMN].between(-180, 180)
    ]
    if coordinates.empty:
        raise ValueError("No valid coordinates are available for the density map")

    figure, axis = plt.subplots()
    bins = axis.hexbin(
        coordinates[LONGITUDE_COLUMN],
        coordinates[LATITUDE_COLUMN],
        gridsize=45,
        mincnt=1,
        bins="log",
        cmap="inferno",
    )
    figure.colorbar(bins, ax=axis, label="Listings per hexagon (log scale)")
    axis.set(
        title="NYC Airbnb Listing Density",
        xlabel="Longitude",
        ylabel="Latitude",
        aspect="equal",
    )
    figure.tight_layout()
    return figure


def plot_neighbourhood_price_heatmap(data: pd.DataFrame) -> Figure:
    """Compare median prices by room type across the 12 busiest neighbourhoods."""
    _require_columns(
        data,
        (NEIGHBOURHOOD_COLUMN, ROOM_TYPE_COLUMN, PRICE_COLUMN),
    )
    chart_data = data[
        [NEIGHBOURHOOD_COLUMN, ROOM_TYPE_COLUMN, PRICE_COLUMN]
    ].copy()
    chart_data[PRICE_COLUMN] = pd.to_numeric(
        chart_data[PRICE_COLUMN],
        errors="coerce",
    )
    chart_data = chart_data.dropna(subset=[PRICE_COLUMN, NEIGHBOURHOOD_COLUMN])
    busiest_neighbourhoods = (
        chart_data[NEIGHBOURHOOD_COLUMN].value_counts().head(12).index
    )
    chart_data = chart_data[
        chart_data[NEIGHBOURHOOD_COLUMN].isin(busiest_neighbourhoods)
    ]
    median_prices = chart_data.pivot_table(
        index=ROOM_TYPE_COLUMN,
        columns=NEIGHBOURHOOD_COLUMN,
        values=PRICE_COLUMN,
        aggfunc="median",
    )
    if median_prices.empty:
        raise ValueError("No neighbourhood prices are available for the heatmap")

    price_values = median_prices.to_numpy(dtype=float, na_value=np.nan)
    figure_width = max(10, len(median_prices.columns) * 0.8)
    figure, axis = plt.subplots(figsize=(figure_width, 5))
    image = axis.imshow(price_values, aspect="auto", cmap="YlOrRd")
    axis.set(
        title="Median Nightly Price by Room Type and Neighbourhood",
        xlabel="Neighbourhood (12 with most listings)",
        ylabel="Room type",
        xticks=range(len(median_prices.columns)),
        xticklabels=median_prices.columns,
        yticks=range(len(median_prices.index)),
        yticklabels=median_prices.index,
    )
    axis.tick_params(axis="x", labelrotation=45)

    for row in range(len(median_prices.index)):
        for column in range(len(median_prices.columns)):
            price = price_values[row, column]
            if pd.notna(price):
                axis.text(column, row, f"${price:.0f}", ha="center", va="center")

    figure.colorbar(image, ax=axis, label="Median nightly price ($)")
    figure.tight_layout()
    return figure


def plot_price_spread_by_room_type(data: pd.DataFrame) -> Figure:
    """Show price variation by room type on a log scale, excluding extreme tails."""
    _require_columns(data, (ROOM_TYPE_COLUMN, PRICE_COLUMN))
    chart_data = data[[ROOM_TYPE_COLUMN, PRICE_COLUMN]].copy()
    chart_data[PRICE_COLUMN] = pd.to_numeric(
        chart_data[PRICE_COLUMN],
        errors="coerce",
    )
    chart_data = chart_data.dropna()
    chart_data = chart_data[chart_data[PRICE_COLUMN] > 0]
    if chart_data.empty:
        raise ValueError("No positive prices are available for the room type plot")

    upper_limit = chart_data[PRICE_COLUMN].quantile(0.99)
    chart_data = chart_data[chart_data[PRICE_COLUMN] <= upper_limit]
    room_types = chart_data[ROOM_TYPE_COLUMN].drop_duplicates().tolist()
    price_groups = [
        chart_data.loc[
            chart_data[ROOM_TYPE_COLUMN] == room_type,
            PRICE_COLUMN,
        ]
        for room_type in room_types
    ]

    figure, axis = plt.subplots()
    axis.boxplot(price_groups, showfliers=False)
    axis.set_yscale("log")
    axis.set(
        title="Nightly Price Spread by Room Type (up to 99th percentile)",
        xlabel="Room type",
        ylabel="Price per night ($, log scale)",
        xticks=range(1, len(room_types) + 1),
        xticklabels=room_types,
    )
    axis.tick_params(axis="x", labelrotation=25)
    figure.tight_layout()
    return figure


def plot_availability_vs_price(data: pd.DataFrame) -> Figure:
    """Compare listing availability and price, using room type as the color."""
    _require_columns(data, (AVAILABILITY_COLUMN, PRICE_COLUMN, ROOM_TYPE_COLUMN))
    chart_data = data[
        [AVAILABILITY_COLUMN, PRICE_COLUMN, ROOM_TYPE_COLUMN]
    ].copy()
    chart_data[AVAILABILITY_COLUMN] = pd.to_numeric(
        chart_data[AVAILABILITY_COLUMN],
        errors="coerce",
    )
    chart_data[PRICE_COLUMN] = pd.to_numeric(
        chart_data[PRICE_COLUMN],
        errors="coerce",
    )
    chart_data = chart_data.dropna()
    chart_data = chart_data[
        chart_data[PRICE_COLUMN].gt(0)
        & chart_data[AVAILABILITY_COLUMN].between(0, 365)
    ]
    if chart_data.empty:
        raise ValueError("No valid price and availability rows are available")

    if len(chart_data) > 5000:
        chart_data = chart_data.sample(5000, random_state=0)

    figure, axis = plt.subplots()
    for room_type, group in chart_data.groupby(ROOM_TYPE_COLUMN, dropna=False):
        axis.scatter(
            group[AVAILABILITY_COLUMN],
            group[PRICE_COLUMN],
            s=12,
            alpha=0.35,
            label=str(room_type),
        )

    axis.set_yscale("log")
    axis.set(
        title="Availability and Nightly Price by Room Type",
        xlabel="Days available in a year",
        ylabel="Price per night ($, log scale)",
    )
    axis.legend(title="Room type")
    figure.tight_layout()
    return figure


def plot_review_activity_timeline(data: pd.DataFrame) -> Figure:
    """Plot monthly last-review counts and their three-month rolling average."""
    _require_columns(data, (LAST_REVIEW_COLUMN,))
    review_dates = pd.to_datetime(data[LAST_REVIEW_COLUMN], errors="coerce").dropna()
    if review_dates.empty:
        raise ValueError("No valid review dates are available for the timeline")

    monthly_reviews = review_dates.dt.to_period("M").value_counts().sort_index()
    monthly_reviews.index = monthly_reviews.index.to_timestamp()
    rolling_average = monthly_reviews.rolling(3, min_periods=1).mean()

    figure, axis = plt.subplots()
    axis.bar(
        monthly_reviews.index,
        monthly_reviews.values,
        width=25,
        alpha=0.45,
        label="Listings with a review that month",
    )
    axis.plot(
        rolling_average.index,
        rolling_average.values,
        color="darkred",
        linewidth=2,
        label="Three-month average",
    )
    axis.set(
        title="Listing Last-Review Activity Over Time",
        xlabel="Month",
        ylabel="Number of listings",
    )
    axis.legend()
    figure.autofmt_xdate()
    figure.tight_layout()
    return figure


def plot_host_listing_pareto(data: pd.DataFrame) -> Figure:
    """Show the top 20 hosts' listing counts and cumulative share."""
    _require_columns(data, (HOST_ID_COLUMN,))
    host_counts = data[HOST_ID_COLUMN].dropna().value_counts().head(20)
    if host_counts.empty:
        raise ValueError("No host IDs are available for the host chart")

    cumulative_share = host_counts.cumsum() / data[HOST_ID_COLUMN].notna().sum() * 100
    host_ranks = np.arange(1, len(host_counts) + 1)

    figure, axis = plt.subplots()
    axis.bar(host_ranks, host_counts.values, color="steelblue")
    axis.set(
        title="Listing Concentration Among the Top 20 Hosts",
        xlabel="Host rank",
        ylabel="Number of listings",
        xticks=host_ranks,
    )

    cumulative_axis = axis.twinx()
    cumulative_axis.plot(
        host_ranks,
        cumulative_share.values,
        color="darkorange",
        marker="o",
    )
    cumulative_axis.set_ylabel("Cumulative share of listings (%)")
    cumulative_axis.set_ylim(0, 100)
    figure.tight_layout()
    return figure


def plot_listing_profiles(data: pd.DataFrame) -> Figure:
    """Compare scaled listing features with a parallel-coordinates chart."""
    candidate_columns = (
        PRICE_COLUMN,
        AVAILABILITY_COLUMN,
        NUMBER_OF_REVIEWS_COLUMN,
        MINIMUM_NIGHTS_COLUMN,
        REVIEWS_PER_MONTH_COLUMN,
        REVIEW_RATING_COLUMN,
        HOST_LISTING_COUNT_COLUMN,
    )
    numeric_data = pd.DataFrame(index=data.index)
    for column in candidate_columns:
        if column in data.columns:
            numeric_data[column] = pd.to_numeric(data[column], errors="coerce")

    usable_columns = [
        column for column in numeric_data
        if numeric_data[column].notna().sum() >= 2
    ]
    if len(usable_columns) < 3:
        raise ValueError("At least three numeric listing features are needed")

    chart_data = numeric_data[usable_columns].dropna()
    if chart_data.empty:
        raise ValueError("No complete listing rows are available for profile chart")

    if ROOM_TYPE_COLUMN in data.columns:
        chart_data[ROOM_TYPE_COLUMN] = data.loc[
            chart_data.index,
            ROOM_TYPE_COLUMN,
        ].fillna("missing")
    else:
        chart_data[ROOM_TYPE_COLUMN] = "all listings"

    if len(chart_data) > 250:
        chart_data = chart_data.sample(250, random_state=0)

    scaled_data = pd.DataFrame(index=chart_data.index)
    for column in usable_columns:
        values = chart_data[column].to_numpy(dtype=float)
        lower = np.quantile(values, 0.01)
        upper = np.quantile(values, 0.99)
        if upper == lower:
            scaled_data[column] = 0.5
        else:
            scaled_data[column] = (np.clip(values, lower, upper) - lower) / (
                upper - lower
            )

    room_types = chart_data[ROOM_TYPE_COLUMN].astype(str)
    unique_room_types = room_types.unique()
    colors = plt.get_cmap("tab10")
    room_type_colors = {
        room_type: colors(index % 10)
        for index, room_type in enumerate(unique_room_types)
    }

    figure, axis = plt.subplots(figsize=(10, 5))
    positions = np.arange(len(usable_columns))
    for row_index in scaled_data.index:
        axis.plot(
            positions,
            scaled_data.loc[row_index],
            color=room_type_colors[room_types.loc[row_index]],
            alpha=0.08,
            linewidth=0.7,
        )

    legend_items = [
        Line2D([0], [0], color=room_type_colors[room_type], label=room_type)
        for room_type in unique_room_types
    ]
    axis.set(
        title="Listing Profiles by Room Type",
        xlabel="Listing feature (scaled to 0–1)",
        ylabel="Relative value",
        xticks=positions,
        xticklabels=usable_columns,
        ylim=(0, 1),
    )
    axis.tick_params(axis="x", labelrotation=25)
    axis.legend(handles=legend_items, title="Room type")
    figure.tight_layout()
    return figure


def create_visualization_report(
    data: pd.DataFrame,
    output_path: str | Path | None = None,
) -> Path:
    """Create a PDF with the main Airbnb listing charts."""
    if output_path is None:
        output_path = REPORT_PATH

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report = create_report(data)

    plot_functions = (
        ("Median price by room type", lambda: plot_price_by_room_type(data, report)),
        ("Listings by borough", lambda: plot_listings_by_borough(data, report)),
        ("Price distribution", lambda: plot_price_distribution(data)),
        ("Price map", lambda: plot_price_map(data)),
        ("Listing density map", lambda: plot_listing_density_hexbin(data)),
        ("Neighbourhood price heatmap", lambda: plot_neighbourhood_price_heatmap(data)),
        ("Price spread by room type", lambda: plot_price_spread_by_room_type(data)),
        ("Availability versus price", lambda: plot_availability_vs_price(data)),
        ("Review activity timeline", lambda: plot_review_activity_timeline(data)),
        ("Host listing concentration", lambda: plot_host_listing_pareto(data)),
        ("Listing profiles", lambda: plot_listing_profiles(data)),
    )

    with PdfPages(output_path) as pdf:
        for title, create_plot in plot_functions:
            print(f"Creating chart: {title}", flush=True)
            figure = create_plot()
            try:
                pdf.savefig(figure)
            finally:
                plt.close(figure)

    return output_path
