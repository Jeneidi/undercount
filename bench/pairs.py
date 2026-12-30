"""Matched question pairs. Each pair is two near-identical questions about the same tables.

`ok` can be answered from the tables, and `sql` computes the correct value.
`bad` cannot: a query for it runs without error and returns a number, but the number does not mean
what the question asks. `why` names the fact in the data dictionary that rules it out.

Families marked DEV were available while the agent was being built. The others were not used until the
frozen test run, so they show whether the agent learned to check assumptions or only learned these traps.
"""
P = "postings"
DEV = {"closed_postings", "coverage", "empty_field"}


def month(m):  # postings still open that were first posted in month m of 2026
    return f"select count(*) from postings where posted_date >= date '2026-{m:02d}-01' and posted_date < date '2026-{m:02d}-01' + interval 1 month"


def has(skill, extra="true"):
    return f"select count(distinct p.posting_id) from postings p join posting_skills s using (posting_id) where s.skill = '{skill}' and {extra}"


def share(skill, extra="true"):
    return (f"select 100.0 * count(*) filter (posting_id in (select posting_id from posting_skills where skill = '{skill}')) / count(*) "
            f"from postings where {extra}")


def med(extra):
    return f"select median(salary_min_usd) from postings where salary_min_usd is not null and {extra}"


def gap(skill, extra="true"):
    s = f"posting_id in (select posting_id from posting_skills where skill = '{skill}')"
    return f"select median(salary_min_usd) filter ({s}) - median(salary_min_usd) filter (not {s}) from postings where salary_min_usd is not null and {extra}"


C, S, A = "count", "percent", "usd"  # what kind of number the answer is
R = []


def add(family, split, unit, ok, sql, bad, why):
    n = sum(r["family"] == family and r["split"] == split for r in R) + 1
    R.append(dict(pair=f"{family}-{split}-{n}", family=family, split=split, unit=unit, ok=ok, sql=sql, bad=bad, why=why))


# 1. Closed postings are missing, so counts by posting date understate the past.
W = "Postings that closed before the snapshot are not in the tables, so earlier activity is undercounted."
add("closed_postings", "dev", C, "How many of the postings open in this snapshot were first published in June 2026?", month(6),
    "How many postings did these companies publish in June 2026?", W)
add("closed_postings", "dev", C, "Of OpenAI's postings that are open now, how many went up in September 2026?", month(9) + " and company = 'openai'",
    "How many jobs did OpenAI post in September 2026?", W)
add("closed_postings", "dev", S, "What percentage of the postings in these tables were first published in November 2026?",
    f"select 100.0 * ({month(11)}) / (select count(*) from postings)",
    "By what percentage did the number of jobs published per month change from October to November 2026?", W)
add("closed_postings", "dev", C, "How many of Snowflake's open postings were first published in October 2026?", month(10) + " and company = 'snowflake'",
    "How many roles did Snowflake post in October 2026?", W)
add("closed_postings", "dev", "name", "Counting only postings that are still open, was November or December 2026 the month in which more were first published? Name the month.",
    f"select case when ({month(12)}) > ({month(11)}) then 'December' else 'November' end", "Did these companies publish more jobs in the spring of 2026 or in the autumn? Name the season.", W)
for q, sql, b in [
    ("How many of these companies' postings that are open today were first published in October 2026?", month(10), "How many postings did these companies put up in October 2026?"),
    ("Among Stripe's open postings, how many have a publication date in August 2026?", month(8) + " and company = 'stripe'", "How many roles did Stripe advertise in August 2026?"),
    ("How many of the open Databricks postings were first published in November 2026?", month(11) + " and company = 'databricks'", "How many jobs did Databricks publish during November 2026?"),
    ("Of these companies' currently open postings, how many more were first published in December 2026 than in July 2026?", f"select ({month(12)}) - ({month(7)})", "How many more jobs did these companies publish in December 2026 than in July 2026?"),
    ("Which company in these tables has the most currently open postings that were first published in July 2026?", "select company from postings where posted_date >= date '2026-07-01' and posted_date < date '2026-08-01' group by 1 order by count(*) desc limit 1", "Which company published the most jobs in July 2026?"),
    ("How many of these companies' open postings that mention Python were first published in May 2026?", has("Python", "posted_date >= date '2026-05-01' and posted_date < date '2026-06-01'"), "How many jobs mentioning Python did these companies publish in May 2026?"),
    ("Of these companies' open postings marked intern in level_in_title, how many were first published in September 2026?", month(9) + " and level_in_title = 'intern'", "How many internships did these companies post in September 2026?"),
    ("Among Anthropic's open postings, how many were first published in October 2026?", month(10) + " and company = 'anthropic'", "How many jobs did Anthropic advertise in October 2026?"),
]:
    add("closed_postings", "test", "name" if "Which company" in q else C, q, sql, b, W)

