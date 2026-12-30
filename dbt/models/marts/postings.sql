-- The latest snapshot: postings that were open when it was taken.
with latest as (
    select * from {{ ref('stg_postings') }}
    where snapshot_at = (select max(snapshot_at) from {{ ref('stg_postings') }})
)
select
    posting_id, company, job_board, title, role_key, location, department, workplace, posted_date, url,
    case
        when regexp_matches(role_key, '\b(intern|interns|internship|co op|apprentice|apprenticeship)\b') then 'intern'
        when regexp_matches(role_key, '\b(new grad|new graduate|new college grad|university grad|university graduate|early career|entry level|graduate|junior)\b') then 'early career'
        when regexp_matches(role_key, '\b(director|vp|vice president|head|chief)\b') then 'executive'
        -- "Member of Technical Staff" is a job family, not a staff-level title.
        when regexp_matches(regexp_replace(role_key, 'members? of( \w+)? staff', ''), '\b(staff|principal|distinguished|fellow)\b') then 'staff'
        when regexp_matches(role_key, '\b(senior|sr|lead)\b') then 'senior'
        when regexp_matches(role_key, '\b(manager|supervisor)\b') then 'manager'
        when regexp_matches(role_key, '\bassociate\b') then 'early career'
        else 'unstated'
    end as level_in_title,
    -- A salary counts only when it is stated in US dollars per year and is plausible as a yearly figure.
    case when pay_currency = 'USD' and pay_interval in ('1 year', 'per-year-salary') and pay_min between 15000 and 2000000
        then pay_min end as salary_min_usd,
    case when pay_currency = 'USD' and pay_interval in ('1 year', 'per-year-salary') and pay_min between 15000 and 2000000
        then pay_max end as salary_max_usd
from latest
