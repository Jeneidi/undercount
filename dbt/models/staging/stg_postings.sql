-- One row per posting per snapshot. Types fixed, nothing dropped.
select
    source || ':' || board || ':' || posting_id                          as posting_id,
    board                                                                as company,
    source                                                               as job_board,
    trim(title)                                                          as title,
    trim(regexp_replace(lower(title), '[^a-z0-9+#]+', ' ', 'g'))         as role_key,
    nullif(trim(location), '')                                           as location,
    nullif(trim(department), '')                                         as department,
    nullif(lower(workplace), '')                                         as workplace,
    posted_at::timestamptz::date                                         as posted_date,
    snapshot_at::timestamptz                                             as snapshot_at,
    url,
    pay_currency,
    lower(pay_interval)                                                  as pay_interval,
    pay_min,
    pay_max,
    lower(description)                                                   as body
from {{ source('raw', 'snapshots') }}
