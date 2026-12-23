-- dim_date.sql - one row per calendar day from the first to the last request date, for trends over time.

-- First and last day that appear in the requests.
with bounds as (
    select
        -- Earliest request date.
        min(created_at)::date as first_day,
        -- Latest request date.
        max(created_at)::date as last_day
    -- Read the dates from staging.
    from {{ ref('stg_service_requests') }}
),

-- One row per day between the bounds (no gaps, even on days without requests).
days as (
    -- generate_series produces every timestamp from first_day to last_day, one day apart; ::date drops the time.
    select generate_series(first_day, last_day, interval '1 day')::date as day
    -- Use the single row of bounds.
    from bounds
)

-- Calendar attributes of each day.
select
    -- Integer key in YYYYMMDD format, for example 20261223; referenced by fact_service_requests.date_key.
    to_char(day, 'YYYYMMDD')::int as date_key,
    -- The date itself; mark this column as the date table in Power BI.
    day as date,
    -- Year, for example 2026.
    extract(year from day)::int as year,
    -- Quarter of the year, 1 to 4.
    extract(quarter from day)::int as quarter,
    -- Month number, 1 to 12.
    extract(month from day)::int as month,
    -- Month name, for example December (FMMonth removes the padding spaces).
    to_char(day, 'FMMonth') as month_name,
    -- Year and month as text, for example 2026-12, handy for monthly charts.
    to_char(day, 'YYYY-MM') as year_month,
    -- ISO week number of the year, 1 to 53.
    extract(week from day)::int as week_of_year,
    -- Day of the month, 1 to 31.
    extract(day from day)::int as day_of_month,
    -- ISO day of the week: 1 = Monday ... 7 = Sunday.
    extract(isodow from day)::int as day_of_week,
    -- Day name, for example Monday.
    to_char(day, 'FMDay') as day_name,
    -- True on Saturday (6) and Sunday (7).
    extract(isodow from day) in (6, 7) as is_weekend
-- One row per day.
from days
