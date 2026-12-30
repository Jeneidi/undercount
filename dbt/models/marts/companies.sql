select company, any_value(job_board) as job_board, count(*) as open_postings,
       count(distinct role_key) as distinct_titles, count(salary_min_usd) as postings_with_salary
from {{ ref('postings') }} group by company
