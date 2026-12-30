select * from {{ ref('postings') }} where posted_date > current_date + 1 or salary_max_usd < salary_min_usd
