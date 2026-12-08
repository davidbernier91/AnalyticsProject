# NYC Airbnb Listings: Executive Summary

**CIS 9650 · Team:** _Name 1, Name 2, Name 3, Name 4_

**Dataset and why we chose it.** We analysed Kaggle's *Airbnb Open Data* for New York City: 102,599 listings and 26 columns covering location, room type, price, host and review activity. We picked it because short-term rentals are a live policy issue in NYC, and because the file is messy enough to exercise every cleanup step from the course.

**What we did.** (1) **Imported** the data through the Kaggle API (`kagglehub`), with no manual download. (2) **Cleaned** it with a logged, repeatable pipeline: standardized column names and text; removed emoji and decorative symbols; corrected borough misspellings; converted prices from text to numbers; set impossible values (minimum nights outside 1–365, availability outside 0–365, review dates after 2022) to missing; filled gaps we could justify (boroughs from neighbourhoods, zero reviews per month for unreviewed listings); and dropped 541 duplicate rows and three unnecessary columns. Every step's deletions and updates are reported (`reports/cleaning_change_log.csv`). (3) **Analysed** counts, ranges, standard deviations, distributions, IQR outliers, correlations and three regressions. (4) **Visualized** the results in a 10-chart interactive report and an 8-page statistical report written in plain English for non-technical readers. (5) **Exported** the cleaned data, 102,058 listings and 24 typed columns, to a SQLite database, plus a SQL script that rebuilds it.

**Key findings.**

- **Location is concentrated:** Manhattan (43%) and Brooklyn (41%) hold 83% of listings; Staten Island under 1%.
- **Price cannot be explained by the data:** prices are spread evenly from \$50 to \$1,200 (mean ≈ median ≈ \$625). Every borough averages \$623–\$630, and room types differ by at most \$41 (hotel rooms, only 115 listings, average \$666). A regression on room type, borough, reviews, minimum stay, availability, host size and building age explains 0.02% of price variation. The service fee is exactly 20% of price (R² = 1.00). We conclude the prices were likely generated randomly.
- **Commercial hosts matter:** 38% of listings belong to hosts with two or more listings, and the largest host has 332.
- **Review activity is predictable:** total reviews, minimum stay and availability together explain about 40% of reviews per month. More reviews means more activity, and longer minimum stays mean less.
- **Data-quality issue:** `host id` is unique to almost every listing, so it cannot link a host's listings; we used the host listing count instead.

**Recent updates.**

- **Statistical report rewritten for a general audience.** It now opens with a page of key findings. Technical terms (skew, IQR, R², t-values) are replaced with everyday ones ("typical value", "unusual listings", "how much of the difference is explained"), and every chart has a "What this means" box. The calculations are unchanged.
- **Chart report trimmed from 11 to 10 charts.** We removed the listing-profiles chart (parallel coordinates by room type) to keep the report focused.

**Who can use the cleaned data.** Students practising analysis; housing and tourism researchers studying where short-term rentals cluster and how many are run by multi-listing hosts. It should **not** be used for price modelling.

**Team roles.** _Name 1: data import and API · Name 2: cleaning · Name 3: statistics and visualization · Name 4: database, summary and presentation_ (edit to match).

**Challenges.** Prices stored as text; host names that look like missing values (`nan`); emoji in free text; deciding what to fill versus leave missing; and discovering that price carries no signal, which changed our analysis plan.

**Topics we researched.** The KaggleHub API; pandas string and date handling; Unicode categories for emoji removal; IQR and z-score outlier rules; least-squares regression with NumPy; SQLite schemas and exports.

**How to expand.** Join NYC open data (zoning, crime, subway stations) by neighbourhood or coordinates; use a dataset with real prices (e.g. Inside Airbnb) to model pricing; track listings over time.

**References.** Kaggle, *Airbnb Open Data* (kaggle.com/datasets/arianazmoudeh/airbnbopendata) · KaggleHub documentation (github.com/Kaggle/kagglehub) · pandas documentation (pandas.pydata.org) · Matplotlib documentation (matplotlib.org) · Plotly documentation (plotly.com/python) · NumPy `linalg.lstsq` (numpy.org) · Python `unicodedata` and `sqlite3` modules (docs.python.org) · SQLAlchemy 2.0 documentation (sqlalchemy.org) · SQLite documentation (sqlite.org) · Tukey, J. W. (1977), *Exploratory Data Analysis* (IQR outlier rule).
