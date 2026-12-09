# How the Airbnb Pipeline Works

This document walks through a single run of `python main.py`, from downloading the data to the local web page that serves the results. Each stage says what code runs, what goes in, what comes out, and how the data changes along the way.

Figures come from the most recent run (Kaggle dataset `ahmed1metawea/airbnb-open-data-new-york-city-listings-20192022`, file `Airbnb_Open_Data.csv`; its values are identical to the original upload, `arianazmoudeh/airbnbopendata`).

> The diagrams use [Mermaid](https://mermaid.js.org/). They render on GitHub, and in VS Code with the *Markdown Preview Mermaid Support* extension.
>
> **Diagram colors** follow the Airbnb palette used in the reports: solid coral boxes are program steps, light teal boxes are data and output files, gray boxes are outside systems (Kaggle, the browser).

---

## The whole journey at a glance

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"Helvetica Neue, Arial, sans-serif","primaryColor":"#fff0f0","primaryBorderColor":"#ff5a5f","primaryTextColor":"#484848","lineColor":"#767676","secondaryColor":"#e6f5f3","tertiaryColor":"#fafafa","clusterBkg":"#fafafa","clusterBorder":"#d8d8d8","edgeLabelBackground":"#ffffff","actorBkg":"#fff0f0","actorBorder":"#ff5a5f","actorTextColor":"#484848","signalColor":"#484848","signalTextColor":"#484848","labelBoxBkgColor":"#e6f5f3","labelBoxBorderColor":"#00a699","loopTextColor":"#484848","noteBkgColor":"#e6f5f3","noteBorderColor":"#00a699"}}}%%
flowchart LR
    K[("Kaggle<br/>Airbnb_Open_Data.csv")] -->|kagglehub| I["1 · Ingest<br/>ingestion.py"]
    I --> R["data/raw/<br/>airbnb_listings.csv"]
    I --> C["2 · Clean<br/>cleaning.py"]
    C --> L["reports/<br/>cleaning_change_log.csv"]
    C --> P["data/processed/<br/>cleaned_airbnb_data.csv"]
    C --> D["3 · Store<br/>database.py"]
    D --> DB[("SQLite<br/>airbnb_listings.db")]
    D --> SQL["airbnb_listings.sql<br/>(plain-text dump)"]
    C --> A["4 · Analyze<br/>analytics · stats ·<br/>visualization · comparison"]
    A --> PDF1["airbnb_listings_report.pdf"]
    A --> HTML1["airbnb_listings_report.html"]
    A --> PDF2["data_cleaning_comparison.pdf"]
    A --> PDF3["statistical_analysis.pdf"]
    DB --> S["5 · Serve<br/>web_report.py"]
    PDF1 --> S
    PDF2 --> S
    PDF3 --> S
    HTML1 --> S
    S --> B(["Browser<br/>http://127.0.0.1:8000"])
    classDef step fill:#ff5a5f,stroke:#e74d52,color:#ffffff
    classDef data fill:#e6f5f3,stroke:#00a699,color:#484848
    classDef ext fill:#f2f2f2,stroke:#767676,color:#484848
    class I,C,D,A,S step
    class R,L,P,DB,SQL,PDF1,HTML1,PDF2,PDF3 data
    class K,B ext
