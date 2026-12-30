-- A skill is listed when its name appears anywhere in the posting text.
-- `hint` is a plain substring every match must contain: checking it first skips most of the slow pattern tests.
select p.posting_id, s.skill
from {{ ref('postings') }} p
join {{ ref('stg_postings') }} t
  on t.posting_id = p.posting_id and t.snapshot_at = (select max(snapshot_at) from {{ ref('stg_postings') }})
join {{ ref('skills') }} s on contains(t.body, coalesce(s.hint, '')) and regexp_matches(t.body, s.pattern)
