-- dim_statuses.sql - one row per request status (question 6: requests by status).

-- Distinct statuses found in the requests.
select distinct
    -- Surrogate key (md5 of the status), referenced by fact_service_requests.status_key.
    status_key,
    -- Status text, for example Closed, In Progress, Open.
    status
-- Every request carries its current status.
from {{ ref('stg_service_requests') }}
