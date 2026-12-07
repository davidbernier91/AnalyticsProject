from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pandas as pd

from .config import (
    DATASET_FILE,
    DATASET_HANDLE,
    DATASET_LOAD_MESSAGE,
    KAGGLEHUB_IMPORT_MESSAGE,
)


def download_latest_dataset() -> pd.DataFrame:
    """Download and return the latest Airbnb listings dataset from Kaggle."""
    print(KAGGLEHUB_IMPORT_MESSAGE, flush=True)
    import kagglehub
    from kagglehub import KaggleDatasetAdapter

    print(DATASET_LOAD_MESSAGE, flush=True)
    return kagglehub.load_dataset(
        KaggleDatasetAdapter.PANDAS,
        DATASET_HANDLE,
        DATASET_FILE,
    )

