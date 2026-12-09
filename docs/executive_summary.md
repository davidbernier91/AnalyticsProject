# NYC Airbnb Listings: Executive Summary

**CIS 9650 · Team:** David Bernier, Kyara Valdez, Izabella Nock, Ogjen, Shane

**Dataset and why we chose it.** We analyzed Kaggle's *Airbnb Open Data* for New York City: 102,599 listings and 26 columns covering location, room type, price, host and review activity. We picked it because short-term rentals are a live policy issue in NYC, and because the file is messy enough to exercise every cleanup step from the course.

**What we did.** (1) **Imported** the data through the Kaggle API (`kagglehub`), with no manual download. (2) **Cleaned** it with a logged, repeatable pipeline: standardized column names and text; removed emoji and decorative symbols; corrected borough misspellings; converted prices from text to numbers; checked price and service fee for outliers with the IQR rule (none found: prices run \$50–\$1,200 inside fences of −\$520 to \$1,772, so nothing was removed); set impossible values (minimum nights outside 1–365, availability outside 0–365, review dates after 2022) to missing; filled gaps we could justify (boroughs from neighborhoods, zero reviews per month for unreviewed listings); and dropped 541 duplicate rows and three unnecessary columns. Every step's deletions and updates are reported (`reports/cleaning_change_log.csv`). (3) **Analyzed** counts, ranges, standard deviations, distributions, IQR outliers, correlations, four regressions, and a direct answer to each of the six research questions (below). (4) **Visualized** the results in a 14-chart interactive report and an 11-page statistical report written in plain English for non-technical readers. (5) **Exported** the cleaned data, 102,058 listings and 24 typed columns, to a SQLite database with pandas `to_sql` over a SQLAlchemy engine (the table's schema, checks and indexes come from a SQLAlchemy model), plus a SQL script that rebuilds it.

**Research questions.**

1. **How does pricing vary across boroughs and neighborhoods?** Barely. Borough medians run \$621 (Manhattan) to \$633 (Bronx). Among the 134 neighborhoods with 50+ listings, medians range from \$396 (Howard Beach) to \$794 (Kew Gardens Hills), but 72% sit within \$50 of the city median of \$625.
2. **Which neighborhoods have the most listings, and which are most affordable?** Bedford-Stuyvesant (7,898 listings, 7.7%), Williamsburg (7,732), Harlem (5,441), Bushwick (4,956) and Hell's Kitchen (3,949) lead; the top 15 hold 57% of all listings. The most affordable, by median price among neighborhoods with 50+ listings, are Howard Beach (\$396), Concourse Village (\$426), Dumbo (\$492), Fort Hamilton (\$502) and Richmond Hill (\$507), mostly small neighborhoods outside Manhattan.
3. **How does room type relate to price and customer ratings?** Hardly at all. Median prices are \$623–\$652 for every room type, and average ratings 3.27–3.31 stars. Hotel rooms are the exception on both (\$666 average price, 3.54 stars), but there are only 115 of them.
4. **How do multi-listing hosts compare with single-listing hosts?** Hosts with 2+ listings hold 38% of listings. Their listings are available far more of the year (median 178 days vs. 55), collect 30% more reviews in total and 39% more per month, and are rated 0.09 stars higher (3.34 vs. 3.24): statistically real but too small to matter. Prices are identical (\$625 vs. \$624 median). This fits professional, year-round operators.
5. **What is associated with higher ratings?** Nothing meaningful. No numeric detail (price, reviews, minimum stay, availability, host size, building age) correlates with rating beyond ±0.04, and every group (room type, borough, instant booking, verified host, cancellation policy) averages within 0.3 stars of 3.28. A regression on all of them explains 0.4% of rating variation.
6. **How does availability vary across neighborhoods and room types?** Strongly. Hotel rooms (median 282 days) and shared rooms (139) are open far longer than entire homes (101) and private rooms (87). Staten Island (188) and the Bronx (168) are the most available boroughs, Brooklyn (79) the least. Among the busiest neighborhoods, Midtown (170) and Hell's Kitchen (142) are open most and Williamsburg (43) and Greenpoint (49) least.

**Key findings.**

