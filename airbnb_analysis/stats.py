"""Statistical analysis of the cleaned listings (project Step 3).

Every function takes the cleaned DataFrame and returns a pandas object, so the
results can be shown in the notebook, printed, or drawn into the PDF report.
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
CATEGORY_COLUMNS = (
    BOROUGH_COLUMN,
    ROOM_TYPE_COLUMN,
    "cancellation policy",
    "instant bookable",
    "host identity verified",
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


def category_counts(data: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Counts and shares of each value in the main categorical columns."""
    result = {}
    for column in CATEGORY_COLUMNS:
        if column in data.columns:
            counts = data[column].astype("string").fillna("(missing)").value_counts()
            result[column] = pd.DataFrame({"count": counts, "share": counts / counts.sum()})
    return result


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


def regression_summary(results: dict[str, RegressionResult]) -> pd.DataFrame:
    """One row per regression: observations, R², adjusted R², RMSE."""
    return pd.DataFrame({
        name: {
            "observations": r.observations,
            "R²": r.r_squared,
            "adjusted R²": r.adjusted_r_squared,
            "RMSE": r.rmse,
        }
        for name, r in results.items()
    }).T
