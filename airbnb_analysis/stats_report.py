"""PDF of the statistical analysis (project Step 3), written for a general audience.

Every page avoids statistical jargon: it says what was measured, what the chart
shows, and what that means in everyday terms. The numbers come from stats.py.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure

from . import stats
from .comparison import _draw_table
from .config import (
    AVAILABILITY_COLUMN,
    BOROUGH_COLUMN,
    HOST_LISTING_COUNT_COLUMN,
    MINIMUM_NIGHTS_COLUMN,
    NUMBER_OF_REVIEWS_COLUMN,
    PRICE_COLUMN,
    REVIEW_RATING_COLUMN,
    REVIEWS_PER_MONTH_COLUMN,
    ROOM_TYPE_COLUMN,
    SERVICE_FEE_COLUMN,
    STATISTICS_REPORT_PATH,
)
from .matplotlib_style import PAGE_SIZE, finish as _finish, styled as _styled
from .palette import PRIMARY, CONTEXT, INK, INK_SECONDARY, ACCENT

SAMPLE_SIZE = 6_000  # points drawn in scatter plots (all rows are used in the calculations)

# Everyday names for each column.
FRIENDLY_NAMES = {
    PRICE_COLUMN: "Nightly price",
    SERVICE_FEE_COLUMN: "Service fee",
    MINIMUM_NIGHTS_COLUMN: "Minimum nights to book",
    NUMBER_OF_REVIEWS_COLUMN: "Total reviews",
    REVIEWS_PER_MONTH_COLUMN: "Reviews per month",
    REVIEW_RATING_COLUMN: "Star rating (1–5)",
    HOST_LISTING_COUNT_COLUMN: "Listings owned by the host",
    AVAILABILITY_COLUMN: "Days available per year",
    stats.CONSTRUCTION_YEAR_COLUMN: "Year the building was built",
}
MONEY_COLUMNS = (PRICE_COLUMN, SERVICE_FEE_COLUMN)


def _name(column: str) -> str:
    return FRIENDLY_NAMES.get(column, column.capitalize())


def _value(column: str, value: float) -> str:
    if pd.isna(value):
        return "—"
    if column == stats.CONSTRUCTION_YEAR_COLUMN:
        return f"{value:.0f}"
    text = f"{value:,.0f}" if abs(value) >= 10 or float(value).is_integer() else f"{value:,.1f}"
    return f"${text}" if column in MONEY_COLUMNS else text


def _sample(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.sample(min(SAMPLE_SIZE, len(frame)), random_state=7)


def _note(axis: plt.Axes, x: float, y: float, text: str, width: int = 60, size: float = 10.5,
          color: str = INK, heading: str | None = None) -> None:
    """Write a wrapped block of plain text, with an optional bold heading."""
    if heading:
        axis.text(x, y, heading, transform=axis.transAxes, fontsize=size + 1, fontweight="bold",
                  color=INK, va="top")
        y -= 0.07
    wrapped = "\n\n".join(textwrap.fill(p, width) for p in text.split("\n\n"))
    axis.text(x, y, wrapped, transform=axis.transAxes, fontsize=size, color=color, va="top",
              linespacing=1.45)


def _money(value: float) -> str:
    return "\\$" + f"{value:,.0f}"


# --------------------------------------------------------------------------- #
# Pages
# --------------------------------------------------------------------------- #
@_styled
def overview_page(data: pd.DataFrame, regressions: dict[str, stats.RegressionResult]) -> Figure:
    summary = stats.summary_statistics(data)
    reviews = regressions["reviews per month ~ activity"]
    fee_share = regressions["service fee ~ price"].coefficients.loc[PRICE_COLUMN, "estimate"]
    figure, axis = plt.subplots(figsize=PAGE_SIZE)
    axis.axis("off")
    _note(axis, 0, 1.0, (
        f"We looked at {len(data):,} Airbnb listings in New York City to answer simple questions: "
        "What does a typical listing look like? Are there unusual listings? Which things go up and down "
        "together? And can we predict price or popularity from the other details of a listing?"
    ), width=110, heading="What this report covers")
    findings = [
        f"A typical listing costs about {_money(summary.loc[PRICE_COLUMN, 'median'])} a night, "
        "but prices run evenly from \\$50 to \\$1,200: a cheap listing is as common as an expensive one.",
        f"The service fee is always about {fee_share:.0%} of the nightly price, so it tells us nothing new.",
        "Location and room type barely change the price. Average prices in all five boroughs are within "
        "a few dollars of each other. This suggests the price data may be simulated rather than real.",
        "Most hosts own one listing and ask for a short stay, but a small group of hosts own hundreds "
        "of listings or require stays of months.",
        f"Listings with more total reviews also get more reviews each month. Reviews, minimum stay and "
        f"availability together explain about {reviews.r_squared:.0%} of how busy a listing is.",
        "Hosts with several listings keep them open far more of the year and get more reviews, but are rated "
        "about the same. Nothing in the data predicts a high star rating; ratings look simulated, like prices.",
    ]
    axis.text(0, 0.68, "Key findings", transform=axis.transAxes, fontsize=11.5, fontweight="bold", va="top")
    y = 0.6
    for number, finding in enumerate(findings, start=1):
        lines = textwrap.fill(finding, 100)
        axis.text(0, y, f"{number}.", transform=axis.transAxes, fontsize=10.5, color=PRIMARY,
                  fontweight="bold", va="top")
        axis.text(0.03, y, lines, transform=axis.transAxes, fontsize=10.5, va="top", linespacing=1.4)
        y -= 0.045 * (lines.count("\n") + 1) + 0.04
    return _finish(figure, "Statistical Analysis in Plain English",
                   "A short guide to what the numbers say about NYC Airbnb listings.")


@_styled
def summary_page(data: pd.DataFrame) -> Figure:
    summary = stats.summary_statistics(data)
    rows = [
        [_name(column), _value(column, r["median"]), _value(column, r["mean"]),
         _value(column, r["min"]), _value(column, r["max"])]
        for column, r in summary.iterrows()
    ]
    figure, axis = plt.subplots(figsize=PAGE_SIZE)
    axis.axis("off")
    _draw_table(axis, rows, ["What we measured", "Typical (middle)", "Average", "Lowest", "Highest"],
                column_widths=[0.34, 0.165, 0.165, 0.165, 0.165], font_size=10, row_height=0.072)
    _note(axis, 0, 0.2, (
        "\"Typical\" is the middle value: half of listings are above it and half below. "
        "\"Average\" adds everything up and divides by the number of listings. When the average is much "
        "higher than the typical value (as with minimum nights, total reviews and listings per host), "
        "a few very large values are pulling the average up."
    ), width=135, size=10, color=INK_SECONDARY, heading="How to read this")
    return _finish(figure, "The Typical Listing",
                   "The middle, average, lowest and highest value for each detail of a listing.")


@_styled
def distribution_page(data: pd.DataFrame) -> Figure:
    columns = [PRICE_COLUMN, AVAILABILITY_COLUMN, REVIEW_RATING_COLUMN,
               MINIMUM_NIGHTS_COLUMN, NUMBER_OF_REVIEWS_COLUMN, REVIEWS_PER_MONTH_COLUMN]
    figure, axes = plt.subplots(2, 3, figsize=PAGE_SIZE)
    for axis, column in zip(axes.flat, columns):
        values = pd.to_numeric(data[column], errors="coerce").dropna()
        # Long-tailed columns: hide the rare extremes so the common values are visible.
        clipped = values[values <= values.quantile(0.99)] if values.skew() > 2 else values
        bins = np.arange(0.5, 6) if column == REVIEW_RATING_COLUMN else 40
        axis.hist(clipped, bins=bins, color=PRIMARY, alpha=0.85, edgecolor="white", linewidth=0.4)
        axis.axvline(values.mean(), color=ACCENT, linewidth=1.6, label=f"average {values.mean():,.1f}")
        axis.axvline(values.median(), color=INK, linewidth=1.2, linestyle="--",
                     label=f"typical {values.median():,.1f}")
        axis.set_title(_name(column), fontsize=10)
        axis.legend(fontsize=8, loc="best", frameon=True, facecolor="white", edgecolor="none",
                    framealpha=0.92)
        axis.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
        if axis in axes[:, 0]:
            axis.set_ylabel("Number of listings")
    figure.text(0.04, 0.075, textwrap.fill(
        "Each bar counts how many listings fall in that range. A flat shape (price, rating) means every value is "
        "about equally common. A tall bar on the left with a long tail (minimum nights, reviews) means most listings "
        "have small values and only a few have large ones. The rarest 1% of extreme values are left off those charts.",
        150), fontsize=9, color=INK_SECONDARY, va="top", linespacing=1.4)
    return _finish_keep_layout(figure, "How Values Are Spread Out",
                               "Teal line = average, dashed line = typical (middle) value.")


def _finish_keep_layout(figure: Figure, title: str, subtitle: str) -> Figure:
    """Like finish(), but keeps room at the bottom for a note."""
    figure.suptitle(title, x=0.04, y=0.965, ha="left", fontsize=17, fontweight="bold", color=INK)
    figure.text(0.04, 0.905, subtitle, ha="left", fontsize=10.5, color=INK_SECONDARY)
    figure.tight_layout(rect=(0.02, 0.1, 0.98, 0.9))
    return figure


@_styled
def outlier_page(data: pd.DataFrame) -> Figure:
    table = stats.outlier_summary(data)
    table = table[table["IQR outliers %"] > 0].sort_values("IQR outliers %")
    figure, (chart_axis, text_axis) = plt.subplots(1, 2, figsize=PAGE_SIZE,
                                                   gridspec_kw={"width_ratios": [1.3, 1]})
    names = [_name(c) for c in table.index]
    shares = table["IQR outliers %"].astype(float)
    chart_axis.barh(names, shares, color=ACCENT, height=0.55)
    for y, (column, share) in enumerate(shares.items()):
        chart_axis.text(share + 0.004, y, f"{share:.0%}  (above {_value(column, table.loc[column, 'upper fence'])})",
                        va="center", fontsize=9.5, color=INK_SECONDARY)
    chart_axis.set_xlim(0, shares.max() * 1.7)
    chart_axis.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0%}"))
    chart_axis.set_xlabel("Share of listings with an unusually high value")
    chart_axis.grid(axis="x")
    chart_axis.grid(axis="y", visible=False)
    text_axis.axis("off")
    summary = stats.summary_statistics(data)
    _note(text_axis, 0, 1.0, (
        "We call a value unusual when it is far above what most listings have. For example, most listings ask "
        f"for {_value(MINIMUM_NIGHTS_COLUMN, summary.loc[MINIMUM_NIGHTS_COLUMN, 'median'])} nights or fewer, "
        "so a listing that asks for 30 nights stands out.\n\n"
        f"Some hosts manage up to {_value(HOST_LISTING_COUNT_COLUMN, summary.loc[HOST_LISTING_COUNT_COLUMN, 'max'])} "
        "listings, and some require stays of a full year. These are likely businesses or long-term rentals, "
        "not people renting out a spare room.\n\n"
        "Price, service fee, rating and availability have no unusual values: they all stay within normal limits."
    ), width=48, heading="What counts as unusual?")
    return _finish(figure, "Unusual Listings",
                   "A few listings have values far outside the normal range. The number in brackets is where \"unusual\" starts.")


def _strength(value: float) -> str:
    size = abs(value)
    word = "very strong" if size > 0.9 else "moderate" if size > 0.4 else "weak" if size > 0.1 else "none"
    return word + ("" if word == "none" else (", together" if value > 0 else ", opposite"))


@_styled
def correlation_page(data: pd.DataFrame) -> Figure:
    pairs = stats.strongest_correlations(data, top=6).iloc[::-1]
    figure, (chart_axis, text_axis) = plt.subplots(1, 2, figsize=PAGE_SIZE,
                                                   gridspec_kw={"width_ratios": [1.5, 1]})
    labels = [f"{_name(a)}\n& {_name(b)}" for a, b in zip(pairs["column A"], pairs["column B"])]
    values = pairs["correlation"].abs()
    colors = [PRIMARY if v > 0.4 else CONTEXT for v in values]
    chart_axis.barh(labels, values, color=colors, height=0.6)
    for y, value in enumerate(pairs["correlation"]):
        chart_axis.text(abs(value) + 0.02, y, _strength(value), va="center", fontsize=9.5, color=INK_SECONDARY)
    chart_axis.set_xlim(0, 1.45)
    chart_axis.set_xticks([0, 0.25, 0.5, 0.75, 1])
    chart_axis.set_xticklabels(["none", "", "medium", "", "perfect"])
    chart_axis.set_xlabel("How closely the two move together")
    chart_axis.tick_params(axis="y", labelsize=8.5)
    chart_axis.grid(axis="x")
    chart_axis.grid(axis="y", visible=False)
    text_axis.axis("off")
    _note(text_axis, 0, 1.0, (
        "Two things are linked when one tends to rise as the other rises (\"together\") or falls "
        "(\"opposite\").\n\n"
        "Price and service fee move in perfect step: the fee is a fixed slice of the price.\n\n"
        "Listings with more total reviews also get more reviews each month, which makes sense: "
        "busy listings collect reviews faster.\n\n"
        "Everything else is only weakly linked. Price is not linked to rating, reviews, or anything "
        "else besides the fee.\n\n"
        "Being linked does not prove that one thing causes the other."
    ), width=44, heading="What this means")
    return _finish(figure, "What Moves Together?",
                   "The six pairs of listing details that are most closely linked.")


@_styled
def fee_regression_page(data: pd.DataFrame, result: stats.RegressionResult) -> Figure:
    figure, (axis, text_axis) = plt.subplots(1, 2, figsize=PAGE_SIZE, gridspec_kw={"width_ratios": [1.5, 1]})
    points = _sample(data[[PRICE_COLUMN, SERVICE_FEE_COLUMN]].dropna())
    axis.scatter(points[PRICE_COLUMN], points[SERVICE_FEE_COLUMN], s=6, color=PRIMARY, alpha=0.35, linewidths=0)
    x = np.array([points[PRICE_COLUMN].min(), points[PRICE_COLUMN].max()])
    intercept, slope = result.coefficients["estimate"]
    axis.plot(x, intercept + slope * x, color=ACCENT, linewidth=2, label=f"fee = {slope:.0%} of price")
    axis.set_xlabel("Nightly price ($)")
    axis.set_ylabel("Service fee ($)")
    axis.legend(loc="upper left", fontsize=10)
    text_axis.axis("off")
    _note(text_axis, 0, 1.0, (
        "Each dot is one listing. The dots fall exactly on a straight line, which means the service fee "
        f"is always {slope:.0%} of the nightly price.\n\n"
        f"Example: a {_money(500)} listing has a {_money(500 * slope)} fee; a {_money(1000)} listing has a "
        f"{_money(1000 * slope)} fee.\n\n"
        "Because the fee is just a fixed share of the price, it adds no new information. "
        "Knowing one tells you the other."
    ), width=42, heading="What this means")
    return _finish(figure, "Prediction 1: Can Price Predict the Service Fee?",
                   "Yes, perfectly. The fee is a set percentage of the price.")


@_styled
def reviews_regression_page(data: pd.DataFrame, result: stats.RegressionResult) -> Figure:
    estimates = result.coefficients["estimate"]
    effects = pd.Series({
        "10 more total reviews": estimates[NUMBER_OF_REVIEWS_COLUMN] * 10,
        "7 more minimum nights": estimates[MINIMUM_NIGHTS_COLUMN] * 7,
        "30 more days available": estimates[AVAILABILITY_COLUMN] * 30,
    })
    figure, (chart_axis, text_axis) = plt.subplots(1, 2, figsize=PAGE_SIZE, gridspec_kw={"width_ratios": [1.3, 1]})
    chart_axis.barh(effects.index[::-1], effects[::-1], height=0.5,
                    color=[PRIMARY if v > 0 else ACCENT for v in effects[::-1]])
    chart_axis.axvline(0, color=INK_SECONDARY, linewidth=0.8)
    for y, value in enumerate(effects[::-1]):
        chart_axis.text(value + (0.006 if value >= 0 else -0.006), y, f"{value:+.2f} reviews/month",
                        va="center", ha="left" if value >= 0 else "right", fontsize=9.5, color=INK_SECONDARY)
    span = effects.abs().max() * 2.4
    chart_axis.set_xlim(-span, span)
    chart_axis.set_xlabel("Change in reviews per month")
    chart_axis.grid(axis="x")
    chart_axis.grid(axis="y", visible=False)
    text_axis.axis("off")
    _note(text_axis, 0, 1.0, (
        "We used reviews per month as a sign of how often a listing gets booked, and asked what makes it go up "
        "or down.\n\n"
        "Listings with more total reviews get booked more often. Listings that demand longer minimum stays "
        "get booked less often. Being available more days of the year helps only a little.\n\n"
        f"Together these three details explain about {result.r_squared:.0%} of the difference in how busy "
        "listings are. The rest comes from things not in the data, such as photos, location or the host."
    ), width=44, heading="What this means")
    return _finish(figure, "Prediction 2: What Makes a Listing Busy?",
                   "How each change, on its own, shifts the number of reviews a listing gets each month.")


@_styled
def price_regression_page(data: pd.DataFrame, result: stats.RegressionResult) -> Figure:
    figure, axes = plt.subplots(1, 3, figsize=PAGE_SIZE, gridspec_kw={"width_ratios": [1, 1, 1.05]})
    overall = pd.to_numeric(data[PRICE_COLUMN], errors="coerce").mean()
    for axis, group, title in ((axes[0], BOROUGH_COLUMN, "By borough"), (axes[1], ROOM_TYPE_COLUMN, "By room type")):
        means = stats.price_by_group(data, group)["mean"]
        axis.barh([g.title() for g in means.index][::-1], means[::-1], color=PRIMARY, height=0.6)
        for y, value in enumerate(means[::-1]):
            axis.text(value + 15, y, f"${value:,.0f}", va="center", fontsize=9, color=INK_SECONDARY)
        axis.axvline(overall, color=ACCENT, linewidth=1.2, linestyle="--")
        axis.set_xlim(0, 900)
        axis.set_title(title, fontsize=10.5)
        axis.set_xlabel("Average nightly price ($)")
        axis.tick_params(axis="y", labelsize=8.5)
        axis.grid(axis="x")
        axis.grid(axis="y", visible=False)
    axes[2].axis("off")
    _note(axes[2], 0.04, 1.0, (
        f"Every bar is close to the overall average of {_money(overall)} (dashed line). A Manhattan "
        "apartment costs about the same as a shared room in Staten Island.\n\n"
        "We also checked whether reviews, rating, minimum stay, availability, host size or building age "
        f"help predict price. Together they explain less than {max(result.r_squared, 0.001):.1%} of the "
        "difference in prices: essentially nothing.\n\n"
        "In real life these things matter a lot, so the prices in this dataset were likely randomly "
        "generated. Conclusions about price should be treated with caution."
    ), width=34, heading="What this means")
    return _finish(figure, "Prediction 3: What Drives the Price?",
                   "Nothing in the data does. Prices look the same whatever the location or room type.")


# --------------------------------------------------------------------------- #
# Research questions 4 and 5, and limitations
# --------------------------------------------------------------------------- #
HOST_TEST_NAMES = {
    REVIEW_RATING_COLUMN: "Star rating (1–5)",
    NUMBER_OF_REVIEWS_COLUMN: "Total reviews",
    REVIEWS_PER_MONTH_COLUMN: "Reviews per month",
    AVAILABILITY_COLUMN: "Days available per year",
    PRICE_COLUMN: "Nightly price",
}


@_styled
def host_type_page(data: pd.DataFrame) -> Figure:
    tests = stats.host_type_difference_tests(data)
    comparison = stats.host_type_comparison(data)
    rows = []
    for column, r in tests.iterrows():
        real = abs(r["t value"]) > 2
        rows.append([
            HOST_TEST_NAMES[column], _value(column, r["single-listing mean"]) if column != REVIEW_RATING_COLUMN
            else f"{r['single-listing mean']:.2f}",
            _value(column, r["multi-listing mean"]) if column != REVIEW_RATING_COLUMN else f"{r['multi-listing mean']:.2f}",
            f"{r['difference %']:+.0%}" if abs(r["difference %"]) >= 0.005 else "0%",
            f"{r['t value']:.1f}", "yes" if real else "no (chance)",
        ])
    figure, axis = plt.subplots(figsize=PAGE_SIZE)
    axis.axis("off")
    _draw_table(axis, rows, ["What we measured", "1 listing (avg)", "2+ listings (avg)", "Difference",
                             "Test score (t)", "Real difference?"],
                column_widths=[0.25, 0.15, 0.15, 0.13, 0.14, 0.18], font_size=10.5, row_height=0.085)
    single, multi = comparison.loc[stats.SINGLE_HOST], comparison.loc[stats.MULTI_HOST]
    _note(axis, 0, 0.42, (
        f"We split listings by whether their host has one listing ({single['listings']:,.0f} listings) or two "
        f"or more ({multi['listings']:,.0f}, {multi['share of listings']:.0%}). The test score says whether a "
        "difference is bigger than chance would produce; above 2 means it is real.\n\n"
        f"Multi-listing hosts keep their listings open far more of the year (median {multi['median_availability']:.0f} "
        f"days against {single['median_availability']:.0f}) and collect more reviews, both in total and per month. "
        "That fits professional hosts who rent all year rather than people renting a spare room now and then.\n\n"
        f"Their ratings are higher by only {multi['average_rating'] - single['average_rating']:.2f} stars: real, "
        "but too small for a guest to notice. Prices are the same."
    ), width=140, size=10, heading="What this means")
    return _finish(figure, "Research Question 4: Do Multi-Listing Hosts Perform Differently?",
                   "Average values for listings of single-listing and multi-listing hosts.")


RATING_DETAIL_NAMES = {
    ROOM_TYPE_COLUMN: "Room type",
    BOROUGH_COLUMN: "Borough",
    stats.INSTANT_BOOKABLE_COLUMN: "Instant booking",
    stats.HOST_VERIFIED_COLUMN: "Host identity",
    stats.CANCELLATION_COLUMN: "Cancellation policy",
}


@_styled
def rating_drivers_page(data: pd.DataFrame, result: stats.RegressionResult) -> Figure:
    groups = stats.rating_by_category(data)
    correlations = stats.rating_correlations(data)
    overall = pd.to_numeric(data[REVIEW_RATING_COLUMN], errors="coerce").mean()
    figure, (axis, text_axis) = plt.subplots(1, 2, figsize=PAGE_SIZE, gridspec_kw={"width_ratios": [1.45, 1]})
    labels, values, colors, y = [], [], [], 0
    positions = []
    for detail, table in groups.groupby(level="detail", sort=False):
        for (_, value), row in table.iterrows():
            labels.append(f"{RATING_DETAIL_NAMES.get(detail, detail)}: {str(value).replace('True', 'yes').replace('False', 'no')}")
            values.append(row["average_rating"])
            colors.append(ACCENT if row["rated_listings"] < 1000 else PRIMARY)
            positions.append(y)
            y += 1
        y += 0.6
    axis.hlines(positions, 1, values, color=CONTEXT, linewidth=1)
    axis.scatter(values, positions, color=colors, s=36, zorder=3)
    axis.axvline(overall, color=INK_SECONDARY, linestyle="--", linewidth=1)
    axis.text(overall, -1.2, f" all listings {overall:.2f}", fontsize=8.5, color=INK_SECONDARY)
    axis.set_yticks(positions)
    axis.set_yticklabels(labels, fontsize=8.5)
    axis.invert_yaxis()
    axis.set_xlim(1, 5)
    axis.set_xlabel("Average star rating (1–5)")
    axis.grid(axis="y", visible=False)
    text_axis.axis("off")
    strongest = correlations.abs().max()
    _note(text_axis, 0, 1.0, (
        "Each dot is the average star rating of one group of listings. Teal dots are small groups "
        "(under 1,000 rated listings), so their averages are less reliable.\n\n"
        f"Every group sits within a few tenths of a star of the overall average of {overall:.2f}. "
        f"Price, reviews, minimum stay, availability, host size and building age are no better: none is linked "
        f"to rating by more than {strongest:.2f} on a scale where 1 is a perfect link.\n\n"
        f"Putting every detail into one prediction explains only {result.r_squared:.1%} of the difference in "
        "ratings. Ratings are spread almost evenly from 1 to 5 stars, much like prices, so they also look "
        "simulated. Nothing in the data predicts a high rating."
    ), width=44, size=10, heading="What this means")
    return _finish(figure, "Research Question 5: What Goes With Higher Ratings?",
                   "Average star rating for each group of listings; the dashed line is the average of all listings.")


@_styled
def limitations_page(data: pd.DataFrame, regressions: dict[str, stats.RegressionResult],
                     rating_result: stats.RegressionResult) -> Figure:
    figure, axis = plt.subplots(figsize=PAGE_SIZE)
    axis.axis("off")
    price = regressions["price ~ listing features"]
    limitations = [
        ("Prices look randomly generated.",
         f"Prices are spread evenly from \\$50 to \\$1,200, every borough averages within a few dollars of the "
         f"others, and listing details explain {max(price.r_squared, 0.0001):.2%} of price. In real markets "
         "location and room type drive price. Our answers about price (research questions 1–3) describe this "
         "dataset, not the real NYC market."),
        ("Star ratings look randomly generated too.",
         f"Ratings are spread almost evenly over 1–5 stars and every detail together explains "
         f"{rating_result.r_squared:.1%} of them, so the rating answers (questions 3–5) carry the same caution."),
        ("Hosts cannot be linked by id.",
         "'host id' is unique to almost every listing, so a host's listings cannot be grouped. We used the "
         "host listing count column to tell single-listing from multi-listing hosts."),
        ("Snapshot, not history.",
         "Each listing appears once, with its last review date. The data cannot show how prices, availability "
         "or ratings changed over time."),
        ("Dataset source.",
         "The pipeline downloads the Kaggle dataset cited in the project overview, ahmed1metawea/airbnb-open-"
         "data-new-york-city-listings-20192022. We checked it against the original upload "
         "(arianazmoudeh/airbnbopendata): both hold the same 102,599 listings with identical values."),
    ]
    y = 1.0
    for heading, text in limitations:
        axis.text(0, y, heading, transform=axis.transAxes, fontsize=11.5, fontweight="bold", color=INK, va="top")
        lines = textwrap.fill(text, 135)
        axis.text(0, y - 0.055, lines, transform=axis.transAxes, fontsize=10.5, color=INK_SECONDARY,
                  va="top", linespacing=1.4)
        y -= 0.055 + 0.042 * (lines.count("\n") + 1) + 0.05
    return _finish(figure, "Limitations",
                   "What the data can and cannot tell us. Read the findings with these in mind.")


def create_statistics_report(data: pd.DataFrame, output_path: str | Path | None = None) -> Path:
    """Write the statistical analysis PDF and return its path."""
    output_path = Path(output_path or STATISTICS_REPORT_PATH)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    regressions = stats.project_regressions(data)
    rating_result = stats.rating_regression(data)
    pages = (
        ("Overview", lambda: overview_page(data, regressions)),
        ("The typical listing", lambda: summary_page(data)),
        ("How values are spread", lambda: distribution_page(data)),
        ("Unusual listings", lambda: outlier_page(data)),
        ("What moves together", lambda: correlation_page(data)),
        ("Prediction: service fee", lambda: fee_regression_page(data, regressions["service fee ~ price"])),
        ("Prediction: busy listings", lambda: reviews_regression_page(data, regressions["reviews per month ~ activity"])),
        ("Prediction: price", lambda: price_regression_page(data, regressions["price ~ listing features"])),
        ("Research question 4: host types", lambda: host_type_page(data)),
        ("Research question 5: ratings", lambda: rating_drivers_page(data, rating_result)),
        ("Limitations", lambda: limitations_page(data, regressions, rating_result)),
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
