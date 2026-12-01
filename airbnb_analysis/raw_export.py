"""Export the downloaded Airbnb data before cleaning or sanitization."""

from pathlib import Path

import pandas as pd

from .config import RAW_DATA_PATH


def save_raw_api_data(
    data: pd.DataFrame,
    output_path: str | Path | None = None,
) -> Path:
    """Save the dataset as received from Kaggle and return the CSV path."""
    if output_path is None:
        output_path = RAW_DATA_PATH

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(output_path, index=False)
    return output_path
