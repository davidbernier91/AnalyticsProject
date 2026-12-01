from difflib import get_close_matches
import re

import pandas as pd

from .config import (
    AVAILABILITY_COLUMN,
    BOROUGH_COLUMN,
    CURRENCY_COLUMNS,
    DATA_COLLECTION_END_DATE,
    HAS_HOUSE_RULES_COLUMN,
    HOUSE_RULES_COLUMN,
    LAST_REVIEW_COLUMN,
    LICENSE_COLUMN,
    MINIMUM_NIGHTS_COLUMN,
    NUMBER_OF_REVIEWS_COLUMN,
    NYC_BOROUGHS,
    REVIEWS_PER_MONTH_COLUMN,
)


def clean_column_names(data: pd.DataFrame) -> pd.DataFrame:
    """Make column names lowercase, replace separators with spaces, and check for duplicates."""
    cleaned = data.copy()
    columns = [
        re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(column).strip().lower())).strip()
        for column in cleaned.columns
    ]
    if len(columns) != len(set(columns)):
        raise ValueError("Column names must be unique after normalization")
    cleaned.columns = columns
    return cleaned


def clean_airbnb_data(data: pd.DataFrame) -> pd.DataFrame:
    """Normalize listings and correct invalid, duplicate, or missing data."""
    cleaned = clean_column_names(data)
    cleaned = cleaned.drop_duplicates()

    for column in cleaned.columns:
        cleaned[column] = cleaned[column].map(
            lambda value: value.strip().casefold()
            if isinstance(value, str)
            else value
        )

    if BOROUGH_COLUMN in cleaned.columns:
        cleaned[BOROUGH_COLUMN] = cleaned[BOROUGH_COLUMN].map(
            _correct_borough_spelling
        )

    for column in CURRENCY_COLUMNS:
        if column in cleaned.columns:
            price_text = cleaned[column].astype("string")
            price_text = price_text.str.replace(r"[$,]", "", regex=True)
            cleaned[column] = pd.to_numeric(price_text, errors="coerce")

    _clean_numeric_columns(cleaned)
    _clean_review_dates(cleaned)
    _fill_review_gaps(cleaned)
    _clean_house_rules(cleaned)

    if LICENSE_COLUMN in cleaned.columns:
        cleaned = cleaned.drop(columns=LICENSE_COLUMN)

    return cleaned.copy()


def _clean_numeric_columns(data: pd.DataFrame) -> None:
    """Convert review and range-limited fields to numbers and null invalid ranges."""
    numeric_columns = (
        MINIMUM_NIGHTS_COLUMN,
        AVAILABILITY_COLUMN,
        NUMBER_OF_REVIEWS_COLUMN,
        REVIEWS_PER_MONTH_COLUMN,
    )
    for column in numeric_columns:
        if column in data.columns:
            data[column] = pd.to_numeric(data[column], errors="coerce")

    valid_ranges = {
        MINIMUM_NIGHTS_COLUMN: (1, 365),
        AVAILABILITY_COLUMN: (0, 365),
    }
    for column, (minimum, maximum) in valid_ranges.items():
        if column in data.columns:
            invalid = data[column].notna() & ~data[column].between(minimum, maximum)
            data.loc[invalid, column] = pd.NA


def _clean_review_dates(data: pd.DataFrame) -> None:
    """Parse review dates and remove dates later than the dataset's end date."""
    if LAST_REVIEW_COLUMN not in data.columns:
        return

    data[LAST_REVIEW_COLUMN] = pd.to_datetime(
        data[LAST_REVIEW_COLUMN],
        errors="coerce",
    )
    future_dates = data[LAST_REVIEW_COLUMN] > pd.Timestamp(DATA_COLLECTION_END_DATE)
    data.loc[future_dates, LAST_REVIEW_COLUMN] = pd.NaT


def _fill_review_gaps(data: pd.DataFrame) -> None:
    """Set missing monthly reviews to zero for listings with no reviews."""
    required_columns = (NUMBER_OF_REVIEWS_COLUMN, REVIEWS_PER_MONTH_COLUMN)
    if not all(column in data.columns for column in required_columns):
        return

    no_reviews = data[NUMBER_OF_REVIEWS_COLUMN].eq(0)
    data.loc[no_reviews, REVIEWS_PER_MONTH_COLUMN] = data.loc[
        no_reviews,
        REVIEWS_PER_MONTH_COLUMN,
    ].fillna(0)


def _clean_house_rules(data: pd.DataFrame) -> None:
    """Record whether house rules were provided, then fill missing rules."""
    if HOUSE_RULES_COLUMN not in data.columns:
        return

    data[HOUSE_RULES_COLUMN] = data[HOUSE_RULES_COLUMN].replace("", pd.NA)
    data[HAS_HOUSE_RULES_COLUMN] = data[HOUSE_RULES_COLUMN].notna()
    data[HOUSE_RULES_COLUMN] = data[HOUSE_RULES_COLUMN].fillna("")


def _correct_borough_spelling(value: object) -> object:
    """Correct small spelling mistakes in known NYC borough names."""
    if not isinstance(value, str):
        return value

    matches = get_close_matches(value, NYC_BOROUGHS, n=1, cutoff=0.85)
    return matches[0] if matches else value
