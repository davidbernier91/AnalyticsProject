"""Statistical analysis of the cleaned listings (project Step 3).

Every function takes the cleaned DataFrame and returns a pandas object, so the
results can be printed or drawn into the PDF report.
Only pandas and NumPy are used: regressions are ordinary least squares solved
with ``numpy.linalg.lstsq``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import (
    AVAILABILITY_COLUMN,
    BOROUGH_COLUMN,
    HOST_LISTING_COUNT_COLUMN,
    MINIMUM_NIGHTS_COLUMN,
    NEIGHBORHOOD_COLUMN,
    NUMBER_OF_REVIEWS_COLUMN,
    PRICE_COLUMN,
    REVIEW_RATING_COLUMN,
    REVIEWS_PER_MONTH_COLUMN,
    ROOM_TYPE_COLUMN,
    SERVICE_FEE_COLUMN,
)

CONSTRUCTION_YEAR_COLUMN = "construction year"

# Numeric columns worth describing (ids and coordinates are left out).
NUMERIC_COLUMNS = (
    PRICE_COLUMN,
    SERVICE_FEE_COLUMN,
    MINIMUM_NIGHTS_COLUMN,
    NUMBER_OF_REVIEWS_COLUMN,
    REVIEWS_PER_MONTH_COLUMN,
    REVIEW_RATING_COLUMN,
    HOST_LISTING_COUNT_COLUMN,
    AVAILABILITY_COLUMN,
    CONSTRUCTION_YEAR_COLUMN,
)


def _numeric(data: pd.DataFrame) -> pd.DataFrame:
    columns = [c for c in NUMERIC_COLUMNS if c in data.columns]
    return data[columns].apply(pd.to_numeric, errors="coerce").astype(float)


# --------------------------------------------------------------------------- #
# Counts, min, max, range, standard deviation, distribution shape
# --------------------------------------------------------------------------- #
def summary_statistics(data: pd.DataFrame) -> pd.DataFrame:
    """One row per numeric column: count, missing, mean, std, min, quartiles, max, range, skew, kurtosis."""
    numbers = _numeric(data)
    summary = pd.DataFrame({
        "count": numbers.count(),
        "missing": numbers.isna().sum(),
        "mean": numbers.mean(),
        "std": numbers.std(),
        "min": numbers.min(),
        "25%": numbers.quantile(0.25),
        "median": numbers.median(),
        "75%": numbers.quantile(0.75),
        "max": numbers.max(),
    })
    summary["range"] = summary["max"] - summary["min"]
    summary["skew"] = numbers.skew()
    summary["kurtosis"] = numbers.kurt()
    summary.index.name = "column"
    return summary


def price_by_group(data: pd.DataFrame, group: str) -> pd.DataFrame:
    """Count, mean, std, min, median and max price for each value of ``group``."""
    prices = data.dropna(subset=[PRICE_COLUMN])
    return (
        prices.groupby(group)[PRICE_COLUMN]
        .agg(["count", "mean", "std", "min", "median", "max"])
        .sort_values("count", ascending=False)
    )


# --------------------------------------------------------------------------- #
# Outliers
# --------------------------------------------------------------------------- #
def outlier_summary(data: pd.DataFrame, iqr_factor: float = 1.5, z_limit: float = 3.0) -> pd.DataFrame:
    """Outliers per column by the IQR rule (Tukey fences) and by z-score.

    A value is an IQR outlier when it lies more than ``iqr_factor`` × IQR below
    the first quartile or above the third; a z-score outlier when it lies more
    than ``z_limit`` standard deviations from the mean.
    """
    rows = {}
    for column, values in _numeric(data).items():
        values = values.dropna()
        q1, q3 = values.quantile([0.25, 0.75])
        iqr = q3 - q1
        lower, upper = q1 - iqr_factor * iqr, q3 + iqr_factor * iqr
        below, above = int((values < lower).sum()), int((values > upper).sum())
        z = (values - values.mean()) / values.std()
        rows[column] = {
            "Q1": q1, "Q3": q3, "IQR": iqr,
            "lower fence": lower, "upper fence": upper,
            "below": below, "above": above,
            "IQR outliers": below + above,
            "IQR outliers %": (below + above) / len(values) if len(values) else np.nan,
            "z-score outliers": int((z.abs() > z_limit).sum()),
            "max": values.max(),
        }
    table = pd.DataFrame(rows).T
    table.index.name = "column"
    return table


# --------------------------------------------------------------------------- #
# Correlation
# --------------------------------------------------------------------------- #
def correlation_matrix(data: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    """Pairwise correlation between the numeric columns."""
    return _numeric(data).corr(method=method)


def strongest_correlations(data: pd.DataFrame, top: int = 10) -> pd.DataFrame:
    """The column pairs with the largest absolute correlation."""
    matrix = correlation_matrix(data)
    columns = list(matrix.columns)
    pairs = [
        (a, b, matrix.loc[a, b])
        for i, a in enumerate(columns) for b in columns[i + 1:]
        if pd.notna(matrix.loc[a, b])
    ]
    pairs.sort(key=lambda pair: -abs(pair[2]))
    return pd.DataFrame(pairs[:top], columns=["column A", "column B", "correlation"])


# --------------------------------------------------------------------------- #
# Regression
# --------------------------------------------------------------------------- #
@dataclass
class RegressionResult:
    """An ordinary least squares fit: target ~ intercept + features."""

    target: str
    coefficients: pd.DataFrame  # estimate, std error, t value per term
    r_squared: float
    adjusted_r_squared: float
    rmse: float
    observations: int
    fitted: pd.Series
    actual: pd.Series

    def equation(self, decimals: int = 3) -> str:
        terms = self.coefficients["estimate"]
        parts = [f"{terms['intercept']:.{decimals}f}"]
        parts += [
            f"{'+' if value >= 0 else '−'} {abs(value):.{decimals}f} × {name}"
            for name, value in terms.items() if name != "intercept"
        ]
        return f"{self.target} = " + " ".join(parts)


def linear_regression(
    data: pd.DataFrame,
    target: str,
    features: list[str],
    categorical: list[str] | None = None,
) -> RegressionResult:
    """Fit ``target`` on numeric ``features`` plus one-hot ``categorical`` columns.

    Rows missing any used column are dropped. Each categorical column drops its
    most common value, which becomes the baseline the other values compare to.
    """
    categorical = categorical or []
    frame = data[[target, *features, *categorical]].dropna()
    X = frame[features].apply(pd.to_numeric, errors="coerce").astype(float)
    for column in categorical:
        baseline = frame[column].value_counts().index[0]
        dummies = pd.get_dummies(frame[column], prefix=column, prefix_sep=": ", dtype=float)
        X = X.join(dummies.drop(columns=f"{column}: {baseline}"))
    X.insert(0, "intercept", 1.0)
    y = pd.to_numeric(frame[target], errors="coerce").astype(float)

    beta, *_ = np.linalg.lstsq(X.to_numpy(), y.to_numpy(), rcond=None)
    fitted = X.to_numpy() @ beta
    residuals = y.to_numpy() - fitted
    n, k = X.shape
    ss_res = float(residuals @ residuals)
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot else np.nan
    sigma2 = ss_res / (n - k)
    covariance = sigma2 * np.linalg.pinv(X.to_numpy().T @ X.to_numpy())
    std_error = np.sqrt(np.diag(covariance))

    coefficients = pd.DataFrame(
        {"estimate": beta, "std error": std_error, "t value": beta / std_error},
        index=X.columns,
    )
    return RegressionResult(
        target=target,
        coefficients=coefficients,
        r_squared=r2,
        adjusted_r_squared=1 - (1 - r2) * (n - 1) / (n - k) if n > k else np.nan,
        rmse=float(np.sqrt(ss_res / n)),
        observations=n,
        fitted=pd.Series(fitted, index=frame.index, name="fitted"),
        actual=y.rename("actual"),
    )


def project_regressions(data: pd.DataFrame) -> dict[str, RegressionResult]:
    """The three regressions discussed in the report.

    1. Service fee on price: tests whether the fee is a fixed share of price.
    2. Reviews per month on review count, minimum stay and availability: a
       relationship with real signal.
    3. Price on listing features, room type and borough: tests whether
       anything in the data explains price.
    """
    return {
        "service fee ~ price": linear_regression(data, SERVICE_FEE_COLUMN, [PRICE_COLUMN]),
        "reviews per month ~ activity": linear_regression(
            data, REVIEWS_PER_MONTH_COLUMN,
            [NUMBER_OF_REVIEWS_COLUMN, MINIMUM_NIGHTS_COLUMN, AVAILABILITY_COLUMN],
        ),
        "price ~ listing features": linear_regression(
            data, PRICE_COLUMN,
            [MINIMUM_NIGHTS_COLUMN, NUMBER_OF_REVIEWS_COLUMN, REVIEW_RATING_COLUMN,
             AVAILABILITY_COLUMN, HOST_LISTING_COUNT_COLUMN, CONSTRUCTION_YEAR_COLUMN],
            categorical=[ROOM_TYPE_COLUMN, BOROUGH_COLUMN],
        ),
    }


# --------------------------------------------------------------------------- #
# Research questions
# --------------------------------------------------------------------------- #
# Neighborhoods with fewer listings are left out of price rankings: a median
# over a handful of listings is mostly noise.
MIN_NEIGHBORHOOD_LISTINGS = 50
HOST_TYPE_COLUMN = "host type"
SINGLE_HOST, MULTI_HOST = "single-listing host", "multi-listing host"
HIGH_RATING = 4  # 4 or 5 stars counts as a high rating

INSTANT_BOOKABLE_COLUMN = "instant bookable"
HOST_VERIFIED_COLUMN = "host identity verified"
CANCELLATION_COLUMN = "cancellation policy"


def _numbers(data: pd.DataFrame, column: str) -> pd.Series:
    return pd.to_numeric(data[column], errors="coerce")


def neighborhood_summary(data: pd.DataFrame) -> pd.DataFrame:
    """One row per neighborhood: borough, listings, median price, average rating, median availability.

    ``ranked by price`` is True for neighborhoods with enough listings
    (``MIN_NEIGHBORHOOD_LISTINGS``) for their median price to be compared.
    """
    frame = data.dropna(subset=[NEIGHBORHOOD_COLUMN]).assign(
        **{c: _numbers(data, c) for c in (PRICE_COLUMN, REVIEW_RATING_COLUMN, AVAILABILITY_COLUMN)}
    )
    table = frame.groupby(NEIGHBORHOOD_COLUMN).agg(
        borough=(BOROUGH_COLUMN, lambda s: s.mode().iloc[0] if s.notna().any() else pd.NA),
        listings=(NEIGHBORHOOD_COLUMN, "size"),
        median_price=(PRICE_COLUMN, "median"),
        average_rating=(REVIEW_RATING_COLUMN, "mean"),
        median_availability=(AVAILABILITY_COLUMN, "median"),
    )
    table["share of listings"] = table["listings"] / table["listings"].sum()
    table["ranked by price"] = table["listings"] >= MIN_NEIGHBORHOOD_LISTINGS
    return table.sort_values("listings", ascending=False)


def most_listed_neighborhoods(data: pd.DataFrame, top: int = 15) -> pd.DataFrame:
    """The neighborhoods with the most listings."""
    return neighborhood_summary(data).head(top)


def most_affordable_neighborhoods(data: pd.DataFrame, top: int = 15) -> pd.DataFrame:
    """The neighborhoods with the lowest median price, among those with enough listings."""
    table = neighborhood_summary(data)
    return table[table["ranked by price"]].sort_values("median_price").head(top)


def rating_by_group(data: pd.DataFrame, group: str) -> pd.DataFrame:
    """Rated listings, average and median star rating, and share rated 4–5 stars for each value of ``group``."""
    frame = data.assign(rating=_numbers(data, REVIEW_RATING_COLUMN)).dropna(subset=["rating", group])
    table = frame.groupby(group)["rating"].agg(
        rated_listings="count",
        average_rating="mean",
        median_rating="median",
        high_rating_share=lambda s: (s >= HIGH_RATING).mean(),
    )
    return table.sort_values("average_rating", ascending=False)


def room_type_price_and_rating(data: pd.DataFrame) -> pd.DataFrame:
    """Research question 3: listings, median and average price, and rating for each room type."""
    prices = price_by_group(data, ROOM_TYPE_COLUMN)[["count", "median", "mean"]]
    prices.columns = ["listings with price", "median price", "average price"]
    return prices.join(rating_by_group(data, ROOM_TYPE_COLUMN), how="outer").sort_values(
        "listings with price", ascending=False)


def add_host_type(data: pd.DataFrame) -> pd.DataFrame:
    """Label each listing by whether its host has one listing or several."""
    counts = _numbers(data, HOST_LISTING_COUNT_COLUMN)
    labels = pd.Series(pd.NA, index=data.index, dtype="object")
    labels[counts == 1] = SINGLE_HOST
    labels[counts > 1] = MULTI_HOST
    return data.assign(**{HOST_TYPE_COLUMN: labels})


def host_type_comparison(data: pd.DataFrame) -> pd.DataFrame:
    """Research question 4: how listings of single- and multi-listing hosts compare.

    The host listing count is used because ``host id`` is unique to almost
    every listing and cannot group a host's listings.
    """
    frame = add_host_type(data).dropna(subset=[HOST_TYPE_COLUMN])
    for column in (REVIEW_RATING_COLUMN, NUMBER_OF_REVIEWS_COLUMN, REVIEWS_PER_MONTH_COLUMN,
                   AVAILABILITY_COLUMN, PRICE_COLUMN, MINIMUM_NIGHTS_COLUMN):
        frame[column] = _numbers(frame, column)
    table = frame.groupby(HOST_TYPE_COLUMN).agg(
        listings=(HOST_TYPE_COLUMN, "size"),
        average_rating=(REVIEW_RATING_COLUMN, "mean"),
        high_rating_share=(REVIEW_RATING_COLUMN, lambda s: (s.dropna() >= HIGH_RATING).mean()),
        average_reviews=(NUMBER_OF_REVIEWS_COLUMN, "mean"),
        average_reviews_per_month=(REVIEWS_PER_MONTH_COLUMN, "mean"),
        average_availability=(AVAILABILITY_COLUMN, "mean"),
        median_availability=(AVAILABILITY_COLUMN, "median"),
        median_price=(PRICE_COLUMN, "median"),
        average_price=(PRICE_COLUMN, "mean"),
        median_minimum_nights=(MINIMUM_NIGHTS_COLUMN, "median"),
    )
    table["share of listings"] = table["listings"] / table["listings"].sum()
    return table.reindex([SINGLE_HOST, MULTI_HOST])


def host_type_difference_tests(data: pd.DataFrame) -> pd.DataFrame:
    """Welch's t statistic for the difference in means between multi- and single-listing hosts.

    |t| above about 2 means the difference is unlikely to be chance alone.
    With ~100,000 listings even tiny differences pass that bar, so the size of
    the difference matters more than the t value.
    """
    frame = add_host_type(data).dropna(subset=[HOST_TYPE_COLUMN])
    rows = {}
    for column in (REVIEW_RATING_COLUMN, NUMBER_OF_REVIEWS_COLUMN, REVIEWS_PER_MONTH_COLUMN,
                   AVAILABILITY_COLUMN, PRICE_COLUMN):
        single = _numbers(frame[frame[HOST_TYPE_COLUMN] == SINGLE_HOST], column).dropna()
        multi = _numbers(frame[frame[HOST_TYPE_COLUMN] == MULTI_HOST], column).dropna()
        difference = multi.mean() - single.mean()
        std_error = np.sqrt(multi.var() / len(multi) + single.var() / len(single))
        rows[column] = {
            "single-listing mean": single.mean(),
            "multi-listing mean": multi.mean(),
            "difference": difference,
            "difference %": difference / single.mean() if single.mean() else np.nan,
            "t value": difference / std_error if std_error else np.nan,
        }
    table = pd.DataFrame(rows).T
    table.index.name = "column"
    return table


RATING_NUMERIC_FEATURES = (
    PRICE_COLUMN, MINIMUM_NIGHTS_COLUMN, NUMBER_OF_REVIEWS_COLUMN, REVIEWS_PER_MONTH_COLUMN,
    AVAILABILITY_COLUMN, HOST_LISTING_COUNT_COLUMN, CONSTRUCTION_YEAR_COLUMN,
)
RATING_CATEGORICAL_FEATURES = (
    ROOM_TYPE_COLUMN, BOROUGH_COLUMN, INSTANT_BOOKABLE_COLUMN, HOST_VERIFIED_COLUMN, CANCELLATION_COLUMN,
)


def rating_correlations(data: pd.DataFrame) -> pd.Series:
    """Correlation of each numeric listing detail with the star rating, strongest first."""
    rating = _numbers(data, REVIEW_RATING_COLUMN)
    correlations = pd.Series({
        column: rating.corr(_numbers(data, column))
        for column in RATING_NUMERIC_FEATURES if column in data.columns
    }, name="correlation with rating")
    return correlations.reindex(correlations.abs().sort_values(ascending=False).index)


def rating_by_category(data: pd.DataFrame) -> pd.DataFrame:
    """Average rating and share rated 4–5 stars for every value of each categorical detail."""
    tables = []
    for column in RATING_CATEGORICAL_FEATURES:
        if column in data.columns:
            table = rating_by_group(data.assign(**{column: data[column].astype("string")}), column)
            table.index = pd.MultiIndex.from_product([[column], table.index], names=["detail", "value"])
            tables.append(table)
    return pd.concat(tables)


def rating_regression(data: pd.DataFrame) -> RegressionResult:
    """Research question 5: star rating on every listing detail that could plausibly affect it."""
    frame = data.copy()
    for column in (INSTANT_BOOKABLE_COLUMN,):
        if column in frame.columns:
            frame[column] = frame[column].astype("string")
    return linear_regression(
        frame, REVIEW_RATING_COLUMN,
        [c for c in RATING_NUMERIC_FEATURES if c in frame.columns],
        categorical=[c for c in RATING_CATEGORICAL_FEATURES if c in frame.columns],
    )


def availability_by_neighborhood_and_room_type(data: pd.DataFrame, top: int = 15) -> pd.DataFrame:
    """Research question 6: median days available per year for the busiest neighborhoods, by room type.

    The last column, ``all room types``, is the neighborhood's overall median.
    """
    frame = data.assign(**{AVAILABILITY_COLUMN: _numbers(data, AVAILABILITY_COLUMN)}).dropna(
        subset=[AVAILABILITY_COLUMN, NEIGHBORHOOD_COLUMN])
    busiest = frame[NEIGHBORHOOD_COLUMN].value_counts().head(top).index
    frame = frame[frame[NEIGHBORHOOD_COLUMN].isin(busiest)]
    table = frame.pivot_table(index=NEIGHBORHOOD_COLUMN, columns=ROOM_TYPE_COLUMN,
                              values=AVAILABILITY_COLUMN, aggfunc="median")
    table["all room types"] = frame.groupby(NEIGHBORHOOD_COLUMN)[AVAILABILITY_COLUMN].median()
    return table.reindex(busiest)


def availability_by_group(data: pd.DataFrame, group: str) -> pd.DataFrame:
    """Listings, average and median days available per year, and share available 300+ days, for each value of ``group``."""
    frame = data.assign(days=_numbers(data, AVAILABILITY_COLUMN)).dropna(subset=["days", group])
    return frame.groupby(group)["days"].agg(
        listings="count",
        average_days="mean",
        median_days="median",
        nearly_always_available=lambda s: (s >= 300).mean(),
        rarely_available=lambda s: (s <= 30).mean(),
    ).sort_values("median_days", ascending=False)
