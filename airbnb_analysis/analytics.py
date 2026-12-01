import pandas as pd

from .config import (
    BOROUGH_COLUMN,
    PRICE_COLUMN,
    REQUIRED_COLUMNS,
    ROOM_TYPE_COLUMN,
    SERVICE_FEE_COLUMN,
)


def _validate_listing_data(data: pd.DataFrame) -> pd.DataFrame:
    """Check that the data has the fields needed for the Airbnb report."""
    missing_columns = [
        column for column in REQUIRED_COLUMNS if column not in data.columns
    ]
    if missing_columns:
        raise ValueError(f"Missing required columns: {', '.join(missing_columns)}")

    if not pd.api.types.is_numeric_dtype(data[PRICE_COLUMN]):
        raise TypeError(f"{PRICE_COLUMN} must contain numeric values")

    if data.empty:
        raise ValueError("Cannot create a report from an empty dataset")

    listings_with_prices = data.loc[data[PRICE_COLUMN].notna()]
    if listings_with_prices.empty:
        raise ValueError("No numeric listing prices are available for the report")

    return listings_with_prices


def _summarize_prices_by_room_type(
    listings: pd.DataFrame,
) -> pd.DataFrame:
    """Calculate listing counts and typical prices for each room type."""
    return (
        listings.groupby(ROOM_TYPE_COLUMN, dropna=False)
        .agg(
            listings=(PRICE_COLUMN, "size"),
            average_price=(PRICE_COLUMN, "mean"),
            median_price=(PRICE_COLUMN, "median"),
        )
        .reset_index()
        .sort_values("median_price", ascending=False)
    )


def _summarize_listings_by_borough(
    listings: pd.DataFrame,
) -> pd.DataFrame:
    """Count listings and calculate their median price in each borough."""
    return (
        listings.groupby(BOROUGH_COLUMN, dropna=False)
        .agg(
            listings=(PRICE_COLUMN, "size"),
            median_price=(PRICE_COLUMN, "median"),
        )
        .reset_index()
        .sort_values("listings", ascending=False)
    )


def _summarize_dataset(
    data: pd.DataFrame,
    listings_with_prices: pd.DataFrame,
) -> pd.DataFrame:
    """Calculate overall listing and price totals for the report."""
    summary = {
        "total listings": len(data),
        "listings with prices": len(listings_with_prices),
        "average nightly price": listings_with_prices[PRICE_COLUMN].mean(),
        "median nightly price": listings_with_prices[PRICE_COLUMN].median(),
    }

    if SERVICE_FEE_COLUMN in data.columns:
        service_fees = data[SERVICE_FEE_COLUMN].dropna()
        summary["median service fee"] = (
            service_fees.median() if not service_fees.empty else float("nan")
        )

    return pd.DataFrame([summary])


def create_report(data: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Create the tables used in the Airbnb listing analysis and PDF."""
    listings_with_prices = _validate_listing_data(data)

    return {
        "summary": _summarize_dataset(data, listings_with_prices),
        "room types": _summarize_prices_by_room_type(listings_with_prices),
        "boroughs": _summarize_listings_by_borough(listings_with_prices),
    }
