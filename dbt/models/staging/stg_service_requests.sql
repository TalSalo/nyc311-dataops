-- stg_service_requests.sql - one row per request: friendly column names, resolution time, and all surrogate keys.
-- The keys are computed here once, so every dimension and the fact use exactly the same key expression.

-- Model settings (comments cannot go inside config(...), which is Jinja code, so they are written here):
-- pre_hook is SQL that dbt runs right before building this view. It enforces the rolling retention window by
-- deleting raw requests opened more than var('retention_days') days ago (default 90, set in dbt_project.yml),
-- so the database stays inside Neon's free 1 GB. Requests re-sent by the API for older dates are removed again.
{{ config(
    pre_hook="delete from {{ source('raw', 'service_requests') }}
              where created_date < current_date - {{ var('retention_days') }}"
) }}

-- Read the raw table loaded by Python.
with source as (
    -- All columns of raw.service_requests.
    select * from {{ source('raw', 'service_requests') }}
),

-- Rename the source columns to the names used in the star schema.
renamed as (
    select
        -- The request id (natural key of the fact table).
        unique_key as request_id,
        -- When the request was opened.
        created_date as created_at,
        -- When the request was closed (null while open).
        closed_date as closed_at,
        -- Agency code, for example NYPD.
        agency as agency_code,
        -- Full agency name.
        agency_name,
        -- "Problem", for example NOISE - RESIDENTIAL.
        complaint_type as problem,
        -- "Problem Detail", for example LOUD MUSIC/PARTY.
        descriptor as problem_detail,
        -- Status, for example Closed.
        status,
        -- Submission channel, for example ONLINE.
        open_data_channel_type as channel,
        -- Street name.
        street_name,
        -- Full street address.
        incident_address as address,
        -- 5-digit ZIP code.
        incident_zip as zip_code,
        -- City or neighborhood.
        city,
        -- Borough.
        borough,
        -- Latitude in degrees.
        latitude,
        -- Longitude in degrees.
        longitude,
        -- True when the close time is at least a minute before the open time (bad source data).
        closed_before_created as is_closed_before_created
    -- From the raw CTE above.
    from source
)

-- Final select: all renamed columns plus derived columns and keys.
select
    -- Every renamed column.
    *,
    -- Hours from open to close (question 4). Null while open or when the dates are invalid; greatest(0, ...) turns
    -- the small negative values caused by closed_date being rounded down to the minute into 0.
    case
        -- Not closed yet, or flagged as bad data: no resolution time.
        when closed_at is null or is_closed_before_created then null
        -- Otherwise: seconds between the two times, divided by 3600 to get hours, never below 0, rounded to 2 decimals
        -- (Postgres would otherwise return 16 decimal places).
        else round(greatest(0, extract(epoch from closed_at - created_at) / 3600.0), 2)
    -- Fixed decimal type (up to 99,999,999.99 hours) that Power BI reads as a decimal number; name of the column.
    end::numeric(10, 2) as resolution_hours,
    -- Date key in the YYYYMMDD integer format, for example 20261223; joins to dim_date.
    to_char(created_at, 'YYYYMMDD')::int as date_key,
    -- Agency key: md5 hash of the agency code.
    {{ dbt_utils.generate_surrogate_key(['agency_code']) }} as agency_key,
    -- Status key: md5 hash of the status text.
    {{ dbt_utils.generate_surrogate_key(['status']) }} as status_key,
    -- Channel key: md5 hash of the channel text.
    {{ dbt_utils.generate_surrogate_key(['channel']) }} as channel_key,
    -- Problem key: md5 hash of the (problem, problem detail) pair, because 82 details appear under several problems.
    {{ dbt_utils.generate_surrogate_key(['problem', 'problem_detail']) }} as problem_key,
    -- Address key: md5 hash of all address parts (the same street name exists in several boroughs).
    {{ dbt_utils.generate_surrogate_key(['address', 'street_name', 'zip_code', 'city', 'borough']) }} as address_key,
    -- Location key: md5 hash of the coordinates.
    {{ dbt_utils.generate_surrogate_key(['latitude', 'longitude']) }} as location_key
-- From the renamed CTE.
from renamed
