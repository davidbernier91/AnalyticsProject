# Airbnb Listings Analysis

This project downloads the latest New York City Airbnb listings dataset from Kaggle, cleans the listing data, and creates a PDF report and cleaned CSV.

## Run the Program

1. Open a terminal and navigate to the project directory:

	```bash
	cd /Users/david-primary/Projects/AnalyticsProject
	```

2. Create and activate the recommended Python 3.13 virtual environment:

	```bash
	python3.13 -m venv .venv313
	source .venv313/bin/activate
	```

	Your terminal prompt should now show `(.venv313)` at the beginning.

	To leave the virtual environment later, run:

	```bash
	deactivate
	```

3. Install the project dependencies:

	```bash
	pip install -r requirements.txt
	```

4. Run the program from the project root. It downloads `Airbnb_Open_Data.csv` from the latest version of the Kaggle dataset:

	```bash
	python main.py
	```

Generated files are organized by purpose:

- `data/raw/airbnb_listings.csv` (saved before cleaning)
- `data/processed/cleaned_airbnb_data.csv`
- `reports/airbnb_listings_report.pdf`
- `reports/data_cleaning_comparison.pdf` (original vs. cleaned data)

After a new dataset downloads successfully, the pipeline removes the previous
raw and cleaned CSVs before saving the new versions. If the download fails, the
existing CSVs are left untouched.

The cleaning step removes exact duplicate rows, marks impossible minimum-night and
availability values as missing, removes review dates after 2022, fills missing
monthly review counts for listings with zero reviews, drops the nearly empty
`license` field, and fills missing house rules while adding a `has house rules`
flag.

The cleaned CSV preserves real host names such as `nan`. When loading it with
pandas, disable its default NA strings so those names are not mistaken for
missing values:

```python
pd.read_csv(
    "data/processed/cleaned_airbnb_data.csv",
    keep_default_na=False,
    na_values=[""],
)
```

The PDF contains charts for:

- Median price by room type and listing count by borough
- Nightly price distribution and price spread by room type
- Listing price map and geographic density hexbin
- Median price by room type across the 12 busiest neighbourhoods
- Availability versus price, colored by room type
- Monthly review activity
- Top-host listing concentration
- Listing profiles across numeric features

The comparison PDF shows the original data next to the cleaned data:

- Overview of row, column, duplicate, and missing-cell totals
- Original column names next to their cleaned names, with what changed
- Column-by-column names, data types, missing values, and distinct values
- Missing values per column
- Summary statistics for price, fees, minimum nights, availability, and reviews
- Minimum-night, availability, and review-date values corrected during cleaning
- Borough and room-type labels before and after normalization

To rebuild only the comparison PDF from the saved CSVs, without downloading the
data again, run:

```bash
python -m airbnb_analysis.comparison
```

In local testing, Python 3.13 imported KaggleHub, pandas, and Matplotlib much faster than the existing Python 3.14 environment. The latest dataset download requires an internet connection and may require Kaggle authentication.
