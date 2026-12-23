-- dim_channels.sql - one row per submission channel (question 5: requests by Open Data Channel Type).

-- Distinct channels found in the requests.
select distinct
    -- Surrogate key (md5 of the channel), referenced by fact_service_requests.channel_key.
    channel_key,
    -- Channel text: ONLINE, MOBILE, PHONE, UNKNOWN or OTHER.
    channel
-- Every request carries the channel it came in through.
from {{ ref('stg_service_requests') }}
