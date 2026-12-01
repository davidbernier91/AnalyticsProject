"""Shared settings for the Airbnb listings project."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATASET_HANDLE = "ahmed1metawea/airbnb-open-data-new-york-city-listings-20192022"
DATASET_FILE = "Airbnb_Open_Data.csv"

PRICE_COLUMN = "price"
SERVICE_FEE_COLUMN = "service fee"
ROOM_TYPE_COLUMN = "room type"
BOROUGH_COLUMN = "neighbourhood group"
NEIGHBOURHOOD_COLUMN = "neighbourhood"
HOUSE_RULES_COLUMN = "house rules"
HAS_HOUSE_RULES_COLUMN = "has house rules"
LICENSE_COLUMN = "license"
LATITUDE_COLUMN = "lat"
LONGITUDE_COLUMN = "long"
AVAILABILITY_COLUMN = "availability 365"
LAST_REVIEW_COLUMN = "last review"
HOST_ID_COLUMN = "host id"
NUMBER_OF_REVIEWS_COLUMN = "number of reviews"
REVIEWS_PER_MONTH_COLUMN = "reviews per month"
REVIEW_RATING_COLUMN = "review rate number"
MINIMUM_NIGHTS_COLUMN = "minimum nights"
HOST_LISTING_COUNT_COLUMN = "calculated host listings count"
DATA_COLLECTION_END_DATE = "2022-12-31"

REQUIRED_COLUMNS = (PRICE_COLUMN, ROOM_TYPE_COLUMN, BOROUGH_COLUMN)
CURRENCY_COLUMNS = (PRICE_COLUMN, SERVICE_FEE_COLUMN)
NYC_BOROUGHS = ("bronx", "brooklyn", "manhattan", "queens", "staten island")

RAW_DATA_PATH = PROJECT_ROOT / "data" / "raw" / "airbnb_listings.csv"
CLEAN_DATA_PATH = PROJECT_ROOT / "data" / "processed" / "cleaned_airbnb_data.csv"
REPORT_PATH = PROJECT_ROOT / "reports" / "airbnb_listings_report.pdf"
COMPARISON_REPORT_PATH = PROJECT_ROOT / "reports" / "data_cleaning_comparison.pdf"

PIPELINE_START_MESSAGE = "Starting Airbnb data pipeline..."
DATA_PROCESSING_IMPORT_MESSAGE = "Loading data-processing libraries..."
REPORTING_IMPORT_MESSAGE = "Loading report-generation libraries..."
KAGGLEHUB_IMPORT_MESSAGE = (
    "Loading KaggleHub; its initial import may take several minutes..."
)
DATASET_LOAD_MESSAGE = "Requesting the latest dataset from Kaggle..."
DOWNLOAD_COMPLETE_MESSAGE = "Downloaded {count:,} listings."
CLEAR_PREVIOUS_DATA_MESSAGE = "Removing previous generated data files..."
SAVE_RAW_DATA_MESSAGE = "Saving the original dataset..."
CLEAN_DATA_MESSAGE = "Cleaning Airbnb listing data..."
EXPORT_CLEAN_DATA_MESSAGE = "Exporting cleaned data..."
CREATE_REPORT_MESSAGE = "Creating the Airbnb PDF report..."
REPORT_SAVED_MESSAGE = "Report saved to: {path}"
CREATE_COMPARISON_MESSAGE = "Creating the original vs. cleaned comparison PDF..."
COMPARISON_SAVED_MESSAGE = "Comparison report saved to: {path}"
RAW_DATA_SAVED_MESSAGE = "Original data saved to: {path}"
CLEAN_DATA_SAVED_MESSAGE = "Cleaned data saved to: {path}"
