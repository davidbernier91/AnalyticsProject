from difflib import get_close_matches
from functools import lru_cache
import re
import unicodedata

import pandas as pd

from .config import (
    AVAILABILITY_COLUMN,
    BOROUGH_COLUMN,
    CURRENCY_COLUMNS,
    DATA_COLLECTION_END_DATE,
    HAS_HOUSE_RULES_COLUMN,
    HOUSE_RULES_COLUMN,
    LAST_REVIEW_COLUMN,
    CONSTANT_COLUMNS,
    LICENSE_COLUMN,
    MINIMUM_NIGHTS_COLUMN,
    NEIGHBORHOOD_COLUMN,
    NUMBER_OF_REVIEWS_COLUMN,
    NYC_BOROUGHS,
    PRICE_COLUMN,
    REVIEWS_PER_MONTH_COLUMN,
)


def clean_column_names(data: pd.DataFrame) -> pd.DataFrame:
    """Make column names lowercase, replace separators with spaces, use US spelling, and check for duplicates."""
    cleaned = data.copy()
    columns = [
        re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(column).strip().lower())).strip()
        for column in cleaned.columns
    ]
    # The source uses British spelling ("neighbourhood"); the project uses US spelling.
    columns = [column.replace("neighbourhood", "neighborhood") for column in columns]
    if len(columns) != len(set(columns)):
        raise ValueError("Column names must be unique after normalization")
    cleaned.columns = columns
    return cleaned


# Typographic punctuation -> plain ASCII equivalents (meaning is kept).
_PUNCTUATION_MAP = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-", "−": "-",
    "•": " - ", "·": " - ", "‧": " - ", "●": " - ", "▪": " - ",
    "…": "...",
})
# Unicode categories that carry no information in listing text: emoji and
# other pictographs (So), modifiers like skin tones (Sk), math/arrow symbols
# outside ASCII (Sm), invisible format characters such as zero-width joiners
# (Cf), control and private-use characters (Cc, Co, Cs, Cn), and enclosing
# marks such as the emoji keycap (Me).
_NOISE_CATEGORIES = frozenset({"So", "Sk", "Sm", "Cf", "Cc", "Co", "Cs", "Cn", "Me"})
_EMOJI_VARIATION_SELECTORS = frozenset(chr(c) for c in range(0xFE00, 0xFE10))
_DECORATIVE_ASCII = re.compile(r"[*~^|_=<>{}\[\]`\\]+")
_REPEATED_PUNCTUATION = re.compile(r"([!?,;:&/+\-#@$%])(\s*\1)+")
_SPACE_BEFORE_PUNCTUATION = re.compile(r"\s+([,.!?;:])(?=\s|$)")
_EMPTY_BRACKETS = re.compile(r"\(\s*\)")
_EDGE_JUNK = " -,;:/&+"
_REMOVED = "\x00"  # placeholder for a removed symbol, so words on either side don't merge


def _replace_character(character: str) -> str:
    """Keep meaningful characters; turn symbols into spaces so words don't merge."""
    if character.isascii():
        return " " if character in "\n\r\t" or unicodedata.category(character) == "Cc" else character
    if character in _EMOJI_VARIATION_SELECTORS or unicodedata.category(character) == "Cf":
        return ""  # invisible parts of an emoji sequence (selectors, zero-width joiners)
    return _REMOVED if unicodedata.category(character) in _NOISE_CATEGORIES else character


@lru_cache(maxsize=None)
def clean_text(value: str) -> object:
    """Lowercase text and strip emojis, decorative symbols and stray punctuation.

    Letters and digits of every script are kept (accented names such as
    "andré" and non-Latin text stay intact); only characters that add no
    meaning are removed. Returns pd.NA if nothing meaningful is left.
    """
    text = unicodedata.normalize("NFKC", value).translate(_PUNCTUATION_MAP)
    text = "".join(_replace_character(character) for character in text)
    text = re.sub(r"-(?=\x00)", "", text)  # hyphen that only joined a removed emoji ("5-⭐" -> "5")
    text = text.replace(_REMOVED, " ")
    text = _DECORATIVE_ASCII.sub(" ", text)
    text = _REPEATED_PUNCTUATION.sub(r"\1", text)
    text = _EMPTY_BRACKETS.sub(" ", text)
    text = re.sub(r"\s+", " ", text)
    text = _SPACE_BEFORE_PUNCTUATION.sub(r"\1", text)
    text = text.strip(_EDGE_JUNK).strip().casefold()
    return text if text else pd.NA


class ChangeLog:
    """Collects what each cleaning step deleted or updated, for reporting."""

    def __init__(self) -> None:
        self.entries: list[dict[str, object]] = []

    def add(self, step: str, rows_deleted: int = 0, values_updated: int = 0, detail: str = "") -> None:
        self.entries.append({
            "step": step,
            "rows deleted": int(rows_deleted),
            "values updated": int(values_updated),
            "detail": detail,
        })

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.entries, columns=["step", "rows deleted", "values updated", "detail"])


