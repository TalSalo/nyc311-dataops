-- dim_addresses.sql - one row per distinct address (questions 2 and 3: requests per street, per street per borough).

-- Distinct addresses found in the requests (including one row for "no address", where all parts are null).
select distinct
    -- Surrogate key (md5 of all address parts), referenced by fact_service_requests.address_key.
    address_key,
    -- Full street address, for example 221 EAST 86 STREET.
    address,
    -- Street name, for example EAST 86 STREET.
    street_name,
    -- 5-digit ZIP code.
    zip_code,
    -- City or neighborhood, for example BROOKLYN or ASTORIA.
    city,
    -- Borough: BRONX, BROOKLYN, MANHATTAN, QUEENS, STATEN ISLAND or UNSPECIFIED.
    borough
-- Every request carries its address parts (some may be null).
from {{ ref('stg_service_requests') }}