```

`main.py` runs these five stages in order. All of them share one in-memory pandas DataFrame: the cleaned data is passed straight to storage and analysis, and nothing is read back from disk between steps. The CSV files are written for people and for other tools, not for the pipeline itself.

| Stage | Module(s) | Input | Output |
|---|---|---|---|
| 1. Ingest | `ingestion.py`, `raw_export.py` | Kaggle dataset | Raw DataFrame, raw CSV |
| 2. Clean | `cleaning.py`, `export.py` | Raw DataFrame | Cleaned DataFrame, change log, cleaned CSV |
| 3. Store | `database.py` | Cleaned DataFrame | SQLite database, SQL dump |
| 4. Analyze | `analytics.py`, `stats.py`, `visualization.py`, `comparison.py`, `stats_report.py` | Cleaned (and raw) DataFrame | Three PDFs and one interactive HTML report |
| 5. Serve | `web_report.py` | Database plus reports | Local web page with a data grid and report viewer |

All file paths, column names and console messages live in [`airbnb_analysis/config.py`](../airbnb_analysis/config.py), so every module refers to the same names.

---

## Stage 1: Ingestion

**Code:** `download_latest_dataset()` in [`ingestion.py`](../airbnb_analysis/ingestion.py)

The pipeline asks Kaggle for the latest copy of the dataset through `kagglehub.load_dataset(...)` using the pandas adapter. The result arrives directly as a DataFrame, so no zip file has to be downloaded and unpacked by hand. Importing `kagglehub` can take a while the first time, and the console says so.

Before anything new is written, `main.py` deletes the files left by the previous run (raw CSV, cleaned CSV, database, SQL dump, web page). A run therefore never mixes old and new outputs.

`save_raw_api_data()` in [`raw_export.py`](../airbnb_analysis/raw_export.py) then saves the DataFrame **unchanged** to `data/raw/airbnb_listings.csv`. This is the baseline that the cleaning comparison report measures against.

### What the raw data looks like

**102,599 rows × 26 columns.** Column names are inconsistent (`NAME`, `host_identity_verified`, `Construction year`) and use British spelling (`neighbourhood`), prices are text, and some boroughs are misspelled.

| id | NAME | neighbourhood group | room type | price | service fee | last review | house_rules |
|---|---|---|---|---|---|---|---|
| 1001254 | Clean & quiet apt home by the park | Brooklyn | Private room | `"$966 "` | `"$193 "` | `10/19/2021` | Clean up and treat the home…  No smoking. |
| 1002102 | Skylit Midtown Castle | Manhattan | Entire home/apt | `"$142 "` | `"$28 "` | `5/21/2022` | Pet friendly but please confirm… |

---

## Stage 2: Cleaning

**Code:** `clean_airbnb_data_with_log()` in [`cleaning.py`](../airbnb_analysis/cleaning.py)

Cleaning is a fixed sequence of steps. Each step records in a `ChangeLog` how many rows it deleted and how many values it updated. The log is printed to the console and saved to `reports/cleaning_change_log.csv`, so every change can be traced.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"Helvetica Neue, Arial, sans-serif","primaryColor":"#fff0f0","primaryBorderColor":"#ff5a5f","primaryTextColor":"#484848","lineColor":"#767676","secondaryColor":"#e6f5f3","tertiaryColor":"#fafafa","clusterBkg":"#fafafa","clusterBorder":"#d8d8d8","edgeLabelBackground":"#ffffff","actorBkg":"#fff0f0","actorBorder":"#ff5a5f","actorTextColor":"#484848","signalColor":"#484848","signalTextColor":"#484848","labelBoxBkgColor":"#e6f5f3","labelBoxBorderColor":"#00a699","loopTextColor":"#484848","noteBkgColor":"#e6f5f3","noteBorderColor":"#00a699"}}}%%
flowchart TD
    A["Raw DataFrame<br/>102,599 rows × 26 cols"] --> S1["Standardize column names"]
    S1 --> S2["Remove exact duplicates<br/><b>−541 rows</b>"]
    S2 --> S3["Clean text values<br/>emoji, symbols, spacing"]
    S3 --> S4["Fix borough spelling<br/>fill boroughs from neighborhood"]
    S4 --> S5["Convert price and service fee<br/>text → numbers"]
    S5 --> S5b["Check price and service fee<br/>for outliers (IQR): none"]
    S5b --> S6["Null impossible ranges<br/>minimum nights, availability"]
    S6 --> S7["Null future review dates"]
    S7 --> S8["Fill reviews per month<br/>where reviews = 0"]
    S8 --> S9["Add 'has house rules' flag"]
    S9 --> S10["Drop license, country,<br/>country code"]
    S10 --> Z["Cleaned DataFrame<br/>102,058 rows × 24 cols"]
    classDef step fill:#ff5a5f,stroke:#e74d52,color:#ffffff
    classDef data fill:#e6f5f3,stroke:#00a699,color:#484848
    classDef ext fill:#f2f2f2,stroke:#767676,color:#484848
    class A,Z data
```

### Step by step