def _count_changed(before: pd.Series, after: pd.Series) -> int:
    """Count cells whose value changed (a value becoming missing counts; NA to NA does not)."""
    before_text = before.astype("string")
    after_text = after.astype("string")
    both_missing = before_text.isna() & after_text.isna()
    differ = (before_text != after_text).fillna(True)
    return int((differ & ~both_missing).sum())


def clean_airbnb_data(data: pd.DataFrame, change_log: ChangeLog | None = None) -> pd.DataFrame:
    """Normalize listings and correct invalid, duplicate, or missing data.

    Pass a ChangeLog to record how many rows each step deleted and how many
    values it updated (see clean_airbnb_data_with_log).
    """
    log = change_log if change_log is not None else ChangeLog()

    cleaned = clean_column_names(data)
    renamed = sum(str(old) != new for old, new in zip(data.columns, cleaned.columns))
    log.add("Standardize column names", values_updated=renamed,
            detail="lowercase, separators replaced with spaces (e.g. 'NAME' -> 'name', 'host_identity_verified' -> 'host identity verified')")

    before = len(cleaned)
    cleaned = cleaned.drop_duplicates()
    log.add("Remove exact duplicate rows", rows_deleted=before - len(cleaned),
            detail="rows identical in every column")

    text_changes = 0
    for column in cleaned.columns:
        original = cleaned[column]
        cleaned[column] = original.map(
            lambda value: clean_text(value) if isinstance(value, str) else value
        )
        if not pd.api.types.is_numeric_dtype(original):
            text_changes += _count_changed(original.map(lambda v: v.strip().casefold() if isinstance(v, str) else v),
                                           cleaned[column])
    log.add("Clean text values", values_updated=text_changes,
            detail="emoji, decorative symbols, repeated punctuation and extra spaces removed (beyond lowercasing)")

    if BOROUGH_COLUMN in cleaned.columns:
        original = cleaned[BOROUGH_COLUMN]
        cleaned[BOROUGH_COLUMN] = original.map(_correct_borough_spelling)
        log.add("Correct borough misspellings", values_updated=_count_changed(original, cleaned[BOROUGH_COLUMN]),
                detail="e.g. 'brookln' -> 'brooklyn', 'manhatan' -> 'manhattan'")
        filled = _fill_borough_from_neighborhood(cleaned)
        log.add("Fill missing boroughs from neighborhood", values_updated=filled,
                detail="each neighborhood belongs to one borough")

    for column in CURRENCY_COLUMNS:
        if column in cleaned.columns:
            price_text = cleaned[column].astype("string")
            unparsable_before = int(price_text.isna().sum())
            price_text = price_text.str.replace(r"[$,]", "", regex=True)
            cleaned[column] = pd.to_numeric(price_text, errors="coerce")
            log.add(f"Convert '{column}' text to numbers", values_updated=int(cleaned[column].notna().sum()),
                    detail=f"'$1,060' -> 1060.0; {int(cleaned[column].isna().sum()) - unparsable_before} unparsable values set to missing")

    for column in CURRENCY_COLUMNS:
        if column in cleaned.columns:
            log.add(f"Check '{column}' for outliers", values_updated=0,
                    detail=_describe_price_outliers(cleaned[column]))

    for column, count in _clean_numeric_columns(cleaned).items():
        log.add(f"Set impossible '{column}' values to missing", values_updated=count,
                detail="outside the valid range " + {MINIMUM_NIGHTS_COLUMN: "1-365", AVAILABILITY_COLUMN: "0-365"}[column])
    log.add("Remove review dates after the data was collected", values_updated=_clean_review_dates(cleaned),
            detail=f"last review later than {DATA_COLLECTION_END_DATE}")
    log.add("Fill missing reviews per month for listings with no reviews", values_updated=_fill_review_gaps(cleaned),
            detail="0 reviews means 0 reviews per month")
    flagged = _clean_house_rules(cleaned)
    log.add("Add 'has house rules' flag and fill missing rules", values_updated=flagged,
            detail="missing house rules filled with an empty value; the flag records whether rules were given")

    dropped = []
    if LICENSE_COLUMN in cleaned.columns:
        dropped.append(LICENSE_COLUMN)
    dropped += [c for c in CONSTANT_COLUMNS if c in cleaned.columns and cleaned[c].nunique() <= 1]
    if dropped:
        cleaned = cleaned.drop(columns=dropped)
        log.add("Drop unnecessary columns", detail=", ".join(dropped) +
                " ('license' is almost entirely empty; the country columns hold a single value)")

    if PRICE_COLUMN in cleaned.columns:
        log.add("Keep listings without a price", detail=(
            f"{int(cleaned[PRICE_COLUMN].isna().sum()):,} listings have no price; they are kept for location and "
            "review analysis and left out of price statistics only"))

    return cleaned.copy()


