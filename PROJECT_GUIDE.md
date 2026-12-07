# Project Guide: How the Code Meets the CIS 9650 Requirements

This guide walks through the code of the NYC Airbnb project. For each requirement in the project brief, it shows which file and function does the work, what it does, and where to see the result. Read it before the presentation, or when you need to explain or change a part of the pipeline.

**Quick links:** [Requirements map](#requirements-map) · [How the pipeline runs](#how-the-pipeline-runs) · [Step 1: API](#step-1-import-the-data-with-an-api) · [Step 2: Cleanup](#step-2-cleanup) · [Step 3: Statistics](#step-3-statistical-analysis) · [Step 4: Visualization](#step-4-visualization) · [Database](#database) · [Write-up and presentation](#write-up-and-presentation) · [Submission checklist](#submission-checklist)

---

## Requirements map

| Rubric item (points) | Brief asks for | Where in the code | Where to see the result |
|---|---|---|---|
| **API** (17) | Import the data with API code, from an online source | [ingestion.py](airbnb_analysis/ingestion.py): `download_latest_dataset()` | Notebook Step 1 |
| **Cleanup** (17) | Fix column names; standardize; handle missing data; remove unnecessary rows/columns; report records deleted or updated | [cleaning.py](airbnb_analysis/cleaning.py): `clean_airbnb_data_with_log()` | Notebook Step 2 · `reports/cleaning_change_log.csv` · `reports/data_cleaning_comparison.pdf` |
| **Stats** (17) | Counts, min, max, range, standard deviation, distribution, outliers, correlation, regression | [stats.py](airbnb_analysis/stats.py), [stats_report.py](airbnb_analysis/stats_report.py) | Notebook Step 3 · `reports/statistical_analysis.pdf` |
| **Visualization** (17) | At least 3 key findings, graphed with Matplotlib or similar | [visualization.py](airbnb_analysis/visualization.py) | Notebook Step 4 · `reports/airbnb_listings_report.pdf` + `.html` (Plotly) |
| **Database** (17) | Export the cleaned data to a database; submit the export file | [database.py](airbnb_analysis/database.py): `create_database()`, `export_sql_dump()` | Notebook Step 5 · `data/processed/airbnb_listings.db` and `.sql` |
| **Write-up and presentation** (15) | One-page summary; 5–7 minute presentation | [docs/executive_summary.md](docs/executive_summary.md) | `docs/executive_summary.pdf` / `.docx` |

---

## How the pipeline runs

There are two ways to run the same code:

- **The notebook** [CIS9650_Airbnb_Project.ipynb](CIS9650_Airbnb_Project.ipynb), the course submission. It calls each step in order and shows its output, with explanations in between.
- **The script** [main.py](main.py), which runs everything end to end with `python main.py`, then serves a local web page.

Both call the same functions in the `airbnb_analysis` package, so the results are identical. The notebook stays short because it calls the package instead of repeating its code.

```
Kaggle API ─▶ raw DataFrame ─▶ cleaning ─▶ cleaned DataFrame ─┬─▶ cleaned CSV
 (ingestion)    │                (cleaning)    │ change log    ├─▶ SQLite database + SQL export (database)
                ▼                              ▼               ├─▶ statistics PDF (stats, stats_report)
          raw CSV (raw_export)        change log CSV           ├─▶ charts PDF (visualization)
                                                               ├─▶ before/after PDF (comparison)
                                                               └─▶ local web page (web_report)
```

`main()` in [main.py](main.py) follows exactly this order. Every heavy import happens inside `main()`, so the progress messages appear while slow libraries such as KaggleHub load.

**Settings live in one place:** [config.py](airbnb_analysis/config.py) holds the dataset name, every column name, the valid ranges and every output path. To change where a file is saved, or which Kaggle dataset is used, edit only this file.

---

## Step 1: Import the data with an API

**File:** [ingestion.py](airbnb_analysis/ingestion.py) · **Function:** `download_latest_dataset()`

```python
kagglehub.load_dataset(KaggleDatasetAdapter.PANDAS, "arianazmoudeh/airbnbopendata", "Airbnb_Open_Data.csv")
```

- **KaggleHub** is Kaggle's official Python client. `load_dataset` downloads the latest version of the file from Kaggle and returns a pandas DataFrame. Nothing is read from a local copy, which meets the brief's rule that data must come from the online source.
- The import of `kagglehub` sits inside the function, because it can take a while the first time.
- [raw_export.py](airbnb_analysis/raw_export.py), `save_raw_api_data()`, saves the untouched download to `data/raw/airbnb_listings.csv`. That gives us a fixed "before" copy to compare the cleaned data against.

**Result:** 102,599 rows × 26 columns.

---

## Step 2: Cleanup

**File:** [cleaning.py](airbnb_analysis/cleaning.py) · **Entry point:** `clean_airbnb_data_with_log(raw)` returns `(cleaned DataFrame, change log)`

The brief asks us to profile the data, standardize it, deal with missing data, remove unnecessary rows and columns, and report how many records were deleted or updated. `clean_airbnb_data()` does every step in order. The `ChangeLog` class records each step's **rows deleted** and **values updated**.

### What each step does, and why

| # | Step | Function | Brief requirement | Result |
|---|---|---|---|---|
| 1 | Column names made lowercase, with separators turned into spaces (`NAME` → `name`, `host_identity_verified` → `host identity verified`) | `clean_column_names()` | Incorrect column names | 6 names fixed |
| 2 | Exact duplicate rows removed | `DataFrame.drop_duplicates()` | Remove unnecessary rows | **541 rows deleted** |
| 3 | Text lowercased and trimmed; emoji, decorative symbols, repeated punctuation and extra spaces removed. Accented letters (`andré`) and non-Latin text are kept | `clean_text()`, `_replace_character()` | Standardize (upper/lower case, formats) | 34,587 values |
| 4 | Borough misspellings corrected (`brookln` → `brooklyn`) using fuzzy matching against the five real boroughs | `_correct_borough_spelling()` (uses `difflib.get_close_matches`) | Standardize | 2 values |
| 5 | Missing borough filled from the neighbourhood (each neighbourhood belongs to one borough) | `_fill_borough_from_neighbourhood()` | Missing data | 29 values |
| 6 | Price and service fee converted from text (`"$1,060 "`) to numbers | inside `clean_airbnb_data()` | Standardize | about 101,800 values each |
| 7 | Impossible values set to missing: minimum nights outside 1–365, availability outside 0–365 | `_clean_numeric_columns()` | Missing / invalid data | 48 and 3,185 values |
| 8 | Review dates parsed as dates; dates after the data was collected (2022) removed | `_clean_review_dates()` | Dates and times | 5 values |
| 9 | Reviews per month set to 0 when a listing has 0 reviews | `_fill_review_gaps()` | Missing data (NaN) | 15,673 values |
| 10 | `has house rules` flag added; missing rules filled with an empty value | `_clean_house_rules()` | Missing data | 51,842 values |
| 11 | Columns dropped: `license` (almost entirely empty), `country` and `country code` (a single value each) | inside `clean_airbnb_data()`, using `CONSTANT_COLUMNS` in config | Remove unnecessary columns | 3 columns |
| 12 | 247 listings with no price are **kept** and left out of price statistics only | inside `clean_airbnb_data()` | Documented decision | 0 rows deleted |

**Final result:** 102,058 rows × 24 columns.

### How the text cleaning works (`clean_text`)

Each character is checked against its **Unicode category**:

- Emoji and pictographs (`So`), modifiers such as skin tones (`Sk`), invisible joiners (`Cf`) and control characters (`Cc`) are removed.
- Letters (`L*`) and digits (`N*`) of every script are kept.
- Curly quotes and long dashes become plain `'` `"` `-`.
- A removed emoji turns into a space, so `Square⭐Penthouse` becomes `square penthouse`, not `squarepenthouse`.

The function is cached (`@lru_cache`), because many values repeat, such as borough and room-type labels. The whole cleaning step takes about 2 seconds.

### Where the cleanup is reported

- `reports/cleaning_change_log.csv` is the change log table, one row per step.
- `reports/data_cleaning_comparison.pdf`, built by [comparison.py](airbnb_analysis/comparison.py), puts the original data next to the cleaned data. Its pages:
  - an overview (rows, columns, duplicates, missing cells)
  - **Records Deleted and Updated** (the change log)
  - column names before and after
  - each column's type, missing values and distinct values
  - numeric statistics before and after
  - category labels before and after
- The notebook's Step 2 shows the profile first (types, missing values, duplicates, misspelled boroughs, prices stored as text, emoji in names), then the change log and before-and-after examples.

### Data-quality findings from profiling

- **`host id` does not identify hosts.** There are 102,057 distinct ids for 102,058 listings, so it can't group a host's listings. We use `calculated host listings count` for host size instead.
- **Service fee is exactly 20% of price**, so it adds no new information (see Step 3).

---

## Step 3: Statistical analysis

**Files:** [stats.py](airbnb_analysis/stats.py) computes the statistics. [stats_report.py](airbnb_analysis/stats_report.py) draws them into `reports/statistical_analysis.pdf`.

Each function takes the cleaned DataFrame and returns a pandas table, so the same results appear in the notebook and in the PDF. Only pandas and NumPy are used.

| Brief asks for | Function | What it returns |
|---|---|---|
| Counts | `summary_statistics()` (count, missing), `category_counts()` | Count and share of each borough, room type, cancellation policy, etc. |
| Min, max, range | `summary_statistics()` | `min`, `max`, `range = max − min` per numeric column |
| Standard deviation | `summary_statistics()` | `std`, plus mean, quartiles and median |
| Distribution | `summary_statistics()` (skew, kurtosis); `distribution_page()` | Histograms with mean and median lines |
| Outliers | `outlier_summary()`; `outlier_page()` | IQR rule (Tukey fences: below Q1 − 1.5 × IQR or above Q3 + 1.5 × IQR) and z-score (\|z\| > 3) counts, with box plots |
| Correlation | `correlation_matrix()`, `strongest_correlations()`; `correlation_page()` | Pearson matrix and a heatmap |
| Regression | `linear_regression()`, `project_regressions()`, `regression_summary()` | Ordinary least squares: coefficients, standard errors, t values, R², RMSE |
| Group comparisons | `price_by_group()` | Price count, mean, std, min, median and max by borough or room type |

### How the regression works

`linear_regression(data, target, features, categorical)` builds the design matrix X:
- an intercept column of 1s
- the numeric features
- one-hot columns for each categorical feature, dropping the most common value as the baseline

It then solves the least-squares problem with `numpy.linalg.lstsq`. Standard errors come from σ²(XᵀX)⁻¹, and t value = estimate ÷ standard error. It returns a `RegressionResult` with the coefficients table, R², adjusted R², RMSE, and fitted and actual values (used for the charts).

### The three regressions and what they show

| Model | R² | Finding |
|---|---|---|
| Service fee ~ price | 1.000 | **Fee = 0.20 × price.** The fee is a fixed 20% markup. |
| Reviews per month ~ number of reviews + minimum nights + availability | 0.40 | More total reviews means more per month; longer minimum stays mean fewer. |
| Price ~ minimum nights, reviews, rating, availability, host size, construction year, room type, borough | 0.0002 | **Nothing in the data explains price.** Average price is about \$625 in every borough. |

**Other key statistics:**
- Price is spread evenly from \$50 to \$1,200 (skew 0), with mean ≈ median ≈ \$625.
- Minimum nights, review counts and host listing counts are strongly right-skewed and contain the outliers (about 18%, 11% and 17% of rows by the IQR rule).
- These outliers are real listings, not errors (for example 30-night monthly rentals and large hosts), so they are **reported, not deleted**.

**What this means for the presentation:** the evenly spread prices, together with R² ≈ 0, strongly suggest the dataset's prices were generated randomly. That's a finding in itself. It's also why the second regression exists: it shows the method working on a relationship that has real signal.

---

## Step 4: Visualization

**File:** [visualization.py](airbnb_analysis/visualization.py) · **Entry point:** `create_visualization_report()` writes `reports/airbnb_listings_report.pdf` and the interactive `reports/airbnb_listings_report.html` (11 charts, drawn with Plotly)

The brief requires at least 3 key findings. The notebook's Step 4 shows these three:

| Key finding | Chart function |
|---|---|
| 1. Manhattan (43%) and Brooklyn (41%) hold 84% of listings | `plot_listings_by_borough()` |
| 2. Price doesn't depend on room type or location | `plot_price_by_room_type()` (backed by regression 3) |
| 3. 38% of listings belong to hosts with 2+ listings; the largest host has 332 | `plot_host_listing_pareto()` (listings by host size) |

**The rest of the report:**
- price distribution
- price map and listing-density map of NYC
- neighbourhood × room type price heatmap
- price spread by room type
- availability versus price
- monthly review activity
- listing profiles

**How the charts are built:**
- All charts share one style (`STYLE`, applied through the `@_styled` decorator) and one helper for titles (`_finish()`), so they look consistent.
- Each `plot_…` function returns a Plotly `Figure`. The report builder writes them all to one interactive HTML page and, through Kaleido (which uses Google Chrome), exports each as a PDF page that pypdf merges into one file. The notebook displays them inline, with hover.
- The statistics PDF ([stats_report.py](airbnb_analysis/stats_report.py)) reuses the same style. It adds a summary table, histograms, an outlier table with box plots, a correlation heatmap and one page per regression.

---

## Database

**File:** [database.py](airbnb_analysis/database.py)

| Function | What it does |
|---|---|
The database layer uses **[SQLAlchemy](https://www.sqlalchemy.org/) 2.0**. The `Listing` ORM model is the single description of the `listings` table: SQLAlchemy creates the schema from it, and the same column types drive how incoming values are checked.

| Function | What it does |
|---|---|
| `create_database(cleaned)` | Creates a fresh SQLite file `data/processed/airbnb_listings.db` with the `listings` table from the model, then inserts every row in a single transaction. |
| `export_sql_dump()` | Writes `data/processed/airbnb_listings.sql`: the `CREATE TABLE` and every `INSERT` as plain text. `sqlite3 new.db < airbnb_listings.sql` rebuilds the database in any SQL tool. |
| `load_listings(*conditions)` | Reads listings back as `Listing` objects, optionally filtered with SQLAlchemy expressions, e.g. `load_listings(Listing.room_type == "hotel room", Listing.price < 100)`. |
| `get_engine(path, read_only=False)` | Returns a SQLAlchemy engine for the database; a read-only engine cannot change the file. Use it with `pd.read_sql` or your own queries. |

**How the table is designed:**
- **Typed columns:** `INTEGER`, `REAL`, `TEXT` and `DATE` (stored as ISO text such as `2021-05-14`). Column names keep the CSV's spaces (`"host id"`); in Python the attributes use underscores (`Listing.host_id`).
- **Keys and constraints:** `id` is the primary key; required columns are `NOT NULL`; yes/no columns are stored as `'True'`/`'False'` text and limited to those values by `CHECK` constraints (a custom `TrueFalseText` type converts them to Python booleans).
- **Indexes** on host id, borough and room type, for fast grouping.
- **Checked rows:** `to_listing_row()` converts each row of the cleaned DataFrame or CSV to the model's types. If a value has the wrong type or a required value is missing, the load stops with a clear error naming the row and column.

The notebook's Step 5 builds the database, prints the schema SQLAlchemy generated, runs two SQL queries (listings and average price by borough and room type, and the largest hosts), and repeats a query with SQLAlchemy expressions.

---

## Extras beyond the brief

- **[web_report.py](airbnb_analysis/web_report.py), a local web page.** `python main.py` ends by serving a page with the three PDF reports and a live, read-only grid of the database: infinite scroll, sorting, filtering and CSV export. The server builds filters as SQLAlchemy expressions (values are always bound parameters), opens the database read-only, stops queries after 30 seconds and checks every table and column name. The page is deleted when the server stops. It's good for a short demo during the presentation.
- **[analytics.py](airbnb_analysis/analytics.py)** builds the summary tables used by the charts (price by room type, listings by borough).
- **[export.py](airbnb_analysis/export.py)** writes the cleaned CSV.

---

## Write-up and presentation

- **Executive summary:** [docs/executive_summary.md](docs/executive_summary.md), exported to `docs/executive_summary.pdf` (one page) and `.docx`. It follows the brief's checklist: work done, key findings, dataset, why we chose it, who can use the data, team roles, challenges, topics researched, how to expand, and references.
  - **Still to do:** fill in team names and roles, then export again (for example `pandoc docs/executive_summary.md -o docs/executive_summary.docx`).
- **Presentation (5–7 minutes), suggested outline:**
  1. Dataset and why we chose it (30 seconds)
  2. API import (30 seconds)
  3. Cleanup, using the change log table (1.5 minutes)
  4. Statistics, with the three regressions (1.5 minutes)
  5. Three key findings (1.5 minutes)
  6. Database, plus the web page demo (1 minute)
  7. Challenges and next steps (30 seconds)

---

## Submission checklist

| Brief requires | File | Status |
|---|---|---|
| Jupyter Notebook (`.ipynb`) | `CIS9650_Airbnb_Project.ipynb` (executed, with outputs) | ✅ Ready (add team names in the first cell) |
| Database export file | `data/processed/airbnb_listings.db` (and `airbnb_listings.sql`) | ✅ Ready |
| Summary (`.doc` or `.pdf`) | `docs/executive_summary.pdf` / `.docx` | ⚠️ Fill in team names and roles |
| Recording (`.mp4`), if not presenting live | — | ⬜ To do |

**To regenerate everything:** run `python main.py`, or run all cells of the notebook. Both download the latest data and rebuild every output.