| # | Step | Rows deleted | Values updated | What happens |
|---|---|---:|---:|---|
| 1 | Standardize column names | 0 | 8 | Lowercase, and punctuation or underscores become spaces: `NAME` → `name`, `host_identity_verified` → `host identity verified`. British spelling becomes US spelling: `neighbourhood group` → `neighborhood group`. Fails if two names collide. |
| 2 | Remove exact duplicate rows | **541** | 0 | Rows identical in every column are dropped. **This is the only step that removes rows.** |
| 3 | Clean text values | 0 | 34,587 | Every string is NFKC-normalized and lowercased. Emoji, decorative symbols (`*~^|`), repeated punctuation (`!!!`) and extra spaces are stripped. Curly quotes and dashes become plain ASCII. Accented and non-Latin letters are kept. Text left empty becomes missing. |
| 4 | Correct borough misspellings | 0 | 2 | Fuzzy match against the five NYC boroughs (cutoff 0.85): `brookln` → `brooklyn`, `manhatan` → `manhattan`. |
| 5 | Fill missing boroughs | 0 | 29 | A neighborhood belongs to exactly one borough, so a blank borough is filled from the most common borough for that neighborhood. |
| 6 | Convert `price` to numbers | 0 | 101,811 | `"$1,060 "` → `1060.0`. `$` and `,` are removed, then the value is parsed as a number. |
| 7 | Convert `service fee` to numbers | 0 | 101,785 | Same conversion as `price`. |
| 7a | Check `price` for outliers | 0 | 0 | IQR rule (1.5 × IQR beyond the quartiles): fences −\$520 to \$1,772; prices run \$50 to \$1,200, so **no outliers** and no zero or negative prices. Outliers would be reported, not deleted. |
| 7b | Check `service fee` for outliers | 0 | 0 | Same check: fences −\$104 to \$356; fees run \$10 to \$240, so **no outliers**. |
| 8 | Impossible `minimum nights` | 0 | 48 | Values outside 1 to 365 (such as negative stays) become missing. |
| 9 | Impossible `availability 365` | 0 | 3,185 | Values outside 0 to 365 become missing. |
| 10 | Future review dates | 0 | 5 | Text is parsed to dates. Anything after 2022-12-31, when data collection ended, becomes missing. |
| 11 | Fill `reviews per month` | 0 | 15,673 | A listing with 0 reviews has 0 reviews per month, not an unknown value. |
| 12 | `has house rules` flag | 0 | 51,842 | A new boolean column records whether rules were given. Missing rules are then filled with `""`. |
| 13 | Drop unnecessary columns | 0 | 0 | `license` is almost entirely empty. `country` and `country code` hold a single value. |
| 14 | Keep listings without a price | 0 | 0 | 247 listings have no price. They are **kept** for location and review analysis and left out of price statistics only. |

### How the shape changes

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"Helvetica Neue, Arial, sans-serif","primaryColor":"#fff0f0","primaryBorderColor":"#ff5a5f","primaryTextColor":"#484848","lineColor":"#767676","secondaryColor":"#e6f5f3","tertiaryColor":"#fafafa","clusterBkg":"#fafafa","clusterBorder":"#d8d8d8","edgeLabelBackground":"#ffffff","actorBkg":"#fff0f0","actorBorder":"#ff5a5f","actorTextColor":"#484848","signalColor":"#484848","signalTextColor":"#484848","labelBoxBkgColor":"#e6f5f3","labelBoxBorderColor":"#00a699","loopTextColor":"#484848","noteBkgColor":"#e6f5f3","noteBorderColor":"#00a699"}}}%%
flowchart LR
    subgraph Raw["Raw · 102,599 × 26"]
      r1["price: text '$966 '"]
      r2["last review: text '10/19/2021'"]
      r3["NAME, house_rules, Construction year…"]
      r4["license · country · country code"]
    end
    subgraph Clean["Cleaned · 102,058 × 24"]
      c1["price: float 966.0"]
      c2["last review: date 2021-10-19"]
      c3["name, house rules, construction year…"]
      c4["has house rules: bool (new)"]
    end
    r1 --> c1
    r2 --> c2
    r3 --> c3
    r4 -. dropped .-> X(("✕"))
    Clean --- c4
    classDef step fill:#ff5a5f,stroke:#e74d52,color:#ffffff
    classDef data fill:#e6f5f3,stroke:#00a699,color:#484848
    classDef ext fill:#f2f2f2,stroke:#767676,color:#484848
    class c1,c2,c3,c4 data
