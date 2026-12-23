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
| 2 | Extract with Python (Socrata API: needed columns, last 90 days, incremental) and clean the data with Python | Pending |
| 3 | Star schema with dbt: `fact_service_requests`, `dim_agencies`, `dim_statuses`, `dim_addresses` (street, zip, city, borough), `dim_locations` (latitude/longitude), `dim_date` | Pending |
| 4 | Add dbt pre-hooks, post-hooks, tests and ephemeral models where useful | Pending |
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
