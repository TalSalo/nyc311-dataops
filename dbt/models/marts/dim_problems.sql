-- dim_problems.sql - one row per (Problem, Problem Detail) pair, with a summary category from the seed file.
-- Hierarchy for drill-down in Power BI: problem_category > problem > problem_detail.

-- Distinct (problem, problem detail) pairs found in the requests.
with problems as (
    -- One row per pair.
    select distinct
        -- Surrogate key (md5 of problem + problem detail).
        problem_key,
        -- Problem, for example NOISE - RESIDENTIAL.
        problem,
        -- Problem Detail, for example LOUD MUSIC/PARTY.
        problem_detail
    -- Every request carries both values.
    from {{ ref('stg_service_requests') }}
)

-- Attach the summary category to each pair.
select
    -- Surrogate key, referenced by fact_service_requests.problem_key.
    problems.problem_key,
    -- Category from the seed; a problem not listed in the seed (a new one from the city) falls back to OTHER.
    coalesce(categories.problem_category, 'OTHER') as problem_category,
    -- Problem.
    problems.problem,
    -- Problem Detail.
    problems.problem_detail
-- Start from all pairs, so none is lost.
from problems
-- Left join: keep pairs even when the problem is missing from the seed.
left join {{ ref('problem_categories') }} as categories
    -- Match on the problem name (both uppercased).
    on problems.problem = categories.problem