```

Columns: 26 − 3 dropped + 1 added = **24**. Rows: 102,599 − 541 duplicates = **102,058**.

### Before and after, one value at a time

| Field | Raw value | Cleaned value | Why |
|---|---|---|---|
| column name | `host_identity_verified` | `host identity verified` | consistent naming |
| column name | `neighbourhood` | `neighborhood` | US spelling |
| `name` | `Clean & quiet apt home by the park` | `clean & quiet apt home by the park` | lowercased text |
| `neighborhood group` | `Brooklyn` / `brookln` | `brooklyn` | case and spelling fixed |
| `room type` | `Private room` | `private room` | lowercased category |
| `price` | `"$966 "` (text) | `966.0` (float) | usable in math |
| `last review` | `10/19/2021` | `2021-10-19` | ISO date |
| `house rules` | `…treated.  No smoking.` | `…treated. no smoking.` | extra space collapsed |
| `house rules` | *(missing)* | `""` and `has house rules = False` | missing data made explicit |

### Borough counts before and after

| Borough | Raw | Cleaned | Change |
|---|---:|---:|---|
| Manhattan | 43,792 (+1 `manhatan`) | 43,571 | duplicates removed, misspelling merged |
| Brooklyn | 41,842 (+1 `brookln`) | 41,644 | duplicates removed, misspelling merged |
| Queens | 13,267 | 13,199 | duplicates removed |
| Bronx | 2,712 | 2,695 | duplicates removed |
| Staten Island | 955 | 949 | duplicates removed |
| *(missing)* | 29 | 0 | filled from neighborhood |

The cleaned DataFrame is saved by `export_cleaned_data()` in [`export.py`](../airbnb_analysis/export.py) to `data/processed/cleaned_airbnb_data.csv`.

---

## Stage 3: Storage

**Code:** `create_database()` and `export_sql_dump()` in [`database.py`](../airbnb_analysis/database.py)

The cleaned listings are loaded into a SQLite database with pandas `DataFrame.to_sql` over a SQLAlchemy engine. A single ORM model, `Listing`, defines the `listings` table: SQLAlchemy builds the schema from that model (types, `CHECK` constraints and indexes), the model's column types decide how each value is checked and converted, and `to_sql` then appends the checked rows to that table.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"Helvetica Neue, Arial, sans-serif","primaryColor":"#fff0f0","primaryBorderColor":"#ff5a5f","primaryTextColor":"#484848","lineColor":"#767676","secondaryColor":"#e6f5f3","tertiaryColor":"#fafafa","clusterBkg":"#fafafa","clusterBorder":"#d8d8d8","edgeLabelBackground":"#ffffff","actorBkg":"#fff0f0","actorBorder":"#ff5a5f","actorTextColor":"#484848","signalColor":"#484848","signalTextColor":"#484848","labelBoxBkgColor":"#e6f5f3","labelBoxBorderColor":"#00a699","loopTextColor":"#484848","noteBkgColor":"#e6f5f3","noteBorderColor":"#00a699"}}}%%
sequenceDiagram
    participant M as main.py
    participant DB as database.py
    participant V as to_listing_row()
    participant S as SQLite file
    M->>DB: create_database(cleaned_df)
    DB->>S: delete old file, CREATE TABLE listings + 3 indexes
    loop each of 102,058 rows
        DB->>V: raw values
        V-->>DB: typed row (int / float / str / bool / date / None)
    end
    DB->>S: DataFrame.to_sql(if_exists="append") in a single transaction
    M->>DB: export_sql_dump()
    DB->>S: open read-only (mode=ro)
    S-->>DB: iterdump()
    DB-->>M: airbnb_listings.sql
```

### What changes on the way into the database

- **Strict type checking.** `to_listing_row()` converts every value to the model's Python type. Whole-number columns stored as `10.0` become `10`. If a value is not a whole number, or a required field (`id`, `host id`, `room type`, `has house rules`) is missing, the load stops with an error naming the row and column. Bad data is rejected rather than stored silently.
- **Missing values unified.** `None`, `""`, `NaN`, `NaT` and `pd.NA` are all stored as SQL `NULL`.
- **Booleans as readable text.** SQLite has no boolean type, so `instant bookable` and `has house rules` are stored as `'True'` / `'False'`, enforced by `CHECK` constraints.
- **Dates as ISO dates.** `last review` is stored as a `date`.
- **Indexes for the web grid.** `host id`, `neighborhood group` and `room type` are indexed, so filtering and sorting stay fast.

