-- int_date_spine.sql - EPHEMERAL model: one row per calendar day from the first to the last request date.
-- Ephemeral means dbt never creates it in the database (no table, no view). Instead, wherever another model uses
-- ref('int_date_spine'), dbt pastes this SQL into that model as a CTE (a named sub-query) at compile time.
-- It is a reusable building block: today dim_date uses it; a future model (for example requests per day including
-- days with zero requests) could reuse it without repeating the logic.

-- First and last day that appear in the requests.
with bounds as (
    select
        -- Earliest request date.
        min(created_at)::date as first_day,
        -- Latest request date.
        max(created_at)::date as last_day
    -- Read the dates from staging.
    from {{ ref('stg_service_requests') }}
)

-- generate_series produces every timestamp from first_day to last_day, one day apart; ::date drops the time part.
select generate_series(first_day, last_day, interval '1 day')::date as day
-- Use the single row of bounds.
from bounds
