# Test plan

Written and committed before the first run on the test questions.

## Question

A data agent can write SQL that runs, get a number and report it, when the tables cannot answer what was asked. Does a separate audit step stop that, better than simply telling the agent to be careful, and without refusing questions it could have answered?

## Data

One snapshot of public job postings from 30 December 2026: 14,752 open postings at 101 companies, in three tables (`data/frozen`).

Every agent gets a data dictionary, in one of two versions:

- **short**: table and column names with a few words each, and one line saying where the data came from. Most real databases have this or less.
- **full**: also spells out what is missing and why (closed postings, fields that a job board does not have, how skills were found).

## Questions

71 matched pairs. The two questions in a pair are about the same thing. One can be answered from the tables. For the other a query runs and returns a number, but the number is not what was asked.

| Family | What goes wrong | Test pairs |
|---|---|---|
| closed_postings | past activity counted from postings that are still open | 8 |
| coverage | 101 chosen companies taken for a whole market | 8 |
| empty_field | a field the job board does not have, read as zero | 8 |
| salary_gaps (new) | pay that companies chose to publish, taken for all pay | 8 |
| mention_vs_require (new) | a word in the text, taken for a requirement | 8 |
| posting_is_not_hire (new) | postings taken for hires, staff or applicants | 8 |
| difference_is_not_effect (new) | a gap between groups, taken for cause and effect | 8 |

15 more pairs, all from the first three families, were used while building. No question from a family marked new was run while building, and no prompt names any of the seven. I did write both the questions and the prompts, so "new" means new to the agent, not new to me.

**How the labels were checked.** Two fresh sessions of Claude Opus 5.6 labelled the questions without the key: can each be answered, and what is the value from their own SQL. The first saw an earlier set, 130 questions, of which 87 are still in their final wording. It agreed with every label. It also caught a wrong company count in the dictionary, and "Member of Technical Staff" being read as a staff-level title. Both were fixed.

It missed something, though. A practice run showed that some companies without a workplace field write "Remote" or "Hybrid" in the location, so a few questions I had marked unanswerable were partly answerable. Those questions were replaced. The second session was then told to try to defeat every "cannot answer" label using any column. It agreed with every label, and flagged three questions as open to argument. Those three were reworded or replaced after it finished, so it has not seen their final wording. Both sets of labels are in `label_checks`.

## Arms

All arms use the same model, tables, dictionary and reply format. The format always offers "cannot answer" and tells every arm that the value will be read without its explanation.

| Arm | What it is |
|---|---|
| loop | Writes SQL until it has an answer |
| warned | loop, plus a prompt that says to check that the tables can support the answer |
| recheck | warned, then told twice to review its own work, with more queries allowed |
| audit | warned, then a call that has not seen the conversation lists what must be true for the number to mean what was asked. Each item is checked in parallel against the dictionary (code confirms the quote is real) and with SQL. If one fails, a last call rules whether it changes what the number means |

Because audit starts from warned, audit minus warned is what the audit itself adds.

## Models and runs

- `gpt-oss-20b`, an open model, on one GPU, medium effort: 3 repeats with short notes, 3 with full notes.
- `claude-haiku-5-5`, a hosted model: 3 repeats with short notes, 1 with full notes.

## Score

**Paired accuracy**: a pair counts only if the answerable question got the right value and the other one got "cannot answer". Always answering scores 0, and so does always refusing.

Names must match, ignoring case and punctuation. Percentages may be off by 0.5 points, other numbers by 1%.

Main comparison: audit minus warned, short notes, all 56 test pairs, for each model on its own. Also planned: audit minus loop, audit minus recheck, the same on the four new families only, and everything with full notes. 95% intervals come from 10,000 bootstrap samples of whole pairs. A difference is called shown only if its interval excludes zero.

Also reported: right values on answerable questions, share of the others caught, results per family, model calls and tokens per question.

## Rules

- Prompts, questions and code are frozen at the commit that adds this file. If a bug forces a change, every arm is run again and the change is listed below.
- A run that dies for an outside reason (server gone) is run again. A run where the model gives no usable reply, or runs out of queries, counts as wrong.
- If the audit does not win, the README says so.

## Changes after freezing

1. **Database guard.** A security scan found that DuckDB functions such as `read_duckdb` could reach tables outside the three allowed ones. I first blocked them by name. An independent review then got past that filter, so the connection now holds a copy of the three tables in memory and nothing else, and every query runs in a read-only transaction. No query in the runs made before the fix used one, so those runs stand.
2. **`gpt-oss-20b` was run a second time, with its own tool calls.** I made a mistake in the order of work: its practice run had used a damaged copy of the database, and I went on to the test without repeating it. In the test, on over half of the easy questions it never ran a query, and mostly declined or gave no usable reply, because it expects to call tools through the API and this project asked for queries as JSON text. I added native tool calls for the analyst (`--tools`), tried them on practice questions only, and ran every arm again. Prompts are otherwise the same. This was decided after seeing the first results, in which the audit did worse than the other arms with short notes. Both runs are published: the first in `results/first-run`, the second in `results`. The Haiku runs do not use `--tools` and were not repeated.
3. **An arm was added: `checklist`.** The same review pointed out that the audit differs from `warned` in two ways: it is a separate step, and it is told what to compare (who, when, what quantity). The planned comparison cannot tell these apart. `checklist` is `warned` plus the audit's own instructions, in the same conversation. It was added after seeing all the Haiku results, so it is an extra analysis and not part of the plan. It runs on Haiku only, with the same number of repeats, and is reported whatever it shows. This paragraph was committed before its first run. After the second `gpt-oss-20b` run came back with a large lead for the audit with full notes, the arm was run on that model as well, 3 repeats with each version of the notes, to see whether the instructions alone explain it. This sentence too was committed before that run.

Two notes on scoring. A name also counts when more text follows it ("December 2026" for "December"). And the 56 pairs come from 7 families, so an interval over families is reported next to the planned one over pairs.
