"""Extract NYC 311 service requests from the NYC Open Data Socrata v2 API, one page at a time."""

# logging prints progress messages with a timestamp, so long downloads show where they are.
import logging
# date/timedelta compute the start of the download window ("90 days ago"); datetime and timezone format watermarks.
from datetime import date, datetime, timedelta, timezone
# Iterator is the type hint for a function that yields pages one by one instead of returning them all at once.
from collections.abc import Iterator

# pandas turns each downloaded page (a list of JSON objects) into a table (DataFrame).
import pandas as pd
# requests performs the HTTP GET calls to the API.
import requests
# HTTPAdapter plugs a retry policy into a requests session.
from requests.adapters import HTTPAdapter
# Retry (from urllib3, the library under requests) describes when and how often a failed request is repeated.
from urllib3.util import Retry

# The v2 "resource" endpoint of the dataset "311 Service Requests from 2020 to Present" (dataset id erm2-nwe9).
API_URL = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"

# The 16 source columns the analysis questions need (see questions.md) plus the :updated_at watermark;
# everything else is never downloaded.
COLUMNS = [
    # unique_key is the request's id: the primary key that identifies one service request.
    "unique_key",
    # created_date is when the request was opened: used for dim_date and resolution time (question 4).
    "created_date",
    # closed_date is when the request was closed (empty if still open): used for resolution time (question 4).
    "closed_date",
    # agency is the short agency code (for example "NYPD"): key of dim_agencies (question 1).
    "agency",
    # agency_name is the full agency name (for example "New York City Police Department"): label in dim_agencies.
    "agency_name",
    # complaint_type is shown on the portal as "Problem": the middle level of dim_problems.
    "complaint_type",
    # descriptor is shown as "Problem Detail": the lowest level of dim_problems.
    "descriptor",
    # status is the request state (Open, In Progress, Closed, ...): dim_statuses (question 6).
    "status",
    # open_data_channel_type is how the request was submitted (ONLINE, PHONE, ...): dim_channels (question 5).
    "open_data_channel_type",
    # street_name is the street of the incident: dim_addresses (questions 2 and 3).
    "street_name",
    # incident_address is the full street address (house number + street): dim_addresses.
    "incident_address",
    # incident_zip is the 5-digit ZIP code of the incident: dim_addresses.
    "incident_zip",
    # city is the city or neighborhood name the address belongs to: dim_addresses.
    "city",
    # borough is one of the 5 NYC boroughs (or "Unspecified"): dim_addresses (question 3).
    "borough",
    # latitude of the incident location: dim_locations (for maps).
    "latitude",
    # longitude of the incident location: dim_locations (for maps).
    "longitude",
    # :updated_at is a Socrata system field: when the city last changed the row (UTC). Stored as source_updated_at,
    # it is the watermark for incremental loads (the next run asks only for rows changed after the newest one).
    ":updated_at",
]

# The system field :updated_at is renamed, because a name starting with ":" is awkward in pandas and Postgres.
RENAMES = {":updated_at": "source_updated_at"}

# Rows per API call; 50,000 is the documented maximum page size of the Socrata v2 API.
PAGE_SIZE = 50_000

# Seconds to wait for one API response; without a token a full page can take over a minute, so allow 5 minutes.
REQUEST_TIMEOUT = 300

# Retry policy for the API, which without a token sometimes stalls (observed: no answer for over 5 minutes on
# 2026-12-23, while the same page normally takes 5-70 seconds). One stall must not kill a whole unattended run.
RETRY = Retry(
    # Repeat a failed request up to 5 times before giving up.
    total=5,
    # Wait between attempts grows exponentially (about 1, 2, 4, 8, 16 seconds); a 429 "Retry-After" header wins.
    backoff_factor=1,
    # Also retry when the server answers "too many requests" (429) or reports a temporary server error (5xx).
    status_forcelist=[429, 500, 502, 503, 504],
    # Only GET is used; it is safe to repeat because it does not change anything on the server.
    allowed_methods=["GET"],
)

# One HTTP session for all calls: it reuses the connection and applies the retry policy.
SESSION = requests.Session()
# Use the retry policy for every https:// URL called through this session.
SESSION.mount("https://", HTTPAdapter(max_retries=RETRY))

