1. amount of service requests per agency 
2. amount of service requests per street, if at least 5
3. amount of service requests per street per borough, if at least 5
4. time of service request done, from open to close
5. amount of service requests by Open Data Channel Type
6. amount of requests by status

## Data needed per question

| # | Source columns | Star schema |
|---|---|---|
| 1 | `agency`, `agency_name` | `dim_agencies` |
| 2 | `street_name` | `dim_addresses` |
| 3 | `street_name`, `borough` | `dim_addresses` |
| 4 | `created_date`, `closed_date` | `fact_service_requests` (resolution time; excludes open requests and the ~1% with close before open) |
| 5 | `open_data_channel_type` | `dim_channels` |
| 6 | `status` | `dim_statuses` |
| all | `complaint_type`, `descriptor` | `dim_problems` (category > problem > problem detail) for slicing every question by problem |
