"""Clean one page of raw NYC 311 rows: convert types, fix spacing and letter case, blank invalid ZIPs, flag bad dates."""

# pandas provides the DataFrame (table) and the vectorized text, date and number functions used below.
import pandas as pd

# All text columns: each one gets repeated spaces collapsed and leading/trailing spaces removed.
TEXT_COLUMNS = [
    # Agency code, for example "NYPD".
    "agency",
    # Full agency name, for example "New York City Police Department".
    "agency_name",
    # "Problem", for example "Noise - Residential".
    "complaint_type",
    # "Problem Detail", for example "Loud Music/Party".
    "descriptor",
    # Request status, for example "In Progress".
    "status",
    # Submission channel, for example "ONLINE".
    "open_data_channel_type",
    # Street of the incident, for example "EAST 86 STREET".
    "street_name",
    # Full address, for example "221 EAST 86 STREET".
    "incident_address",
    # ZIP code, for example "11236".
    "incident_zip",
    # City or neighborhood, for example "BROOKLYN".
    "city",
    # Borough, for example "QUEENS".
    "borough",
]

# Columns written in mixed case in the source ("Heat/Hot Water" vs "HEAT/HOT WATER"); uppercase merges the variants.
UPPER_COLUMNS = [
    # 194 Problem values shrink to 181 once case is unified.
    "complaint_type",
    # 898 Problem Detail values shrink to 842 once case is unified.
    "descriptor",
    # 694 street names had case variants, for example "avenue" / "Avenue" / "AVENUE".
    "street_name",
    # Addresses share the street-name variants.
    "incident_address",
    # 7 city names had case variants, for example "queens" / "Queens" / "QUEENS".
    "city",
    # Boroughs are already uppercase except "Unspecified", which becomes "UNSPECIFIED".
    "borough",
]

# Date-time columns that arrive as ISO text, for example "2026-09-24T00:46:12.000" (New York local time).
DATE_COLUMNS = [
    # When the request was opened.
    "created_date",
    # When the request was closed; empty while the request is still open.
    "closed_date",
]

# Numeric columns that arrive as text, for example "40.64723230429203".
NUMBER_COLUMNS = [
    # Latitude in degrees (all values are inside NYC, about 40.49 to 40.92).
    "latitude",
    # Longitude in degrees (all values are inside NYC, about -74.26 to -73.70).
    "longitude",
]


# Collapse runs of whitespace into one space and trim both ends, for example "BAY   10 STREET" -> "BAY 10 STREET".
def squeeze_spaces(values: pd.Series) -> pd.Series:
    """Return the text values with repeated whitespace collapsed to one space and the ends trimmed."""
    # \s+ matches one or more whitespace characters; replace each run with a single space, then strip the ends.
    return values.str.replace(r"\s+", " ", regex=True).str.strip()


# Keep only real 5-digit ZIP codes; anything else (for example "1704" or "N/A") becomes empty (NA).
def valid_zip(values: pd.Series) -> pd.Series:
    """Return the ZIP values, with anything that is not exactly 5 digits replaced by NA."""
    # True where the value is exactly five digits; empty values give NA, which fillna turns into False.
    is_valid = values.str.fullmatch(r"\d{5}").fillna(False).astype(bool)
    # where() keeps values where is_valid is True and puts NA everywhere else.
    return values.where(is_valid)


# Clean one raw page from extract.py and return a new, cleaned DataFrame.
def clean(raw: pd.DataFrame) -> pd.DataFrame:
    """Return a cleaned copy of a raw page: correct types, tidy text, valid ZIPs and a bad-date flag."""
    # Work on a copy so the caller's raw page is never changed.
    df = raw.copy()
    # unique_key is a text of digits in the source; store it as a 64-bit integer (the fact table's natural key).
    df["unique_key"] = df["unique_key"].astype("int64")
    # Go through every text column.
    for column in TEXT_COLUMNS:
        # Collapse repeated spaces and trim the ends.
        df[column] = squeeze_spaces(df[column])
    # Go through every column that needs one consistent letter case.
    for column in UPPER_COLUMNS:
        # Convert to uppercase so different spellings of the same value become identical.
        df[column] = df[column].str.upper()
    # Blank out the few ZIP codes that are not 5 digits.
    df["incident_zip"] = valid_zip(df["incident_zip"])
    # Go through every date column.
    for column in DATE_COLUMNS:
        # Parse ISO 8601 text into real date-times; empty values become NaT (not-a-time).
        df[column] = pd.to_datetime(df[column], format="ISO8601")
    # The watermark arrives as ISO text in UTC with a "Z", for example "2026-12-23T02:31:16.893Z"; parse it into a
    # time-zone-aware date-time (UTC), so it is stored exactly in Postgres (timestamptz).
    df["source_updated_at"] = pd.to_datetime(df["source_updated_at"], format="ISO8601")
    # Go through every numeric column.
    for column in NUMBER_COLUMNS:
        # Parse the text into floating-point numbers; empty values become NaN.
        df[column] = pd.to_numeric(df[column])
    # closed_date is rounded down to the minute in the source (99.7% end in :00), so compare against the open time's
    # minute: a request closed in the same minute it was opened is valid. Only a close at least one whole minute
    # before the open time (348 of 988,986 rows in 90 days) is flagged; dbt excludes those from resolution time.
    df["closed_before_created"] = df["closed_date"] < df["created_date"].dt.floor("min")
    # Return the cleaned page.
    return df
