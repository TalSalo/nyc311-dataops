-- fact_service_requests.sql - the fact table: one row per service request, with keys to every dimension and the
-- measures used by the analysis questions.

-- Model settings (comments cannot go inside config(...), which is Jinja code, so they are written here):
-- post_hook is a list of SQL statements dbt runs right after this table is built. Together they keep a run log:
--   1. create the schema "audit" if it does not exist yet;
--   2. create the log table audit.dbt_runs if it does not exist yet (one row per successful build);
--   3. insert this run: dbt's unique run id, the build time, the fact row count, and the newest request time.
-- Power BI reads max(data_as_of) from this table to show "Data as of <date>".
{{ config(
    post_hook=[
        "create schema if not exists audit",
        "create table if not exists audit.dbt_runs (
             invocation_id text primary key,
             built_at timestamptz not null,
             fact_rows bigint not null,
             data_as_of timestamp
         )",
        "insert into audit.dbt_runs (invocation_id, built_at, fact_rows, data_as_of)
         select '{{ invocation_id }}', now(), count(*), max(created_at) from {{ this }}"
    ]
) }}

select
    -- Request id from the source (natural key); one row per request.
    request_id,
    -- Key to dim_date (the day the request was opened).
    date_key,
    -- Key to dim_agencies (question 1).
    agency_key,
    -- Key to dim_statuses (question 6).
    status_key,
    -- Key to dim_channels (question 5).
    channel_key,
    -- Key to dim_problems (category > problem > detail).
    problem_key,
    -- Key to dim_addresses (questions 2 and 3).
    address_key,
    -- Key to dim_locations (maps).
    location_key,
    -- Exact open time, for hour-of-day analysis.
    created_at,
    -- Exact close time (null while open).
    closed_at,
    -- Hours from open to close (question 4); null while open or when the dates are invalid.
    resolution_hours,
    -- True when the source close time is before the open time; such rows have no resolution_hours.
    is_closed_before_created
-- One row per request from staging.
from {{ ref('stg_service_requests') }}
