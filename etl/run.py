"""Run the Python part of the pipeline: extract pages from the API, clean each one, and upsert it into Postgres.

The first run (empty table) loads the whole window; later runs load only rows changed since the last one.

Usage: python -m etl.run [--days 90] [--max-rows N]
"""

# argparse reads the command-line options (--days, --max-rows).
import argparse
# logging prints timestamped progress lines.
import logging

# load_dotenv copies the settings from the .env file into environment variables (if the file exists).
from dotenv import load_dotenv

# Our three pipeline modules: download, clean, and load.
from etl import clean, extract, load

# Logger for this module ("etl.run").
log = logging.getLogger(__name__)


# Read the command-line options.
def parse_args() -> argparse.Namespace:
    """Return the parsed command-line options."""
    # The parser shows the module docstring as help text (python -m etl.run --help).
    parser = argparse.ArgumentParser(description=__doc__)
    # --days: how many days back the first load goes (90 for the real warehouse, fewer for a quick dev sample).
    parser.add_argument("--days", type=int, default=90, help="load requests created in the last N days")
    # --max-rows: stop after N rows; only for quick tests (default: no limit).
    parser.add_argument("--max-rows", type=int, default=None, help="stop after N rows (for tests)")
    # Parse sys.argv and return the values.
    return parser.parse_args()


# Extract, clean and load every page, and log the totals.
def main() -> None:
    """Run extract -> clean -> load for all pages matching the requested window."""
    # Show INFO messages with a timestamp and the module name, for example "12:00:01 etl.extract Downloaded ...".
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    # Read the command-line options.
    args = parse_args()
    # Put the POSTGRES_* settings from .env into the environment (in GitHub Actions they come from secrets instead).
    load_dotenv()
    # Running total of rows written to Postgres.
    total = 0
    # Open one database connection for the whole run; "with" closes it at the end.
    with load.connect() as conn:
        # Make sure the raw schema and table exist (and add the watermark column to older tables).
        load.create_raw_table(conn)
        # The newest :updated_at already stored, or None for an empty table / rows without a watermark.
        since = load.last_source_update(conn)
        # No watermark: full load of the window, for example created_date >= '2026-09-24' for --days 90.
        if since is None:
            # Filter on the open date only.
            where = extract.first_load_filter(args.days)
        # Watermark found: incremental load, only rows the city changed since then (new requests and updates).
        else:
            # Filter on :updated_at after the watermark, inside the same window.
            where = extract.incremental_filter(since, args.days)
        # Log which kind of load this is and its filter.
        log.info("%s load with filter: %s", "Full" if since is None else "Incremental", where)
        # Download the matching rows page by page.
        for raw_page in extract.extract_pages(where, max_rows=args.max_rows):
            # Clean the page (types, spacing, case, ZIPs, bad-date flag) and upsert it.
            total += load.upsert_page(conn, clean.clean(raw_page))
            # Report progress after each page.
            log.info("Upserted %d rows so far", total)
    # Final summary.
    log.info("Done: %d rows upserted", total)


# Run main() only when this file is executed (python -m etl.run), not when it is imported.
if __name__ == "__main__":
    # Start the pipeline.
    main()