- **Location is concentrated:** Manhattan (43%) and Brooklyn (41%) hold 83% of listings; Staten Island under 1%.
- **Price cannot be explained by the data:** prices are spread evenly from \$50 to \$1,200 (mean ≈ median ≈ \$625). Every borough averages \$623–\$630, and room types differ by at most \$41 (hotel rooms, only 115 listings, average \$666). A regression on room type, borough, reviews, minimum stay, availability, host size and building age explains 0.02% of price variation. The service fee is exactly 20% of price (R² = 1.00). We conclude the prices were likely generated randomly (see *Limitations*).
- **Commercial hosts matter:** 38% of listings belong to hosts with two or more listings, and the largest host has 332.
- **Review activity is predictable:** total reviews, minimum stay and availability together explain about 40% of reviews per month. More reviews means more activity, and longer minimum stays mean less.
- **Multi-listing hosts run busier listings:** open over three times as many days a year, with more reviews, but rated about the same.
- **Ratings, like prices, carry almost no signal:** they are spread nearly evenly over 2–5 stars (about 23% each, 9% at 1 star), and nothing in the data predicts them.
- **Data-quality issue:** `host id` is unique to almost every listing, so it cannot link a host's listings; we used the host listing count instead.

**Limitations.** The price data appears to be randomly generated: prices are spread evenly from \$50 to \$1,200, every borough and room type averages about the same, and listing details explain 0.02% of price. Star ratings show the same pattern. Our answers to research questions 1, 3 and 5 therefore describe this dataset rather than the real NYC rental market, and the dataset should not be used to model prices or ratings. The location, host and availability findings (questions 2, 4 and 6) do not depend on price or rating and are more trustworthy. We confirmed that the dataset cited in the overview (`ahmed1metawea/airbnb-open-data-new-york-city-listings-20192022`) holds exactly the same 102,599 listings and values as the original *Airbnb Open Data* upload (`arianazmoudeh/airbnbopendata`); the pipeline now downloads the cited one.

**Recent updates.**

- **Research questions answered in full.** Added neighborhood rankings by listing count and median price, star ratings by room type, a single- vs. multi-listing host comparison with significance tests, a rating-drivers analysis and regression, and availability by neighborhood and room type (four new charts, two new statistics pages, and a limitations page).
- **Price outlier check logged.** The cleaning log now records the IQR outlier check on price and service fee (no outliers found).
- **Database load uses `to_sql`.** The cleaned data is written with pandas `DataFrame.to_sql` through SQLAlchemy; the resulting database is identical to before.

- **Statistical report rewritten for a general audience.** It now opens with a page of key findings. Technical terms (skew, IQR, R², t-values) are replaced with everyday ones ("typical value", "unusual listings", "how much of the difference is explained"), and every chart has a "What this means" box. The calculations are unchanged.
- **Listing-profiles chart removed.** We dropped the parallel-coordinates chart by room type to keep the report focused, before adding the four research-question charts (14 charts in all).

**Who can use the cleaned data.** Students practicing analysis; housing and tourism researchers studying where short-term rentals cluster and how many are run by multi-listing hosts. It should **not** be used for price modeling.

**Team roles.** _Name 1: data import and API · Name 2: cleaning · Name 3: statistics and visualization · Name 4: database, summary and presentation_ (edit to match).

**Challenges.** Prices stored as text; host names that look like missing values (`nan`); emoji in free text; deciding what to fill versus leave missing; and discovering that price carries no signal, which changed our analysis plan.

**Topics we researched.** The KaggleHub API; pandas string and date handling; Unicode categories for emoji removal; IQR and z-score outlier rules; least-squares regression with NumPy; SQLite schemas and exports.

**How to expand.** Join NYC open data (zoning, crime, subway stations) by neighborhood or coordinates; use a dataset with real prices (e.g. Inside Airbnb) to model pricing; track listings over time.

**References.** Kaggle, *Airbnb Open Data: New York City Listings 2019–2022* (kaggle.com/datasets/ahmed1metawea/airbnb-open-data-new-york-city-listings-20192022; identical in every value to the original upload, kaggle.com/datasets/arianazmoudeh/airbnbopendata) · KaggleHub documentation (github.com/Kaggle/kagglehub) · pandas documentation (pandas.pydata.org) · Matplotlib documentation (matplotlib.org) · Plotly documentation (plotly.com/python) · NumPy `linalg.lstsq` (numpy.org) · Python `unicodedata` and `sqlite3` modules (docs.python.org) · SQLAlchemy 2.0 documentation (sqlalchemy.org) · SQLite documentation (sqlite.org) · Tukey, J. W. (1977), *Exploratory Data Analysis* (IQR outlier rule).