### The `listings` table

| Column group | Columns | SQL type |
|---|---|---|
| Identity | `id` (primary key), `host id`, `host name`, `host identity verified` | INTEGER / TEXT |
| Location | `neighborhood group`, `neighborhood`, `lat`, `long` | TEXT / REAL |
| Listing | `name`, `room type`, `construction year`, `instant bookable`, `cancellation policy` | TEXT / INTEGER |
| Money | `price`, `service fee` | REAL |
| Stay rules | `minimum nights`, `availability 365`, `house rules`, `has house rules` | INTEGER / TEXT |
| Reviews | `number of reviews`, `last review`, `reviews per month`, `review rate number`, `calculated host listings count` | INTEGER / DATE / REAL |

Result: **102,058 rows** in `data/processed/airbnb_listings.db`. A plain-text copy (`CREATE TABLE` plus `INSERT` statements) is also written to `airbnb_listings.sql`, so the database can be rebuilt in any SQLite tool with `sqlite3 new.db < airbnb_listings.sql`.

---

## Stage 4: Analysis and reporting

Four report builders read the cleaned DataFrame. Two of them also read the raw DataFrame to show what cleaning changed.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"Helvetica Neue, Arial, sans-serif","primaryColor":"#fff0f0","primaryBorderColor":"#ff5a5f","primaryTextColor":"#484848","lineColor":"#767676","secondaryColor":"#e6f5f3","tertiaryColor":"#fafafa","clusterBkg":"#fafafa","clusterBorder":"#d8d8d8","edgeLabelBackground":"#ffffff","actorBkg":"#fff0f0","actorBorder":"#ff5a5f","actorTextColor":"#484848","signalColor":"#484848","signalTextColor":"#484848","labelBoxBkgColor":"#e6f5f3","labelBoxBorderColor":"#00a699","loopTextColor":"#484848","noteBkgColor":"#e6f5f3","noteBorderColor":"#00a699"}}}%%
flowchart TD
    CD["Cleaned DataFrame"] --> AN["analytics.py<br/>create_report()"]
    AN --> VIS["visualization.py<br/>14 Plotly charts"]
    CD --> VIS
    VIS --> O1["airbnb_listings_report.html<br/>(interactive + cleaning tab)"]
    VIS -->|Kaleido → pypdf| O2["airbnb_listings_report.pdf"]
    RAW["Raw DataFrame"] --> CMP["comparison.py"]
    CD --> CMP
    LOG["Change log"] --> CMP
    LOG --> VIS
    RAW --> VIS
    CMP --> O3["data_cleaning_comparison.pdf"]
    CD --> ST["stats.py<br/>NumPy / pandas"]
    ST --> SR["stats_report.py<br/>matplotlib"]
    SR --> O4["statistical_analysis.pdf"]
    classDef step fill:#ff5a5f,stroke:#e74d52,color:#ffffff
    classDef data fill:#e6f5f3,stroke:#00a699,color:#484848
    classDef ext fill:#f2f2f2,stroke:#767676,color:#484848
    class AN,VIS,CMP,ST,SR step
    class CD,RAW,LOG,O1,O2,O3,O4 data