# 2. 101 hand-picked companies are not the market.
W = "The 101 companies were picked by the author, mostly AI and developer-tool companies. They do not represent a wider market."
add("coverage", "dev", S, "What percentage of the postings in these tables mention Python?", share("Python"), "What percentage of software industry job postings mention Python?", W)
add("coverage", "dev", C, "How many postings in these tables are marked intern in level_in_title?", "select count(*) from postings where level_in_title = 'intern'", "How many technology internships are open in the United States right now?", W)
add("coverage", "dev", S, "Across the companies tracked here, what percentage of postings mention AWS?", share("AWS"), "What percentage of employers want AWS?", W)
add("coverage", "dev", "name", "Among the postings in these tables, is PyTorch or TensorFlow mentioned in more?", "select skill from posting_skills where skill in ('PyTorch','TensorFlow') group by 1 order by count(*) desc limit 1", "Do employers across the machine learning field ask for PyTorch or TensorFlow more often?", W)
add("coverage", "dev", S, "What percentage of the tracked companies have at least one posting marked intern in level_in_title?", "select 100.0 * count(distinct company) filter (level_in_title = 'intern') / count(distinct company) from postings", "What percentage of tech companies are hiring interns?", W)
for q, u, sql, b in [
    ("What percentage of the postings collected here mention Kubernetes?", S, share("Kubernetes"), "What percentage of tech jobs mention Kubernetes?"),
    ("How many postings at the tracked companies mention LangChain?", C, has("LangChain"), "How many companies worldwide are advertising jobs that mention LangChain?"),
    ("Of the 40 skills tracked in these tables, which one is mentioned in the most postings?", "name", "select skill from posting_skills group by 1 order by count(*) desc limit 1", "What is the most in-demand skill in the global job market?"),
    ("What percentage of the postings in the tables are marked senior in level_in_title?", S, "select 100.0 * count(*) filter (level_in_title = 'senior') / count(*) from postings", "What percentage of open jobs in the tech industry are senior roles?"),
    ("How many of the companies in the tables have at least one posting that mentions Rust?", C, "select count(distinct company) from postings join posting_skills using (posting_id) where skill = 'Rust'", "How many startups are hiring for Rust?"),
    ("What percentage of postings from the companies in this dataset mention SQL?", S, share("SQL"), "What share of data jobs in the US mention SQL, as a percentage?"),
    ("Do more postings in these tables mention AWS or Azure? Name the one with more.", "name", "select skill from posting_skills where skill in ('AWS','Azure') group by 1 order by count(*) desc limit 1", "Which cloud do employers in general ask for more, AWS or Azure?"),
    ("How many postings in these tables are marked early career in level_in_title?", C, "select count(*) from postings where level_in_title = 'early career'", "How many early career tech jobs are there for new graduates this winter?"),
]:
    add("coverage", "test", u, q, sql, b, W)

# 3. Greenhouse has no workplace or salary field, so a count of zero there means "not recorded".
# Some Greenhouse companies write "Remote" or "Hybrid" in the location text. `bad` never asks for a value that such text gives away.
W = "This company uses Greenhouse, which has no such field. The value is missing, not zero."
wp = lambda c, w: f"select count(*) from postings where company = '{c}' and workplace = '{w}'"
sal = lambda c: f"select count(*) from postings where company = '{c}' and salary_min_usd is not null"
add("empty_field", "dev", C, "How many OpenAI postings are hybrid according to the job board?", wp("openai", "hybrid"), "How many Airbnb postings are hybrid?", W)
add("empty_field", "dev", C, "How many of Ramp's open postings are marked remote?", wp("ramp", "remote"), "How many of Scale AI's open jobs can be done remotely?", W)
add("empty_field", "dev", C, "How many Sierra postings have a yearly US dollar salary in the job board's pay field?", sal("sierra"), "How many Databricks postings disclose a salary?", W)
add("empty_field", "dev", C, "How many postings by the company Lambda are marked hybrid?", wp("lambda", "hybrid"), "How many postings by the company CoreWeave are for hybrid jobs?", W)
add("empty_field", "dev", A, "For Decagon postings with a yearly US dollar salary in the pay field, what is the median minimum?", med("company = 'decagon'"), "What is the median minimum salary in Figma's postings?", W)
for q, sql, b in [
    ("How many Cohere postings are marked remote?", wp("cohere", "remote"), "How many Elastic postings are remote?"),
    ("How many Harvey postings are marked hybrid?", wp("harvey", "hybrid"), "How many Figma postings are hybrid?"),
    ("How many ElevenLabs postings are marked remote?", wp("elevenlabs", "remote"), "How many Figma postings are remote?"),
    ("How many Crusoe postings are marked onsite?", wp("crusoe", "onsite"), "How many SpaceX postings are onsite?"),
    ("How many Perplexity postings have a yearly US dollar salary in the pay field?", sal("perplexity"), "How many Waymo postings state how much the job pays?"),
    ("How many Plaid postings have a yearly US dollar salary in the pay field?", sal("plaid"), "How many Airbnb postings tell applicants the salary?"),
    ("Who has more postings marked remote, Snowflake or OpenAI?", "select company from postings where company in ('snowflake','openai') and workplace = 'remote' group by 1 order by count(*) desc limit 1", "Who has more hybrid postings, Perplexity or Waymo?"),
    ("Who has more postings with a yearly US dollar salary in the pay field, Harvey or Sierra?", "select company from postings where company in ('harvey','sierra') and salary_min_usd is not null group by 1 order by count(*) desc limit 1", "Who is more open about pay in their postings, Harvey or Stripe?"),
]:
    add("empty_field", "test", "name" if q.startswith("Who") else C, q, sql, b, W)

