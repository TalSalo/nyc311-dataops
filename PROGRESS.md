# Progress - NYC 311 DataOps / DWH Demo

This file tracks the project's progress. The README will be written from it.

## Project goal

ETL demo: extract NYC 311 Service Requests from an open API, clean the data in Python, model it as a star schema with dbt, load it into Postgres, and analyze it in Power BI. The pipeline runs automatically every day, so clicking Refresh in Power BI shows the latest data.

## Architecture decisions (2026-12-21)

| Topic | Decision | Reason |
|---|---|---|
| Source | [NYC 311 Service Requests 2020-present](https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9/about_data) via the Socrata API | Open data with an API |
| Data volume | Only the needed columns (`$select`), the last 90 days (`$where`), then incremental loads | The full dataset is many GB; the free database has about 0.5 GB |
| Warehouse | Neon (free hosted Postgres) | Always reachable from GitHub, DBeaver and Power BI |
| Transform | dbt (dbt-postgres) | Star schema with tests, hooks and ephemeral models |
| Testing | Docker Postgres service container in GitHub Actions | dbt is tested on a throwaway database before it touches Neon |
| Scheduling | cron-job.org triggers the GitHub Actions workflow daily via the `workflow_dispatch` API | GitHub's built-in `schedule` trigger is often delayed or skipped |
| Repository | Public GitHub repo under TalSalo | Portfolio demo; unlimited free Actions minutes |

## Plan

| # | Step | Status |
|---|---|---|
| 1 | Create the public GitHub repo and push the project files | Done |
| 2 | Extract with Python (Socrata API: needed columns, last 90 days, incremental) and clean the data with Python | Done (the incremental `:updated_at` filter is wired in step 5, where the last-run time is stored) |
| 3 | Star schema with dbt: `fact_service_requests`, `dim_agencies`, `dim_statuses`, `dim_addresses` (street, zip, city, borough), `dim_locations` (latitude/longitude), `dim_date`, `dim_problems` (category > problem > problem detail, categories from a dbt seed), `dim_channels` | Done (on local Docker Postgres with a 7-day sample) |
| 4 | Add dbt pre-hooks, post-hooks, tests and ephemeral models where useful | Done |
| 5 | Load into Neon Postgres and browse the data in DBeaver | Pending |
| 6 | Automation: GitHub Actions workflow (dbt tests on Docker Postgres, then load to Neon), triggered daily by cron-job.org | Pending |
| 7 | Connect Power BI to Neon and build the analysis | Pending |

## Log

### 2026-12-21 - Setup and planning
- Checked tools: Git, GitHub CLI (logged in as TalSalo), Python 3.13 and Docker Desktop are installed. No Postgres server and no dbt yet.
- Found that `requirements.txt` pins pandas 2.2.2 and psycopg2-binary 2.9.9, which do not install on Python 3.13. These will be updated to current versions in step 2.
- Agreed on the architecture decisions above.
- Created this PROGRESS.md.

### 2026-12-21 - Step 1: GitHub repository
- Created the public repo https://github.com/TalSalo/nyc311-dataops (branch `main`).
- Added `.gitignore` so secrets (`.env`), virtual environments, dbt build output and local data files are never committed.
- Pushed the initial files: `CLAUDE.md`, `PLAN.md`, `PROGRESS.md`, `requirements.txt`, `.gitignore`.

### 2026-12-23 - Privacy and code style
- Rewrote the 2 existing commits to use the GitHub no-reply address (`167108180+TalSalo@users.noreply.github.com`) instead of a personal email, and force-pushed. The address is set for this repo only (`git config user.email`).
- New project rule in `CLAUDE.md`: every line of code gets a detailed comment. Applied it to `.gitignore`.

### 2026-12-23 - Step 2 (in progress): source exploration
Findings from the Socrata API, using server-side counts only:
- Last 90 days: 988,986 requests. With the selected columns, 50,000 rows = 15 MB CSV and 70 s to download without a token, so roughly 300 MB and 23 min for 90 days.
- Neon free plan: 1 GB per project (raised from 0.5 GB in Oct 2026), 5 GB egress per month.
- The v3 API (`/api/v3/views/erm2-nwe9/query.json`) requires an app token. The v2 API works without one but is throttled.
- Incremental key: the system field `:updated_at`. The city updates data in daily batches of 10K-130K rows (new requests plus status changes).

