select posting_id, skill from {{ ref('posting_skills') }} group by all having count(*) > 1
