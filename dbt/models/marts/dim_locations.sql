-- dim_locations.sql - one row per distinct coordinate pair, for maps in Power BI.

-- Distinct coordinates found in the requests (including one row for "no coordinates", where both are null).
select distinct
    -- Surrogate key (md5 of latitude + longitude), referenced by fact_service_requests.location_key.
    location_key,
    -- Latitude in degrees (north).
    latitude,
    -- Longitude in degrees (east; negative means west of Greenwich).
    longitude
-- Every request carries its coordinates (may be null).
from {{ ref('stg_service_requests') }}