def clean_airbnb_data_with_log(data: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Clean the data and return it with a table of rows deleted and values updated per step."""
    log = ChangeLog()
    cleaned = clean_airbnb_data(data, log)
    return cleaned, log.to_frame()


def _fill_borough_from_neighborhood(data: pd.DataFrame) -> int:
    """Fill a missing borough from the borough its neighborhood belongs to."""
    if NEIGHBORHOOD_COLUMN not in data.columns:
        return 0
    known = data.dropna(subset=[BOROUGH_COLUMN, NEIGHBORHOOD_COLUMN])
    known = known[known[BOROUGH_COLUMN].isin(NYC_BOROUGHS)]
    boroughs = known.groupby(NEIGHBORHOOD_COLUMN)[BOROUGH_COLUMN].agg(lambda s: s.mode().iloc[0])
    missing = data[BOROUGH_COLUMN].isna() & data[NEIGHBORHOOD_COLUMN].isin(boroughs.index)
    data.loc[missing, BOROUGH_COLUMN] = data.loc[missing, NEIGHBORHOOD_COLUMN].map(boroughs)
    return int(missing.sum())


def _describe_price_outliers(values: pd.Series, iqr_factor: float = 1.5) -> str:
    """Check a money column against the IQR rule (Tukey fences) and describe the result.

    Values are only reported, never changed: an outlier in a price column is a
    real listing price unless it is impossible (zero or negative).
    """
    values = values.dropna()
    if values.empty:
        return "no values to check"
    q1, q3 = values.quantile([0.25, 0.75])
    lower, upper = q1 - iqr_factor * (q3 - q1), q3 + iqr_factor * (q3 - q1)
    outliers = int(((values < lower) | (values > upper)).sum())
    impossible = int((values <= 0).sum())
    def money(value: float) -> str:
        return f"{'-' if value < 0 else ''}${abs(value):,.0f}"

    return (
        f"IQR rule (1.5 x IQR beyond the quartiles): fences {money(lower)} to {money(upper)}; "
        f"values run ${values.min():,.0f} to ${values.max():,.0f}; "
        f"{outliers:,} outliers and {impossible:,} zero or negative values found, so nothing was changed"
    )


def _clean_numeric_columns(data: pd.DataFrame) -> dict[str, int]:
    """Convert review and range-limited fields to numbers and null invalid ranges.

    Returns how many values were set to missing in each range-checked column.
    """
    numeric_columns = (
        MINIMUM_NIGHTS_COLUMN,
        AVAILABILITY_COLUMN,
        NUMBER_OF_REVIEWS_COLUMN,
        REVIEWS_PER_MONTH_COLUMN,
    )
    for column in numeric_columns:
        if column in data.columns:
            data[column] = pd.to_numeric(data[column], errors="coerce")

    valid_ranges = {
        MINIMUM_NIGHTS_COLUMN: (1, 365),
        AVAILABILITY_COLUMN: (0, 365),
    }
    changed = {}
    for column, (minimum, maximum) in valid_ranges.items():
        if column in data.columns:
            invalid = data[column].notna() & ~data[column].between(minimum, maximum)
            data.loc[invalid, column] = pd.NA
            changed[column] = int(invalid.sum())
    return changed


def _clean_review_dates(data: pd.DataFrame) -> int:
    """Parse review dates and remove dates later than the dataset's end date."""
    if LAST_REVIEW_COLUMN not in data.columns:
        return 0

    data[LAST_REVIEW_COLUMN] = pd.to_datetime(
        data[LAST_REVIEW_COLUMN],
        errors="coerce",
    )
    future_dates = data[LAST_REVIEW_COLUMN] > pd.Timestamp(DATA_COLLECTION_END_DATE)
    data.loc[future_dates, LAST_REVIEW_COLUMN] = pd.NaT
    return int(future_dates.sum())


def _fill_review_gaps(data: pd.DataFrame) -> int:
    """Set missing monthly reviews to zero for listings with no reviews."""
    required_columns = (NUMBER_OF_REVIEWS_COLUMN, REVIEWS_PER_MONTH_COLUMN)
    if not all(column in data.columns for column in required_columns):
        return 0

    fill = data[NUMBER_OF_REVIEWS_COLUMN].eq(0) & data[REVIEWS_PER_MONTH_COLUMN].isna()
    data.loc[fill, REVIEWS_PER_MONTH_COLUMN] = 0
    return int(fill.sum())


def _clean_house_rules(data: pd.DataFrame) -> int:
    """Record whether house rules were provided, then fill missing rules.

    Returns how many missing rules were filled.
    """
    if HOUSE_RULES_COLUMN not in data.columns:
        return 0

    data[HOUSE_RULES_COLUMN] = data[HOUSE_RULES_COLUMN].replace("", pd.NA)
    data[HAS_HOUSE_RULES_COLUMN] = data[HOUSE_RULES_COLUMN].notna()
    missing = int((~data[HAS_HOUSE_RULES_COLUMN]).sum())
    data[HOUSE_RULES_COLUMN] = data[HOUSE_RULES_COLUMN].fillna("")
    return missing


def _correct_borough_spelling(value: object) -> object:
    """Correct small spelling mistakes in known NYC borough names."""
    if not isinstance(value, str):
        return value

    matches = get_close_matches(value, NYC_BOROUGHS, n=1, cutoff=0.85)
    return matches[0] if matches else value
