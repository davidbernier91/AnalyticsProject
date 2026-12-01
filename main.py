from airbnb_analysis.config import (
    CLEAN_DATA_MESSAGE,
    CLEAN_DATA_SAVED_MESSAGE,
    CLEAN_DATA_PATH,
    CLEAR_PREVIOUS_DATA_MESSAGE,
    COMPARISON_SAVED_MESSAGE,
    CREATE_COMPARISON_MESSAGE,
    CREATE_REPORT_MESSAGE,
    DATA_PROCESSING_IMPORT_MESSAGE,
    DOWNLOAD_COMPLETE_MESSAGE,
    EXPORT_CLEAN_DATA_MESSAGE,
    PIPELINE_START_MESSAGE,
    RAW_DATA_PATH,
    RAW_DATA_SAVED_MESSAGE,
    REPORTING_IMPORT_MESSAGE,
    REPORT_SAVED_MESSAGE,
    SAVE_RAW_DATA_MESSAGE,
)


def _clear_previous_data_files() -> None:
    for path in (RAW_DATA_PATH, CLEAN_DATA_PATH):
        path.unlink(missing_ok=True)


def main() -> None:
    """Run the complete download, cleaning, export, and reporting workflow."""
    print(PIPELINE_START_MESSAGE, flush=True)
    print(DATA_PROCESSING_IMPORT_MESSAGE, flush=True)

    from airbnb_analysis.cleaning import clean_airbnb_data
    from airbnb_analysis.export import export_cleaned_data
    from airbnb_analysis.ingestion import download_latest_dataset
    from airbnb_analysis.raw_export import save_raw_api_data

    data = download_latest_dataset()
    print(DOWNLOAD_COMPLETE_MESSAGE.format(count=len(data)), flush=True)

    print(CLEAR_PREVIOUS_DATA_MESSAGE, flush=True)
    _clear_previous_data_files()

    print(SAVE_RAW_DATA_MESSAGE, flush=True)
    raw_data_path = save_raw_api_data(data)

    print(CLEAN_DATA_MESSAGE, flush=True)
    cleaned_data = clean_airbnb_data(data)

    print(EXPORT_CLEAN_DATA_MESSAGE, flush=True)
    data_path = export_cleaned_data(cleaned_data)

    print(CREATE_REPORT_MESSAGE, flush=True)
    print(REPORTING_IMPORT_MESSAGE, flush=True)

    from airbnb_analysis.visualization import create_visualization_report

    report_path = create_visualization_report(cleaned_data)

    print(CREATE_COMPARISON_MESSAGE, flush=True)
    from airbnb_analysis.comparison import create_comparison_report

    comparison_path = create_comparison_report(data, cleaned_data)

    print(REPORT_SAVED_MESSAGE.format(path=report_path), flush=True)
    print(COMPARISON_SAVED_MESSAGE.format(path=comparison_path), flush=True)
    print(RAW_DATA_SAVED_MESSAGE.format(path=raw_data_path), flush=True)
    print(CLEAN_DATA_SAVED_MESSAGE.format(path=data_path), flush=True)


if __name__ == "__main__":
    main()
