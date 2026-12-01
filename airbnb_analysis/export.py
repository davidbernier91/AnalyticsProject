from pathlib import Path

import pandas as pd

from .config import CLEAN_DATA_PATH


def export_cleaned_data(
    data: pd.DataFrame,
    output_path: str | Path | None = None,
) -> Path:
    if output_path is None:
        output_path = CLEAN_DATA_PATH
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(output_path, index=False)
    return output_path