Analysis questions are in `questions.md`. Decisions driven by them:
- "Problem Detail" (`descriptor`) is categorical, not free text: 898 values, 1,038 (Problem, Detail) pairs, never empty. It forms a hierarchy under "Problem" (`complaint_type`, 194 values). It becomes `dim_problems` with an added summary level: about 8 categories mapped from Problem in an editable dbt seed.
- Cleaning must fix inconsistent letter case (e.g. `HEAT/HOT WATER` 66,841 vs `Heat/Hot Water` 37,357).
- `descriptor_2` (Additional Details) is skipped: 49% empty and mostly repeats the detail.
- Question 5 needs `open_data_channel_type` (ONLINE, MOBILE, PHONE, UNKNOWN, OTHER), which becomes `dim_channels`.
- Question 4 (resolution time): 113,632 requests are not closed yet; 970 have a close date before the open date and will be flagged and excluded.
- Final source columns (16): `unique_key`, `created_date`, `closed_date`, `agency`, `agency_name`, `complaint_type`, `descriptor`, `status`, `open_data_channel_type`, `street_name`, `incident_address`, `incident_zip`, `city`, `borough`, `latitude`, `longitude`.

### 2026-12-23 - Step 2: extract and clean (Python)
Decision: use the Socrata **v2** API without an app token (slower, about 23 min for the first 90-day load, but no account needed).

Files:
- `requirements.txt`: pandas 3.1.2 and requests 2.34.2 (the latest versions; the old pins did not install on Python 3.13). Database libraries are added in step 5.
- `etl/extract.py`: downloads only the 16 columns, 50,000 rows per call, ordered by the system id `:id` so paging never skips or repeats rows. It yields one page at a time to keep memory low. Every raw column is typed as text.
- `etl/clean.py`: cleans one page.

Data-quality issues measured over all 90 days, and the rule for each:

| Issue | Size | Rule |
|---|---|---|
| Extra spaces inside text (`BAY   10 STREET`) | 45,315 rows | collapse repeated spaces, trim the ends (all text columns) |
| Mixed case (`avenue` / `AVENUE`, `HEAT/HOT WATER` / `Heat/Hot Water`) | 694 street groups, 7 city groups, 13 problem groups | uppercase street, address, city, borough, problem, problem detail |
| Invalid ZIP (`1704`, `n/a`) | 3 rows | set to empty |
| Close date before open date | 970 rows | 622 are rounding (`closed_date` is rounded down to the minute), so these are valid; 348 are real errors (mostly HPD and DOT) and are flagged in `closed_before_created` |
| Dates and coordinates stored as text | all rows | convert to date-times and floats |

- Title case was tested and rejected: it breaks acronyms (`ATM` -> `Atm`, `(DOB)` -> `(Dob)`) and apostrophes (`Marshal'S`).
- Bug found and fixed: a page where a column is empty in every row made pandas guess `float`, and the text cleaning crashed. Fixed at the root by creating raw pages with `dtype="str"`.

Tests (real API data):
- Paging: 1,200 rows came in as 500 + 500 + 200, with 1,200 unique keys.
- Cleaning on 5,000 rows: same row count, no extra spaces or lowercase left, all ZIPs 5 digits or empty, correct types.
- Flag on all 970 suspect rows: exactly the 348 real errors are flagged.

### 2026-12-23 - Step 3: star schema with dbt (local Docker Postgres)
Infrastructure:
- `docker-compose.yml`: Postgres **19** (latest; Neon supports it since 2026-11-19), with a named volume and a health check.
- This PC already runs native Postgres 14 and 15 services on ports 5432 and 5433. They answered first on `localhost:5432`, and our login failed there. Docker Postgres is therefore published on port **5434**.
- `.env` holds the local settings (git-ignored); `.env.example` is the committed template.
- `requirements.txt` adds psycopg 3.3.11, python-dotenv 1.2.4, dbt-core 1.12.8 and dbt-postgres 1.11.0. dbt v2 exists, but its docs say Postgres stays on v1, pinned.

Python load (`etl/load.py`, `etl/run.py`):
- `raw.service_requests`: 17 typed columns plus `loaded_at`, primary key `unique_key`.
- Each page is bulk-copied (`COPY`) into a temporary table, then upserted (`insert ... on conflict (unique_key) do update`). New requests are inserted; status changes overwrite the old values.
- Run: `python -m etl.run --days 7`. The dev sample is 65,254 rows (16 MB).

