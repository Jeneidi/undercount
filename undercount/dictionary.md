# Data dictionary

Snapshot taken 30 December 2026.

**How it was collected.** One program read the public job-board pages of 101 companies on that day and stored every posting that was open. The author picked the companies: mostly AI, developer-tool and other venture-backed technology companies, plus a few larger ones. Postings that had closed before that day are not on the boards and are not in the tables.

**postings** (one row per open posting)
- `posting_id` unique id
- `company` short name of the job board, for example `openai`
- `job_board` the software the company uses: `greenhouse`, `ashby` or `lever`
- `title`, `role_key` the title, and the same title in lower case without punctuation. A role open in several cities is usually several rows with one `role_key`
- `location`, `department` free text as the company wrote it. Some companies put a word like Remote or Hybrid in the location, most do not
- `workplace` `remote`, `hybrid` or `onsite`, copied from the job board's own field. Ashby and Lever have this field. Greenhouse does not, so it is null for every Greenhouse company
- `posted_date` the day the company first published the posting
- `level_in_title` read from words in the title: `intern`, `early career`, `senior`, `staff`, `manager`, `executive`, or `unstated`
- `salary_min_usd`, `salary_max_usd` yearly pay range in US dollars, copied from the job board's own pay field. Many companies leave it empty. Greenhouse has no such field, so it is null for every Greenhouse company, including those that write pay in the description
- `url`

**posting_skills** (one row per posting and skill)
- `posting_id`
- `skill` one of 40 tool and technique names. A skill is listed when its name appears anywhere in the posting text, including where a company names its own product

**companies** (one row per company)
- `company`, `job_board`, `open_postings`, `distinct_titles`, `postings_with_salary`