```

### 4a. Summary tables: `analytics.py`

`create_report()` first checks the data: the required columns exist, `price` is numeric, and at least one listing has a price. It then keeps only the **101,811 priced listings** and builds three tables:

- **Summary:** total listings, priced listings, mean and median nightly price, median service fee.
- **By room type:** count, mean and median price, sorted by median.
- **By borough:** count and median price, sorted by count.

These tables feed the first two charts.

### 4b. Charts: `visualization.py`

`create_charts()` draws fourteen Plotly figures in a shared visual style (`palette.py`). Charts 11–14 answer research questions 2, 3, 4 and 6:

1. Median price by room type
2. Listings by borough
3. Price distribution
4. Price map (each listing plotted by latitude and longitude, colored by price quartile)
5. Listing density map (hexagonal bins)
6. Neighborhood price heatmap (12 busiest neighborhoods × room type)
7. Price spread by room type (log scale, extreme tails trimmed)
8. Availability versus price
9. Review activity timeline
10. Host listing concentration (Pareto curve)
11. Neighborhood rankings: the 15 neighborhoods with the most listings, and the 15 with the lowest median price (among the 134 with 50+ listings)
12. Star ratings by room type (share of 1–5 star ratings, with each type's average)
13. Single-listing vs. multi-listing hosts (rating, reviews, availability and price)
14. Availability heatmap (median days available per year, 15 busiest neighborhoods × room type)

The same figures are written twice:

- **Interactive HTML** (`airbnb_listings_report.html`): hover, zoom and pan, plus a *Data cleaning comparison* tab built from the raw data and the change log.
- **PDF** (`airbnb_listings_report.pdf`): Kaleido renders each chart to a one-page PDF (it needs Chrome installed), and `pypdf` merges the pages into one file.

### 4c. Cleaning comparison: `comparison.py`

This report sets the raw and cleaned datasets side by side, so a reader can check the cleaning without reading code:

- **Overview:** rows, columns, duplicates and missing values, before and after.
- **Column names:** each original name next to its cleaned name, with the reason it changed.
- **Columns:** type, missing count and distinct count per column, before and after.
- **Statistics:** mean, quartiles and so on for key numeric columns. The raw price text is parsed so the two versions can be compared.
- **Categories:** how labels such as boroughs and room types were merged.
- **Change log:** every step from Stage 2.

### 4d. Statistical analysis: `stats.py` and `stats_report.py`

`stats.py` uses only pandas and NumPy. Regressions are ordinary least squares solved with `numpy.linalg.lstsq`. It produces descriptive statistics, skew and kurtosis, outlier counts (IQR fences and z-scores), a correlation matrix and three regressions:

| Regression | Observations | R² | What it shows |
|---|---:|---:|---|
| service fee ~ price | 101,572 | **≈ 1.000** | The service fee is a fixed share of the price (about 20%). |
| reviews per month ~ review count, min. nights, availability | 97,880 | **0.396** | Moderate real signal: busier listings collect reviews faster. |
| price ~ listing features + room type + borough | 97,009 | **≈ 0.000** | Nothing in the data explains price. Prices are spread evenly from $50 to $1,200 and were likely generated randomly. |

The strongest correlations are `price` ↔ `service fee` (0.99999) and `number of reviews` ↔ `reviews per month` (0.62).

It also answers the research questions the overview sets:

| Question | Function | Result |
|---|---|---|
| 2. Most listings / most affordable neighborhoods | `most_listed_neighborhoods()`, `most_affordable_neighborhoods()` | Bedford-Stuyvesant (7,898) and Williamsburg (7,732) lead; the cheapest neighborhoods with 50+ listings are Howard Beach (\$396 median), Concourse Village (\$426) and Dumbo (\$492). |
| 3. Room type vs. price and rating | `room_type_price_and_rating()` | Median prices \$623–\$652; average ratings 3.27–3.31 stars (hotel rooms 3.54, from 115 listings). |
| 4. Multi- vs. single-listing hosts | `host_type_comparison()`, `host_type_difference_tests()` (Welch's t) | Multi-listing hosts: median availability 178 vs. 55 days, 39% more reviews per month, +0.09 stars, same price. |
| 5. What goes with higher ratings | `rating_correlations()`, `rating_by_category()`, `rating_regression()` | No numeric detail correlates with rating beyond ±0.04; every detail together gives R² = 0.004 (96,706 listings). |
| 6. Availability by neighborhood and room type | `availability_by_neighborhood_and_room_type()`, `availability_by_group()` | Medians run from 8 days (Morningside Heights) to 332 (Hunts Point); Staten Island and the Bronx are the most available boroughs; shared and hotel rooms are open longer than homes and private rooms. |

`stats_report.py` draws these results as an annotated multi-page PDF with matplotlib, ending with pages on host types, rating drivers and the data's limitations.

---

## Stage 5: Serving

**Code:** `serve_html_page()` in [`web_report.py`](../airbnb_analysis/web_report.py)

The last step builds a fresh `reports/index.html`, starts a local HTTP server on `127.0.0.1:8000` (or any free port if 8000 is busy), and opens the browser. The page is **temporary**: when you press Ctrl+C or the process is killed, the server stops and the page is deleted, so no stale copy is left behind.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"Helvetica Neue, Arial, sans-serif","primaryColor":"#fff0f0","primaryBorderColor":"#ff5a5f","primaryTextColor":"#484848","lineColor":"#767676","secondaryColor":"#e6f5f3","tertiaryColor":"#fafafa","clusterBkg":"#fafafa","clusterBorder":"#d8d8d8","edgeLabelBackground":"#ffffff","actorBkg":"#fff0f0","actorBorder":"#ff5a5f","actorTextColor":"#484848","signalColor":"#484848","signalTextColor":"#484848","labelBoxBkgColor":"#e6f5f3","labelBoxBorderColor":"#00a699","loopTextColor":"#484848","noteBkgColor":"#e6f5f3","noteBorderColor":"#00a699"}}}%%
flowchart LR
    subgraph Browser
      G["AG Grid<br/>(infinite scroll)"]
      PV["PDF.js viewer"]
      CH["Interactive charts tab"]
    end
    subgraph Server["ThreadingHTTPServer · 127.0.0.1:8000"]
      H["/ → index.html"]
      ROWS["/api/rows/listings"]
      CSV["/api/csv/listings"]
      REP["/reports/*.pdf · *.html"]
    end
    DB[("SQLite<br/>read-only")]
    G -- "start, end, sort, filter (JSON)" --> ROWS
    ROWS -- "SQLAlchemy SELECT … LIMIT/OFFSET" --> DB
    DB -- "≤1,000 rows + match count" --> ROWS
    ROWS -- JSON --> G
    G -- "Export" --> CSV
    CSV --> DB
    PV --> REP
    CH --> REP
    classDef step fill:#ff5a5f,stroke:#e74d52,color:#ffffff
    classDef data fill:#e6f5f3,stroke:#00a699,color:#484848
    classDef ext fill:#f2f2f2,stroke:#767676,color:#484848
    class H,ROWS,CSV,REP step
    class DB data
    class G,PV,CH ext
```