dbt project (`dbt/`):
- `profiles.yml` reads every connection value from environment variables. Locally: `dotenv run -- dbt build --project-dir dbt --profiles-dir dbt`.
- `macros/generate_schema_name.sql` gives plain schema names: `staging`, `marts`, `seeds`.
- `seeds/problem_categories.csv` maps the 181 problems to 12 categories. It was drafted with keyword rules and then corrected by hand: substring matches had put COOLING TOWER in Parking, NON-EMERGENCY POLICE MATTER in Sanitation and OUTDOOR DINING in Housing. OTHER was split into Parks & Trees, Health & Environment, Public Safety and Consumer & Business, which brought OTHER from 8.5% to 0.6% of requests.
- `models/staging/stg_service_requests.sql` (view): friendly names; `resolution_hours` (null if open or flagged, `greatest(0, ...)` for the minute rounding); integer `date_key` (YYYYMMDD); md5 surrogate keys (`dbt_utils.generate_surrogate_key`), computed once and shared by all marts.
- `models/marts/` (tables): `dim_agencies`, `dim_statuses`, `dim_channels`, `dim_problems` (seed join, unknown problems become OTHER), `dim_addresses`, `dim_locations`, `dim_date` (generate_series, no gaps), `fact_service_requests`.

Verification on the 7-day sample:
- `dbt build`: 10 of 10 OK.
- Every dimension key is unique; the fact has 65,754 rows and 65,754 unique request ids.
- 0 fact rows without a matching row in any of the 7 dimensions.
- 0 problems missing from the seed.
- Sizes: fact 18 MB, raw 16 MB, dims under 8 MB. Projected for 90 days: about 600 MB of Neon's 1 GB. The md5 text keys are the main cost; integer keys would roughly halve the fact table if space gets tight.

### 2026-12-23 - Step 4: dbt tests, hooks, ephemeral model
Assessment of what is needed:

| Feature | Decision | Use |
|---|---|---|
| Tests | Needed | Data tests, freshness, a unit test (below) |
| Pre-hook | Needed | Rolling 90-day retention, so Neon's free 1 GB is not filled in about 2 months (growth is about 7 MB/day) |
| Post-hook | One use | Run log, so Power BI can show "Data as of". Indexes and grants need no hooks (dbt has native configs). |
| Ephemeral | Not needed for performance | Added for demonstration as a reusable date spine (user's choice) |

Tests (51 nodes in `dbt build`, all passing):
- Source (`models/staging/_sources.yml`): `unique_key` unique and not null, `created_date` not null, and **freshness** on `loaded_at` (warn after 30 h, error after 54 h, i.e. one or two missed daily runs). Run: `dbt source freshness`.
- Seed (`seeds/_seeds.yml`): `problem` unique and not null; `problem_category` limited to the 12 categories.
- Marts (`models/marts/_marts.yml`): every dimension key unique and not null; all 7 fact foreign keys checked with `relationships`; status and channel accepted values (warn only, so a new value does not stop the pipeline); borough accepted values (fail); latitude and longitude inside NYC (`dbt_utils.accepted_range`); `resolution_hours >= 0`.
- Cross-check of the Python cleaning (`dbt_utils.expression_is_true` on the fact): a close time at least a minute before the open time must be flagged.
- Singular test `tests/assert_all_problems_categorized.sql`: warns when the city introduces a problem missing from the category CSV.
- **Unit test** `resolution_hours_rules` (`models/staging/_staging.yml`): 4 hand-made rows (open, normal 2.5 h, minute rounding, flagged) with exact expected results.

Tests proven to catch bad data (a fake row was inserted, then removed):
- An unknown problem gave WARN; an invalid borough gave FAIL.
- A close time a day before the open time, but not flagged, slipped through as 0 hours (`greatest(0, ...)`). This led to the cross-check test above, which then failed on it as intended.

Fixes found by the tests:
- The unit test showed that `resolution_hours` had 16 decimal places (Postgres numeric division). It is now rounded to 2 decimals as `numeric(10, 2)`.
- SQL `--` comments inside a Jinja `config(...)` call break compilation, so model-config comments are written above the call.

Hooks:
- **Pre-hook** on `stg_service_requests`: `delete from raw.service_requests where created_date < current_date - var('retention_days')`, with `retention_days: 90` set in `dbt_project.yml`. Verified: a fake request from 2026-01-01 was deleted and no other row was touched.
- **Post-hook** on `fact_service_requests`: creates `audit.dbt_runs` if missing and inserts the run id, build time, fact row count and `data_as_of` (newest request time). Verified: two builds gave two log rows.

Ephemeral:
- `models/intermediate/int_date_spine.sql` (folder materialized as `ephemeral`): one row per day between the first and last request. `dim_date` now selects from it.
- Verified: `dim_date` is unchanged (90 days, no gaps); no `int_date_spine` object exists in the database; the compiled SQL shows it inlined as `with __dbt__cte__int_date_spine as (...)`.