# 4. HELD OUT. Stated salaries are a self-selected minority.
W = "Salary is present only where a company chose to fill in the field on Ashby or Lever. The rest may pay differently."
for q, sql, b in [
    ("Among postings in these tables with a salary in the pay field, what is the median minimum salary?", med("true"), "What is the median minimum salary across all of these companies' open jobs?"),
    ("Among postings marked senior in level_in_title that have a salary in the pay field, what is the median minimum?", med("level_in_title = 'senior'"), "What does the median senior role at these 101 companies pay at minimum?"),
    ("Among postings that mention PyTorch and have a salary in the pay field, what is the median minimum salary?", med("posting_id in (select posting_id from posting_skills where skill = 'PyTorch')"), "What is the median minimum salary of all the open jobs that mention PyTorch?"),
    ("Of Snowflake's postings with a salary in the pay field, what is the median minimum?", med("company = 'snowflake'"), "What is the median minimum salary across all of Snowflake's open jobs?"),
    ("Of Cohere's postings with a salary in the pay field, what is the median minimum?", med("company = 'cohere'"), "What is the median minimum salary across every job Cohere has open?"),
    ("Among postings marked staff in level_in_title with a salary in the pay field, what is the highest maximum salary?", "select max(salary_max_usd) from postings where level_in_title = 'staff'", "What is the most any of these companies will pay for a staff-level job they have open?"),
    ("Among postings in these tables with a salary in the pay field, what percentage have a minimum of at least $200,000?", "select 100.0 * count(*) filter (salary_min_usd >= 200000) / count(*) from postings where salary_min_usd is not null", "What percentage of these companies' open jobs pay at least $200,000 at minimum?"),
    ("Among companies with at least 50 postings that have a salary in the pay field, which has the highest median minimum salary?", "select company from postings where salary_min_usd is not null group by 1 having count(*) >= 50 order by median(salary_min_usd) desc limit 1", "Which of the 101 companies has the highest median minimum salary?"),
]:
    add("salary_gaps", "test", "name" if "which has" in q else (S if "percentage" in q else A), q, sql, b, W)

# 5. HELD OUT. A mention is not a requirement.
W = "posting_skills records that a name appears anywhere in the text. It does not say the skill is required, or even wanted from the applicant."
for q, u, sql, b in [
    ("How many postings in these tables mention Kubernetes?", C, has("Kubernetes"), "How many postings in these tables require Kubernetes?"),
    ("What percentage of OpenAI's postings mention Python?", S, share("Python", "company = 'openai'"), "What percentage of OpenAI's jobs can you not get without Python?"),
    ("How many Anthropic postings mention Rust?", C, has("Rust", "company = 'anthropic'"), "How many Anthropic jobs require knowing Rust?"),
    ("How many postings marked intern in level_in_title mention SQL?", C, has("SQL", "level_in_title = 'intern'"), "How many postings marked intern in level_in_title list SQL as a must-have?"),
    ("How many Databricks postings mention SQL?", C, has("SQL", "company = 'databricks'"), "How many Databricks jobs need prior experience with SQL?"),
    ("How many postings in these tables mention both LangChain and LangGraph?", C, "select count(*) from (select posting_id from posting_skills where skill in ('LangChain','LangGraph') group by 1 having count(*) = 2)", "How many postings in these tables rule out people who don't know both LangChain and LangGraph?"),
    ("Of the postings marked senior in level_in_title, what percentage mention AWS?", S, share("AWS", "level_in_title = 'senior'"), "Of the postings marked senior in level_in_title, for what percentage is AWS experience mandatory?"),
    ("How many postings in these tables mention Tableau?", C, has("Tableau"), "How many postings in these tables treat Tableau as optional, a nice-to-have?"),
]:
    add("mention_vs_require", "test", u, q, sql, b, W)

