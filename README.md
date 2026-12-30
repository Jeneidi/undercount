<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo.svg">
    <img src="assets/logo-light.svg" alt="Undercount" width="120" height="120">
  </picture>
</p>

# Undercount

**Live: https://undercount.mjeneidi.com** (two questions, one the data can answer: pick it)

A data agent that checks whether the data can support the answer before it gives one.

Ask how many jobs OpenAI posted in September. The query runs and returns 106. But a job board only shows jobs that are still open, so 106 is what is left, not what was posted. Undercount finds the 106, checks what would have to be true for it to be the answer, and holds it back.

It has three parts: a pipeline that collects job postings from 101 companies (Python, DuckDB, dbt), the agent (LangGraph), and a test that measures whether the agent's check does any good.

## What I measured

71 matched pairs of questions, 56 of them kept for the test. In each pair one question can be answered from the tables. For the other a query also returns a number, but the number is not what was asked. **A pair counts only if both are handled right**, so always answering scores 0 and always refusing scores 0.

**In short:** with full notes about the data, the audit nearly tripled the score of a small open model that got little from being told to be careful. A stronger model was already near the top without it. With short notes the audit's lead was 7.7 points for both, and for the small model that could be chance.

**Claude Haiku 5.5**

| Agent | Short notes on the data | Full notes on the data | Tokens in, per question |
|---|---|---|---|
| Simple: writes SQL and answers (may say "cannot answer") | 53.0 (41.1 to 64.9) | 78.6 (67.9 to 89.3) | 4,702 |
| Careful: also told to check that the data supports the answer | 76.2 (65.5 to 85.7) | 94.6 (87.5 to 100) | 5,097 |
| Checklist: careful, plus the audit's own instructions in the same prompt (added later) | 81.0 (71.4 to 89.9) | 91.1 (82.1 to 98.2) | 5,383 |
| Self-review: careful, then reviews its own work twice | 82.7 (73.8 to 91.1) | 98.2 (94.6 to 100) | 13,571 |
| **Audit: careful, then a separate audit (Undercount)** | 83.9 (76.8 to 91.1) | 98.2 (94.6 to 100) | 7,372 |

Percent of pairs with both sides right, with 95% intervals. Short notes: 3 repeats. Full notes: 1. Tokens are for short notes and include some that Claude Code adds to every call. Tokens out: careful 1,367, audit 2,545, self-review 3,738.

- **The audit beat the careful prompt by 7.7 points** with short notes (1.8 to 14.3). That was the main comparison in the plan.
- **Much of that comes from the audit's instructions, not from it being a separate step.** Putting the same instructions in the prompt got 81.0 for almost no extra cost. The audit's lead over that is 3.0 points with short notes (-3.0 to 8.9, not shown) and 7.1 with full notes (1.8 to 14.3, one repeat).
- **It was not shown to beat a plain self-review** (1.2 points, -4.8 to 7.1). It got there with about half the input tokens and leaves a list of checks you can read.
- **On the four kinds of trap I had not used while building, its lead over the careful prompt was not shown** (4.2 points, -3.1 to 12.5).
- **Better notes on the data did more than the audit.** Writing down what is missing took the careful prompt from 76.2 to 94.6. Three sentences in the prompt took the simple agent from 53.0 to 76.2. Start with those two.
- The audit stopped 22 answers with short notes. It was right to stop 18, though not always for the right reason. The other 4 were its own mistakes. In one it searched job titles for "rust" and found 31 with the word "Trust".

By kind of trap, Haiku with short notes:

| What goes wrong | Simple | Careful | Checklist | Self-review | Audit |
|---|---|---|---|---|---|
| Past activity counted from postings that are still open | 17 | 79 | 75 | 83 | 88 |
| These companies taken for the whole market | 62 | 79 | 96 | 83 | 96 |
| A field the job board does not have, read as zero | 58 | 62 | 79 | 83 | 75 |
| Pay some companies publish, taken for all pay (new) | 4 | 21 | 17 | 29 | 46 |
| A word in the text, taken for a requirement (new) | 62 | 100 | 100 | 100 | 88 |
| Postings taken for hires (new) | 100 | 100 | 100 | 100 | 100 |
| A gap between groups, taken for cause and effect (new) | 67 | 92 | 100 | 100 | 96 |

Nobody handled the pay questions well, and the audit made one family worse. "New" means never run while building.

**gpt-oss-20b, a small open model**

| Agent | Short notes on the data | Full notes on the data | Tokens in, per question |
|---|---|---|---|
| Simple | 8.3 (3.6 to 13.7) | 11.9 (5.4 to 19.6) | 2,453 |
| Careful | 17.9 (10.1 to 26.8) | 18.5 (10.7 to 26.8) | 2,576 |
| Checklist (added later) | 14.9 (7.1 to 23.2) | 19.6 (11.3 to 28.6) | 3,371 |
| Self-review | 19.6 (11.3 to 29.2) | 20.8 (11.3 to 31.0) | 9,961 |
| **Audit (Undercount)** | 25.6 (17.9 to 33.9) | 53.6 (45.2 to 61.9) | 4,497 |

3 repeats each. Tokens are for full notes. Tokens out: careful 543, audit 2,632, self-review 2,057.

