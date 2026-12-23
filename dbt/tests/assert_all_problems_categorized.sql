-- assert_all_problems_categorized.sql - singular test: lists problems that appear in the data but are missing from
-- seeds/problem_categories.csv. They still work (dim_problems shows them as OTHER), so this only warns; the warning
-- tells us to add the new problem to the CSV with the right category.

-- Test settings: warn, do not fail the build.
{{ config(severity='warn') }}

-- Every distinct problem in the requests ...
select distinct requests.problem
-- ... read from staging ...
from {{ ref('stg_service_requests') }} as requests
-- ... matched against the seed by name ...
left join {{ ref('problem_categories') }} as categories
    -- Same uppercased problem name.
    on requests.problem = categories.problem
-- ... keeping only those without a match (each returned row counts as one warning).
where categories.problem is null
