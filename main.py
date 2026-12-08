from airbnb_analysis.config import (
    CHANGE_LOG_PATH,
    CLEAN_DATA_MESSAGE,
    CLEAN_DATA_SAVED_MESSAGE,
    CLEAN_DATA_PATH,
    CLEAR_PREVIOUS_DATA_MESSAGE,
    COMPARISON_SAVED_MESSAGE,
    CREATE_COMPARISON_MESSAGE,
    CREATE_DATABASE_MESSAGE,
    CREATE_REPORT_MESSAGE,
    CREATE_WEB_PAGE_MESSAGE,
    DATABASE_DUMP_PATH,
    DATABASE_PATH,
    DATABASE_SAVED_MESSAGE,
    DATA_PROCESSING_IMPORT_MESSAGE,
    DOWNLOAD_COMPLETE_MESSAGE,
    EXPORT_CLEAN_DATA_MESSAGE,
    PIPELINE_START_MESSAGE,
    RAW_DATA_PATH,
    RAW_DATA_SAVED_MESSAGE,
    REPORTING_IMPORT_MESSAGE,
    REPORT_HTML_PATH,
    REPORT_HTML_SAVED_MESSAGE,
    REPORT_SAVED_MESSAGE,
    SAVE_RAW_DATA_MESSAGE,
    WEB_PAGE_PATH,
)


def _clear_previous_data_files() -> None:
    for path in (RAW_DATA_PATH, CLEAN_DATA_PATH, DATABASE_PATH, DATABASE_DUMP_PATH, WEB_PAGE_PATH):
        path.unlink(missing_ok=True)


def main() -> None:
    """Run the complete download, cleaning, export, and reporting workflow."""
    print(PIPELINE_START_MESSAGE, flush=True)
    print(DATA_PROCESSING_IMPORT_MESSAGE, flush=True)

    from airbnb_analysis.cleaning import clean_airbnb_data_with_log
    from airbnb_analysis.database import create_database, export_sql_dump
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
    cleaned_data, change_log = clean_airbnb_data_with_log(data)
    CHANGE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    change_log.to_csv(CHANGE_LOG_PATH, index=False)
    print(change_log[["step", "rows deleted", "values updated"]].to_string(index=False), flush=True)

    print(EXPORT_CLEAN_DATA_MESSAGE, flush=True)
    data_path = export_cleaned_data(cleaned_data)

    print(CREATE_DATABASE_MESSAGE, flush=True)
    database_path = create_database(cleaned_data)
    dump_path = export_sql_dump(database_path)

    print(CREATE_REPORT_MESSAGE, flush=True)
    print(REPORTING_IMPORT_MESSAGE, flush=True)

    from airbnb_analysis.visualization import create_visualization_report

    report_path = create_visualization_report(cleaned_data, original_data=data, change_log=change_log)

    print(CREATE_COMPARISON_MESSAGE, flush=True)
    from airbnb_analysis.comparison import create_comparison_report

    comparison_path = create_comparison_report(data, cleaned_data, change_log=change_log)

    print("Creating the statistical analysis PDF...", flush=True)
    from airbnb_analysis.stats_report import create_statistics_report

    statistics_path = create_statistics_report(cleaned_data)

    print(REPORT_SAVED_MESSAGE.format(path=report_path), flush=True)
    print(REPORT_HTML_SAVED_MESSAGE.format(path=REPORT_HTML_PATH), flush=True)
    print(COMPARISON_SAVED_MESSAGE.format(path=comparison_path), flush=True)
    print(RAW_DATA_SAVED_MESSAGE.format(path=raw_data_path), flush=True)
    print(CLEAN_DATA_SAVED_MESSAGE.format(path=data_path), flush=True)
    print(DATABASE_SAVED_MESSAGE.format(path=database_path), flush=True)
    print(f"Database SQL export saved to: {dump_path}", flush=True)
    print(f"Statistical analysis saved to: {statistics_path}", flush=True)
    print(f"Cleaning change log saved to: {CHANGE_LOG_PATH}", flush=True)

    print(CREATE_WEB_PAGE_MESSAGE, flush=True)
    from airbnb_analysis.web_report import serve_html_page

    # Builds a fresh page, serves it until Ctrl+C, then deletes it.
    serve_html_page()


if __name__ == "__main__":
    main()