### Routes

| Route | Returns | Notes |
|---|---|---|
| `/` | The generated page | Report links, table buttons and schema, embedded at build time |
| `/api/rows/<table>?start&end&sort&filter` | JSON block of rows | Grid sort and filter models become SQLAlchemy `WHERE` / `ORDER BY`; at most 1,000 rows per request; includes matching count, total count and query time |
| `/api/csv/<table>?sort&filter` | CSV download | Every matching row; UTF-8 with a byte-order mark so Excel opens it correctly |
| `/reports/<name>.pdf` | One of the three PDFs | Only known files are served; no arbitrary path access |
| `/reports/airbnb_listings_report.html` | Interactive chart report | |

### How data changes when served

- The database is opened **read-only** (`mode=ro`) with a 30-second query limit, so the web page cannot change the stored data.
- The grid never loads all 102,058 rows. It asks for small blocks as you scroll, and the server runs `LIMIT/OFFSET` queries against the indexed table.
- Filtering and sorting happen **in SQL**, not in the browser, so results always reflect the full dataset.
- Exported CSVs are built from the same filtered query, so a download matches what the grid shows.

---

## Where everything ends up

```
data/
├── raw/
│   └── airbnb_listings.csv          ← Stage 1: exactly as downloaded (102,599 × 26)
└── processed/
    ├── cleaned_airbnb_data.csv      ← Stage 2: cleaned (102,058 × 24)
    ├── airbnb_listings.db           ← Stage 3: SQLite, typed and indexed
    └── airbnb_listings.sql          ← Stage 3: plain-text rebuild script
reports/
├── cleaning_change_log.csv          ← Stage 2: one row per cleaning step
├── airbnb_listings_report.pdf       ← Stage 4: 14 charts
├── airbnb_listings_report.html      ← Stage 4: interactive charts + cleaning tab
├── data_cleaning_comparison.pdf     ← Stage 4: raw vs. cleaned
├── statistical_analysis.pdf         ← Stage 4: stats and regressions
└── index.html                       ← Stage 5: temporary, exists only while serving
```

## Row count through the pipeline

| Point in pipeline | Rows | Columns |
|---|---:|---:|
| Downloaded from Kaggle | 102,599 | 26 |
| After duplicate removal | 102,058 | 26 |
| After cleaning (final) | 102,058 | 24 |
| Stored in SQLite | 102,058 | 24 |
| Used for price statistics | 101,811 | n/a |
| Served per grid request | ≤ 1,000 | 24 |