# A module-level logger named after this file ("etl.extract"), so log lines show where they come from.
log = logging.getLogger(__name__)


# Build the SoQL filter for the first (full) load: all requests created in the last `days` days.
def first_load_filter(days: int = 90) -> str:
    """Return a SoQL WHERE clause selecting requests created in the last `days` days."""
    # Compute the first day of the window, for example 90 days before today.
    start = date.today() - timedelta(days=days)
    # SoQL compares dates as ISO text in single quotes, for example created_date >= '2026-09-24'.
    return f"created_date >= '{start.isoformat()}'"


# Build the SoQL filter for an incremental load: rows the city changed after `since`, inside the same window.
def incremental_filter(since: datetime, days: int = 90) -> str:
    """Return a SoQL WHERE clause selecting rows updated after `since` and created in the last `days` days."""
    # :updated_at is in UTC; convert the watermark to UTC and format it with milliseconds, like the API does.
    watermark = since.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
    # Changed after the watermark AND still inside the retention window (older requests would be deleted anyway).
    return f":updated_at > '{watermark}' AND {first_load_filter(days)}"


# Download a single page of rows from the API.
def fetch_page(where: str, offset: int, limit: int) -> list[dict]:
    """Download up to `limit` rows matching `where`, skipping the first `offset` rows."""
    # Query parameters in Socrata's SoQL language; requests URL-encodes them for us.
    params = {
        # $select asks only for our 17 fields, which cuts the download size by more than half.
        "$select": ",".join(COLUMNS),
        # $where filters on the server, so only the rows we want are sent.
        "$where": where,
        # $order by the system row id (:id) gives a stable order, so paging with $offset never skips or repeats rows.
        "$order": ":id",
        # $limit is the page size: how many rows this call returns at most.
        "$limit": limit,
        # $offset is how many rows of the ordered result to skip: 0, then 50000, then 100000, ...
        "$offset": offset,
    }
    # Send the GET request through the retrying session; each attempt waits up to REQUEST_TIMEOUT seconds.
    response = SESSION.get(API_URL, params=params, timeout=REQUEST_TIMEOUT)
    # Stop with a clear error if the API answered with an HTTP error (for example 429 too many requests or 500).
    response.raise_for_status()
    # The body is a JSON list of objects, one per row; empty fields are simply missing from the object.
    return response.json()


# Download every row matching the filter, yielding one DataFrame per page so memory stays small.
def extract_pages(where: str, max_rows: int | None = None) -> Iterator[pd.DataFrame]:
    """Yield pages (DataFrames) of all rows matching `where`; stop after `max_rows` rows if given (for tests)."""
    # Number of rows downloaded so far; also the $offset of the next page.
    offset = 0
    # Keep fetching pages until the API runs out of rows or we reach max_rows.
    while True:
        # Page size for this call: a full page, or fewer if max_rows is close.
        limit = PAGE_SIZE if max_rows is None else min(PAGE_SIZE, max_rows - offset)
        # Download the page as a list of row objects.
        rows = fetch_page(where, offset, limit)
        # Stop when the API returns nothing (the previous page was exactly the last one).
        if not rows:
            # Leave the loop; the generator then ends.
            break
        # Build the DataFrame with all 17 fields in a fixed order (even if some are missing in this page) and rename
        # :updated_at to source_updated_at.
        # dtype="str" keeps every column as text (the API sends only text); without it, a column that is empty in
        # every row of the page would be guessed as float and the text cleaning (.str) would fail on it.
        page = pd.DataFrame(rows, columns=COLUMNS, dtype="str").rename(columns=RENAMES)
        # Move the offset forward by the number of rows received.
        offset += len(rows)
        # Report progress, for example "Downloaded 50000 rows (total 100000)".
        log.info("Downloaded %d rows (total %d)", len(rows), offset)
        # Hand this page to the caller (cleaning / loading) before downloading the next one.
        yield page
        # A short page means it was the last one; also stop once max_rows is reached.
        if len(rows) < limit or (max_rows is not None and offset >= max_rows):
            # Leave the loop; the generator then ends.
            break
