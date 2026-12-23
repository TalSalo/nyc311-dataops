"""Load cleaned NYC 311 pages into Postgres: create the raw table once, then upsert each page into it."""

# os reads the database settings (host, user, password, ...) from environment variables.
import os
# datetime is the type of the incremental-load watermark returned by last_source_update().
from datetime import datetime

# pandas is the type of the cleaned page we receive from clean.py.
import pandas as pd
# psycopg (version 3) is the Postgres driver: it opens the connection and streams rows with COPY.
import psycopg

# Schema (folder of tables) for data exactly as Python loaded it; dbt reads from here and builds the star schema.
RAW_SCHEMA = "raw"
# Fully qualified name of the raw table: one row per service request (unique_key).
RAW_TABLE = f"{RAW_SCHEMA}.service_requests"

# Column names and Postgres types of the raw table, in the same order as the cleaned DataFrame.
RAW_COLUMNS = {
    # Request id from the source; the primary key, so each request is stored once.
    "unique_key": "bigint primary key",
    # When the request was opened (New York local time, no time zone in the source).
    "created_date": "timestamp not null",
    # When the request was closed; NULL while it is still open.
    "closed_date": "timestamp",
    # Agency code, for example NYPD.
    "agency": "text",
    # Full agency name.
    "agency_name": "text",
    # "Problem" (uppercased), for example NOISE - RESIDENTIAL.
    "complaint_type": "text",
    # "Problem Detail" (uppercased), for example LOUD MUSIC/PARTY.
    "descriptor": "text",
    # Status, for example Closed.
    "status": "text",
    # Submission channel, for example ONLINE.
    "open_data_channel_type": "text",
    # Street name (uppercased, single-spaced).
    "street_name": "text",
    # Full address (uppercased, single-spaced).
    "incident_address": "text",
    # 5-digit ZIP code; NULL when missing or invalid.
    "incident_zip": "text",
    # City or neighborhood (uppercased).
    "city": "text",
    # Borough (uppercased).
    "borough": "text",
    # Latitude in degrees; double precision keeps all source digits.
    "latitude": "double precision",
    # Longitude in degrees.
    "longitude": "double precision",
    # True when the close time is at least a minute before the open time (bad source data).
    "closed_before_created": "boolean not null",
    # When the city last changed the row (Socrata :updated_at, UTC); its maximum is the incremental-load watermark.
    "source_updated_at": "timestamptz",
}


# Open a connection to Postgres using the POSTGRES_* environment variables (read from .env by the caller).
def connect() -> psycopg.Connection:
    """Return a new Postgres connection built from the POSTGRES_* environment variables."""
    # psycopg.connect takes the libpq connection settings as keyword arguments.
    return psycopg.connect(
        # Server host name: localhost for Docker, the Neon host in the cloud.
        host=os.environ["POSTGRES_HOST"],
        # Server port, normally 5432.
        port=os.environ["POSTGRES_PORT"],
        # Database user.
        user=os.environ["POSTGRES_USER"],
        # Password of that user.
        password=os.environ["POSTGRES_PASSWORD"],
        # Database name.
        dbname=os.environ["POSTGRES_DB"],
        # "prefer" uses TLS encryption when the server offers it (Neon requires it; local Docker has none).
        sslmode=os.environ.get("POSTGRES_SSLMODE", "prefer"),
    )


# Create the raw schema and table if they do not exist yet (safe to call on every run).
def create_raw_table(conn: psycopg.Connection) -> None:
    """Create schema `raw` and table `raw.service_requests` if missing."""
    # Turn the column dictionary into "name type" lines for the CREATE TABLE statement.
    columns_sql = ",\n    ".join(f"{name} {sql_type}" for name, sql_type in RAW_COLUMNS.items())
    # A cursor sends SQL statements over the connection.
    with conn.cursor() as cur:
        # Create the schema (a namespace for tables) only if it does not exist.
        cur.execute(f"create schema if not exists {RAW_SCHEMA}")
        # Create the table with our columns plus loaded_at: when the row was last inserted or updated.
        cur.execute(
            f"create table if not exists {RAW_TABLE} (\n    {columns_sql},\n"
            "    loaded_at timestamptz not null default now()\n)"
        )
        # Migration for tables created before incremental loading existed: add the watermark column if it is missing.
        cur.execute(f"alter table {RAW_TABLE} add column if not exists source_updated_at timestamptz")
    # Make the changes permanent.
    conn.commit()


# Read the incremental-load watermark: the newest :updated_at already stored.
def last_source_update(conn: psycopg.Connection) -> datetime | None:
    """Return max(source_updated_at) of the raw table, or None if the table is empty or has no watermarks yet."""
    # max() of an empty table, or of a column that is all NULL (rows loaded before the migration), returns NULL.
    return conn.execute(f"select max(source_updated_at) from {RAW_TABLE}").fetchone()[0]


# Convert a cleaned page into plain Python rows (None for missing values) that psycopg can send.
def to_rows(page: pd.DataFrame) -> list[tuple]:
    """Return the page as a list of tuples of plain Python values, with None instead of NaN/NaT/NA."""
    # astype(object) turns numpy numbers/timestamps into Python objects; where() replaces every missing value by None.
    values = page[list(RAW_COLUMNS)].astype(object).where(page[list(RAW_COLUMNS)].notna(), None)
    # itertuples yields one tuple per row; name=None returns plain tuples instead of named tuples.
    return list(values.itertuples(index=False, name=None))


# Insert new requests and update existing ones (same unique_key) from one cleaned page.
def upsert_page(conn: psycopg.Connection, page: pd.DataFrame) -> int:
    """Upsert one cleaned page into raw.service_requests and return the number of rows written."""
    # Comma-separated list of our column names, reused in several statements.
    column_list = ", ".join(RAW_COLUMNS)
    # For every column except the key: "col = excluded.col", i.e. take the newly arrived value.
    update_list = ", ".join(f"{c} = excluded.{c}" for c in RAW_COLUMNS if c != "unique_key")
    # A cursor sends SQL statements over the connection.
    with conn.cursor() as cur:
        # A temporary table with the same columns, private to this connection and dropped automatically at commit.
        cur.execute(f"create temp table page_rows (like {RAW_TABLE} including defaults) on commit drop")
        # COPY is Postgres's bulk-load command: much faster than one INSERT per row.
        with cur.copy(f"copy page_rows ({column_list}) from stdin") as copy:
            # Stream every row of the page into the temporary table.
            for row in to_rows(page):
                # write_row encodes the Python values into Postgres's COPY format.
                copy.write_row(row)
        # Move the rows into the raw table: insert new keys, and for existing keys overwrite the values.
        cur.execute(
            f"insert into {RAW_TABLE} ({column_list}) select {column_list} from page_rows "
            f"on conflict (unique_key) do update set {update_list}, loaded_at = now()"
        )
        # rowcount is the number of rows inserted or updated by the last statement.
        written = cur.rowcount
    # Commit makes the page permanent (and drops the temporary table).
    conn.commit()
    # Report how many rows this page wrote.
    return written