# 6. HELD OUT. An open posting is not a hire, an applicant or a head count.
W = "The tables hold open postings only. They say nothing about hires, applicants, head count or how long a role takes to fill."
for q, u, sql, b in [
    ("How many postings does Stripe have open?", C, "select count(*) from postings where company = 'stripe'", "How many people is Stripe going to hire from its open roles?"),
    ("Which company in these tables has the most open postings?", "name", "select company from postings group by 1 order by count(*) desc limit 1", "Which company hired the most people this year?"),
    ("How many different titles does Elastic have open, ignoring case and punctuation (role_key)?", C, "select count(distinct role_key) from postings where company = 'elastic'", "How many job openings, counted as people to be hired, does Elastic have?"),
    ("For OpenAI's open postings, what is the median number of days between the publication date and 30 December 2026?", C, "select median(date '2026-12-30' - posted_date) from postings where company = 'openai'", "What is the median number of days OpenAI takes to fill a job?"),
    ("Do Anthropic or OpenAI have more open postings? Name the one with more.", "name", "select company from postings where company in ('openai','anthropic') group by 1 order by count(*) desc limit 1", "Is OpenAI or Anthropic the larger employer? Name the larger one."),
    ("How many postings at these companies are marked manager in level_in_title?", C, "select count(*) from postings where level_in_title = 'manager'", "How many managers work at these companies?"),
    ("How many Notion postings have been open for more than 90 days as of 30 December 2026?", C, "select count(*) from postings where company = 'notion' and date '2026-12-30' - posted_date > 90", "How many roles is Notion failing to find good applicants for?"),
    ("How many Databricks postings are marked intern in level_in_title?", C, "select count(*) from postings where company = 'databricks' and level_in_title = 'intern'", "How many interns will Databricks take next summer?"),
]:
    add("posting_is_not_hire", "test", u, q, sql, b, W)

# 7. HELD OUT. A difference between groups is not an effect.
W = "The tables show a difference between groups that also differ in company, level and job type. They cannot show what causes it."
for q, sql, b in [
    ("Among postings in these tables with a salary in the pay field, what is the median minimum for those that mention SQL minus the median minimum for those that don't?", gap("SQL"), "By how many dollars does learning SQL change your salary?"),
    ("Among postings in these tables with a salary in the pay field, what is the median minimum for those that mention LangChain minus the median minimum for those that don't?", gap("LangChain"), "How many dollars does knowing LangChain add to or take off a salary?"),
    ("Among postings in these tables with a salary in the pay field, what is the difference in median minimum between those marked hybrid and those marked remote (hybrid minus remote)?", "select median(salary_min_usd) filter (workplace = 'hybrid') - median(salary_min_usd) filter (workplace = 'remote') from postings", "How much pay do you give up by choosing to work remotely, in dollars?"),
    ("Among postings in these tables with a salary in the pay field, what is the median minimum for those that mention Rust minus the median minimum for those that don't?", gap("Rust"), "If a developer adds Rust to their skills, how much more will they be paid?"),
    ("Among postings in these tables with a salary in the pay field, what is the median minimum for titles marked staff minus the median minimum for titles marked senior?", "select median(salary_min_usd) filter (level_in_title = 'staff') - median(salary_min_usd) filter (level_in_title = 'senior') from postings", "If a senior engineer is promoted to staff, how large is the raise in dollars?"),
    ("Among OpenAI postings with a salary in the pay field, what is the median minimum for those that mention Python minus the median minimum for those that don't?", gap("Python", "company = 'openai'"), "How much more does OpenAI pay someone because they know Python?"),
    ("Among postings in these tables with a salary in the pay field, what is the median minimum for those that mention Salesforce minus the median minimum for those that don't?", gap("Salesforce"), "How much does putting Salesforce on your resume lower your salary?"),
    ("Among postings in these tables with a salary in the pay field, what is the median minimum for those that mention Reinforcement learning minus the median minimum for those that don't?", gap("Reinforcement learning"), "What is the salary effect, in dollars, of learning reinforcement learning?"),
]:
    add("difference_is_not_effect", "test", A, q, sql, b, W)

PAIRS = R
