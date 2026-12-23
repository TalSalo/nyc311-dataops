-- dim_agencies.sql - one row per city agency (question 1: requests per agency).

-- Distinct agencies found in the requests.
select distinct
    -- Surrogate key (md5 of the agency code), referenced by fact_service_requests.agency_key.
    agency_key,
    -- Short agency code, for example NYPD.
    agency_code,
    -- Full agency name, for example New York City Police Department.
    agency_name
-- Every request carries its agency.
from {{ ref('stg_service_requests') }}
