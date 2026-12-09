"""Store the cleaned Airbnb listings in a SQLite database, using SQLAlchemy.

The ``Listing`` model below is the single description of the ``listings``
table: SQLAlchemy builds the schema from it, and its column types decide how
values from the cleaned DataFrame or CSV are checked and converted.
"""

from __future__ import annotations

import csv
import math
import sqlite3
from collections.abc import Iterable, Iterator
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import (
    REAL,
    CheckConstraint,
    ColumnElement,
    Engine,
    Index,
    Text,
    create_engine,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.types import TypeDecorator

from .config import CLEAN_DATA_PATH, DATABASE_DUMP_PATH, DATABASE_PATH


class TrueFalseText(TypeDecorator):
    """A boolean stored as the text 'True' or 'False'.

    SQLite has no boolean type; text keeps the values readable in any SQL tool
    and in the web report's grid.
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: bool | None, dialect) -> str | None:
        return None if value is None else str(bool(value))

    def process_result_value(self, value: str | None, dialect) -> bool | None:
        return None if value is None else value == "True"

    @property
    def python_type(self) -> type:
        return bool


class Base(DeclarativeBase):
    # SQL type for each Python annotation used by the model.
    type_annotation_map = {str: Text, float: REAL, bool: TrueFalseText}


class Listing(Base):
    """One Airbnb listing: a row of the cleaned data and of the listings table.

    Attributes follow the cleaned CSV's column order. Database column names are
    the CSV's, with spaces (``host_id`` is stored as "host id"). ``None`` means
    the value is missing.
    """

    __tablename__ = "listings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    name: Mapped[str | None]
    host_id: Mapped[int] = mapped_column("host id")
    host_identity_verified: Mapped[str | None] = mapped_column("host identity verified")
    host_name: Mapped[str | None] = mapped_column("host name")
    neighborhood_group: Mapped[str | None] = mapped_column("neighborhood group")
    neighborhood: Mapped[str | None]
    lat: Mapped[float | None]
    long: Mapped[float | None]
    instant_bookable: Mapped[bool | None] = mapped_column("instant bookable")
    cancellation_policy: Mapped[str | None] = mapped_column("cancellation policy")
    room_type: Mapped[str] = mapped_column("room type")
    construction_year: Mapped[int | None] = mapped_column("construction year")
    price: Mapped[float | None]
    service_fee: Mapped[float | None] = mapped_column("service fee")
    minimum_nights: Mapped[int | None] = mapped_column("minimum nights")
    number_of_reviews: Mapped[int | None] = mapped_column("number of reviews")
    last_review: Mapped[date | None] = mapped_column("last review")
    reviews_per_month: Mapped[float | None] = mapped_column("reviews per month")
    review_rate_number: Mapped[int | None] = mapped_column("review rate number")
    calculated_host_listings_count: Mapped[int | None] = mapped_column(
        "calculated host listings count"
    )
    availability_365: Mapped[int | None] = mapped_column("availability 365")
    house_rules: Mapped[str | None] = mapped_column("house rules")
    has_house_rules: Mapped[bool] = mapped_column("has house rules")

    __table_args__ = (
        CheckConstraint("\"instant bookable\" IN ('True', 'False')"),
        CheckConstraint("\"has house rules\" IN ('True', 'False')"),
        Index("idx_listings_host_id", "host id"),
        Index("idx_listings_neighborhood_group", "neighborhood group"),
        Index("idx_listings_room_type", "room type"),
    )

    def __repr__(self) -> str:
        return f"Listing(id={self.id}, name={self.name!r}, room_type={self.room_type!r})"


TABLE_NAME = Listing.__tablename__
# (attribute, column name, Python type, nullable) for every column, in order.
_COLUMNS = tuple(
    (prop.key, column.name, column.type.python_type, column.nullable)
    for prop in Listing.__mapper__.column_attrs
    for column in prop.columns
)


# --------------------------------------------------------------------------- #
# Converting values to the model's types
# --------------------------------------------------------------------------- #
def _is_missing(value: object) -> bool:
    """None, "", NaN, NaT and pd.NA are all missing values."""
    # Check pd.NA / NaT first: comparing pd.NA with == returns pd.NA, which
    # raises "boolean value of NA is ambiguous" when used in an if.
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, str):
        return value == ""
    if isinstance(value, float):
        return math.isnan(value)
    return False


def _to_int(value: object) -> int:
    # Whole-number columns are written as "10.0" in the cleaned CSV.
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            pass
    number = float(value)
    if not number.is_integer():
        raise ValueError(f"Expected a whole number, got {value!r}")
    return int(number)


def _to_bool(value: object) -> bool:
    if value in ("True", "False"):
        return value == "True"
    if value not in (True, False):  # also accepts numpy bools and 0/1
        raise ValueError(f"Expected True or False, got {value!r}")
    return bool(value)


def _to_date(value: object) -> date:
    if isinstance(value, datetime):  # pd.Timestamp is a datetime too
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


_CONVERTERS = {int: _to_int, float: float, str: str, bool: _to_bool, date: _to_date}


def to_listing_row(values: dict[str, object]) -> dict[str, object]:
    """Check and convert one row of raw values into the model's types.

    ``values`` is keyed by column name ("host id"); the result by attribute
    name (host_id), ready to insert. Raises KeyError for a missing column and
    ValueError for a value of the wrong type or a missing required value.
    """
    row = {}
    for key, column, python_type, nullable in _COLUMNS:
        if column not in values:
            raise KeyError(f"missing the column {column!r}")
        value = values[column]
        if _is_missing(value):
            if not nullable:
                raise ValueError(f"{column!r} is missing")
            row[key] = None
        else:
            try:
                row[key] = _CONVERTERS[python_type](value)
            except (TypeError, ValueError) as error:
                raise ValueError(f"{column!r}: {error}") from error
    return row


def listing_rows_from_csv(csv_path: str | Path | None = None) -> Iterator[dict[str, object]]:
    """Yield a checked row for each line of the cleaned CSV."""
    csv_path = Path(csv_path or CLEAN_DATA_PATH)
    with csv_path.open(newline="", encoding="utf-8") as file:
        for line_number, values in enumerate(csv.DictReader(file), start=2):
            try:
                yield to_listing_row(values)
            except (KeyError, ValueError) as error:
                raise ValueError(f"{csv_path}, line {line_number}: {error}") from error


def listing_rows_from_dataframe(data: pd.DataFrame) -> Iterator[dict[str, object]]:
    """Yield a checked row for each row of the cleaned DataFrame."""
    columns = [column for _, column, _, _ in _COLUMNS]
    missing = [column for column in columns if column not in data.columns]
    if missing:
        raise KeyError(f"Cleaned data is missing the columns {missing!r}")
    for position, values in enumerate(zip(*(data[column] for column in columns))):
        try:
            yield to_listing_row(dict(zip(columns, values)))
        except ValueError as error:
            raise ValueError(f"Cleaned data, row {position}: {error}") from error


# --------------------------------------------------------------------------- #
# Engines
# --------------------------------------------------------------------------- #
def get_engine(database_path: str | Path | None = None, read_only: bool = False) -> Engine:
    """Return a SQLAlchemy engine for the SQLite database.

    A read-only engine opens the file with SQLite's ``mode=ro``, so no
    statement can change it, and it fails if the file does not exist.
    """
    database_path = Path(database_path or DATABASE_PATH).resolve()
    if not read_only:
        return create_engine(f"sqlite:///{database_path}")
    uri = f"{database_path.as_uri()}?mode=ro"
    return create_engine(
        "sqlite://",
        creator=lambda: sqlite3.connect(uri, uri=True, check_same_thread=False),
    )


# --------------------------------------------------------------------------- #
# Writing and reading
# --------------------------------------------------------------------------- #
def create_database(
    listings: pd.DataFrame | Iterable[dict[str, object]] | None = None,
    database_path: str | Path | None = None,
) -> Path:
    """Write listings to a fresh SQLite database, replacing any previous one.

    ``listings`` may be the cleaned DataFrame or rows from ``to_listing_row``.
    With no listings given, the cleaned CSV is read.
    """
    if listings is None:
        listings = listing_rows_from_csv()
    elif isinstance(listings, pd.DataFrame):
        listings = listing_rows_from_dataframe(listings)
    database_path = Path(database_path or DATABASE_PATH)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    database_path.unlink(missing_ok=True)

    engine = get_engine(database_path)
    try:
        # The model creates the table with its types, checks and indexes;
        # pandas' to_sql then appends the checked rows through SQLAlchemy.
        Base.metadata.create_all(engine)
        frame = _to_sql_frame(list(listings))
        with engine.begin() as connection:  # one transaction
            frame.to_sql(TABLE_NAME, connection, if_exists="append", index=False, chunksize=10_000)
    finally:
        engine.dispose()
    return database_path


def _to_sql_frame(rows: list[dict[str, object]]) -> pd.DataFrame:
    """Turn checked rows (keyed by attribute) into a DataFrame keyed by column name.

    Values are stored as the model stores them: booleans as 'True'/'False'
    text and dates as ISO text. ``dtype=object`` keeps whole numbers as ints
    even when a column has missing values.
    """
    frame = pd.DataFrame(rows, columns=[key for key, _, _, _ in _COLUMNS], dtype=object)
    for key, _, python_type, _ in _COLUMNS:
        if python_type is bool:
            frame[key] = frame[key].map(lambda v: None if v is None else str(bool(v)))
        elif python_type is date:
            frame[key] = frame[key].map(lambda v: None if v is None else v.isoformat())
    frame.columns = [column for _, column, _, _ in _COLUMNS]
    return frame


def export_sql_dump(
    database_path: str | Path | None = None,
    dump_path: str | Path | None = None,
) -> Path:
    """Write the database as a plain-text SQL script (schema plus INSERT statements).

    The script rebuilds the database in any SQLite tool, e.g.
    ``sqlite3 new.db < airbnb_listings.sql``.
    """
    dump_path = Path(dump_path or DATABASE_DUMP_PATH)
    dump_path.parent.mkdir(parents=True, exist_ok=True)
    engine = get_engine(database_path, read_only=True)
    try:
        # iterdump() is specific to Python's sqlite3 driver: use its connection.
        connection = engine.raw_connection()
        try:
            with dump_path.open("w", encoding="utf-8") as file:
                for statement in connection.driver_connection.iterdump():
                    file.write(statement + "\n")
        finally:
            connection.close()
    finally:
        engine.dispose()
    return dump_path


def load_listings(
    *conditions: ColumnElement[bool],
    database_path: str | Path | None = None,
) -> list[Listing]:
    """Read listings back from the database, optionally filtered, in id order.

    Conditions are SQLAlchemy expressions on the model, for example
    ``load_listings(Listing.room_type == "hotel room", Listing.price < 100)``.
    """
    engine = get_engine(database_path, read_only=True)
    try:
        with Session(engine) as session:
            query = select(Listing).where(*conditions).order_by(Listing.id)
            return list(session.scalars(query))
    finally:
        engine.dispose()


if __name__ == "__main__":
    path = create_database()
    print(f"Database saved to: {path} ({len(load_listings(database_path=path)):,} listings)")