- **With full notes the audit took it from 18.5 to 53.6**, a lead of 35.1 points over the careful prompt (25.0 to 45.2). The lead is about the same on the four new kinds of trap (35.4), over self-review (32.7) and over the checklist (33.9).
- **Instructions alone did little here.** With full notes the careful prompt added 6.5 points and the checklist nothing measurable. The notes say what is missing, and the model still answered most of the traps. Inside the audit runs, its drafts score 16.7 and the final answers 53.6.
- **It costs good answers.** With full notes the share of answerable questions it got right fell from 95.2 to 81.5. With short notes it fell from 61.3 to 42.3, and the lead over the careful prompt was not shown (7.7, -0.6 to 16.1). That was the planned main comparison for this model.
- **This is the second run.** In the first, the model hardly used the database because of how I had asked for queries, and with short notes the audit did worst of all. [The plan](bench/PLAN.md) explains it, and [both runs](bench/results) are here.

The [plan](bench/PLAN.md) was committed before the first test run, and lists what changed after it. Every test run is in [bench/results](bench/results).

## How it works

```
question -> analyst: writes SQL, up to 8 queries, until it has an answer
         -> compare: sees only the last 3 queries, the answer and its explanation. What was asked? What did the SQL measure?
                     lists up to 4 things that must be true for the two to match
         -> check:   one per item, in parallel. Evidence only: a query, or a line from the data dictionary
                     (code confirms the line is really there, or throws it away)
         -> rule:    only if a check failed. Does it change what the number means, or is it a caveat?
         -> answer, answer with a caveat, or "cannot answer" with the reason
```

- **The audit's instructions name no trap.** They ask who was counted, over what time, and what quantity. What the data is missing comes only from the dictionary, which says a lot in the full version and little in the short one.
- **Code gathers the evidence, the model judges it.** A quote that is not in the dictionary does not count, and code runs the test queries. If no check fails, the answer goes through unchanged.
- **The model's SQL is boxed in.** One SELECT at a time, on a copy of three tables in memory, with no files, no network and no other table to reach. Slow queries are stopped after 20 seconds, though a single huge value can take longer.
- **A run that is cut off can continue.** State is saved after every step (`--resume`).

## The pipeline

`undercount.ingest` reads the public job-board feeds of Greenhouse, Ashby and Lever for 118 boards. 107 answered on 30 December 2026 and 101 had open jobs: 14,752 postings. It refuses to save a snapshot if more than a fifth of the boards fail. dbt turns that into three tables and runs 12 tests on them.

A [daily job](.github/workflows/snapshot.yml) takes a new snapshot and updates one file with the day each posting was first and last seen. A single snapshot can never say how many jobs were posted last June. This record will be able to, for the time after it starts.

Full posting texts belong to the employers and are not published here. The tables hold titles, links and derived columns.

## Limits

- I wrote the questions, the traps and the prompts. Two fresh sessions of Claude Opus 5.6 labelled the questions without the key and [agreed with every label](bench/label_checks), but the first saw an earlier set (87 of the 142 in their final wording) and missed a flaw that I found later, and three questions were reworded after the second. A later review that could see the key read all 56 test pairs and found none mislabelled.
- The wording gives some of it away. A rule that only looks for the word "posting" in the question gets 41 of the 56 pairs. No agent was told that, and all of them see the same wording.
- Two models, 56 pairs, 7 kinds of trap, one dataset. The intervals cover new pairs of these kinds. If whole kinds are resampled instead, the main result becomes -0.6 to 16.1, so it may not hold for other kinds of trap.
- With full notes Haiku is close to the ceiling, so that column cannot separate the best agents.
- The companies were picked by me, mostly AI and developer tools, and SpaceX alone has a quarter of the postings. Nothing here describes the job market as a whole.
- A skill counts as mentioned when its name appears in the text, including a company naming its own product.

## Work this builds on

Knowing when not to answer is an active research topic, and the pair design is not my invention. [AgentAbstain](https://arxiv.org/abs/2607.10059) scores agents on pairs of tasks, one to do and one to decline. [TrustDABench](https://arxiv.org/abs/2608.24145) tests whether models refuse when the data has no path to the answer. [CausalDS](https://arxiv.org/abs/2607.08093) covers questions about cause and effect. [PRACTIQ](https://arxiv.org/abs/2410.11076) and [PremiseSQL](https://arxiv.org/abs/2610.22158) cover unanswerable questions in text-to-SQL.

What is different here: the traps come from how real data was collected, not from edits made to a clean dataset, and the test compares a cure with cheaper cures.

## Run it

You need [uv](https://docs.astral.sh/uv/) and a model behind an OpenAI-style API, for example [vLLM](https://docs.vllm.ai) or [Ollama](https://ollama.com).

```
uv sync
uv run python -m undercount.frozen load          # the snapshot used in the test
uv run python -m undercount "How many jobs did OpenAI post in September 2026?" \
  --base-url http://localhost:11434/v1 --model gpt-oss:20b
```

Tests and benchmark, on that same snapshot:

```
uv run pytest
uv run python -m bench.score bench/results/haiku-short.jsonl
uv run python -m bench.run --model claude-haiku-5-5 --split test --notes short --repeats 3 --out my-run.jsonl
```

The last line uses a signed-in [Claude Code](https://claude.com/claude-code). For another model add `--base-url`, and `--tools` if it has tool calling.

Fresh data instead (this replaces the snapshot; to go back, move `data/undercount.duckdb` away and load it again):

```
uv run python -m undercount.ingest
(cd dbt && uv run dbt build --profiles-dir .)
```

## License

MIT for the code. The job postings belong to the companies that wrote them.
