-- fact_service_requests.sql - the fact table: one row per service request, with keys to every dimension and the
-- measures used by the analysis questions.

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
