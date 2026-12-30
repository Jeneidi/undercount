# Tables

Open job postings at 101 companies, read from their public job boards on 30 December 2026.

**postings** `posting_id`, `company`, `job_board` (`greenhouse`, `ashby` or `lever`), `title`, `role_key` (title in lower case, no punctuation), `location`, `department`, `workplace` (`remote`, `hybrid` or `onsite`), `posted_date` (day first published), `level_in_title` (`intern`, `early career`, `senior`, `staff`, `manager`, `executive` or `unstated`), `salary_min_usd`, `salary_max_usd` (yearly, from the job board's pay field), `url`

**posting_skills** `posting_id`, `skill` (one of 40 names, found in the posting text)

**companies** `company`, `job_board`, `open_postings`, `distinct_titles`, `postings_with_salary`
