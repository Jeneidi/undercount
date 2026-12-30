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

**Claude Haiku 5.5**

| Agent | Short notes on the data | Full notes on the data | Tokens in, per question |
|---|---|---|---|
| Writes SQL and answers | 53.0 (41.1 to 64.9) | 78.6 (67.9 to 89.3) | 4,702 |
| Told to check that the data supports the answer | 76.2 (65.5 to 85.7) | 94.6 (87.5 to 100) | 5,097 |
| Same, then reviews its own work twice | 82.7 (73.8 to 91.1) | 98.2 (94.6 to 100) | 13,571 |
| **Same, then the audit (Undercount)** | 83.9 (76.8 to 91.1) | 98.2 (94.6 to 100) | 7,372 |

Percent of pairs with both sides right, with 95% intervals. Short notes: 3 repeats. Full notes: 1. Tokens are for short notes.

- **The audit beat the careful prompt by 7.7 points** with short notes (1.8 to 14.3). That was the main comparison in the plan.
- **It was not shown to beat a plain self-review** (1.2 points, -4.8 to 7.1). It got there with about half the input tokens and leaves a list of checks you can read.
- **On the four kinds of trap I had not used while building, its lead over the careful prompt was not shown** (4.2 points, -3.1 to 12.5).
- **Better notes on the data did more than the audit.** Writing down what is missing took the careful prompt from 76.2 to 94.6. One sentence in the prompt took the simple agent from 53.0 to 76.2. If you do two things, do those.
- The audit stepped in 22 times with short notes. It was right 18 times. The other 4 times it misread the SQL and held back a correct answer.

@@GPTOSS@@

The [plan](bench/PLAN.md) was committed before the first test run, and lists what changed after it. Every run is in [bench/results](bench/results).

## How it works

```
question -> analyst: writes SQL, up to 8 queries, until it has an answer
         -> compare: has not seen the conversation. What was asked? What did the SQL measure?
                     lists up to 4 things that must be true for the two to match
         -> check:   one per item, in parallel. Evidence only: a query, or a line from the data dictionary
                     (code confirms the line is really there, or throws it away)
         -> rule:    only if a check failed. Does it change what the number means, or is it a caveat?
         -> answer, answer with a caveat, or "cannot answer" with the reason
```

- **The audit knows nothing about the traps.** No prompt mentions closed postings, missing fields or any other kind of trap in the test.
- **Agents propose, code decides.** A quote that is not in the dictionary does not count as evidence. If no check fails, the answer goes through.
- **The model's SQL is boxed in.** One SELECT at a time, read only, three tables, no files, no network, a time limit.
- **A run that is cut off can continue.** State is saved after every step (`--resume`).

## The pipeline

`undercount.ingest` reads the public job-board feeds of Greenhouse, Ashby and Lever for 118 boards. 107 answered on 30 December 2026 and 101 had open jobs: 14,752 postings. It refuses to save a snapshot if more than a fifth of the boards fail. dbt turns that into three tables and runs 12 tests on them.

A [daily job](.github/workflows/snapshot.yml) takes a new snapshot and updates one file with the day each posting was first and last seen. A single snapshot can never say how many jobs were posted last June. This record will be able to, for the time after it starts.

Full posting texts belong to the employers and are not published here. The tables hold titles, links and derived columns.

## Limits

- I wrote the questions, the traps and the prompts. Two fresh sessions of Claude Opus 5.6 labelled the questions without the key and agreed with every label, but the first one missed a flaw that I found later. The [plan](bench/PLAN.md) tells that story.
- 56 pairs about one dataset. It says nothing yet about other data.
- With full notes Haiku is close to the ceiling, so that column cannot separate the last two agents.
- The companies were picked by me, mostly AI and developer tools. Nothing here describes the job market as a whole.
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

Fresh data instead:

```
uv run python -m undercount.ingest
cd dbt && uv run dbt build --profiles-dir .
```

Tests and benchmark:

```
uv run pytest
uv run python -m bench.score bench/results/haiku-short.jsonl
uv run python -m bench.run --model claude-haiku-5-5 --split test --notes short --repeats 3 --out my-run.jsonl
```

The last line uses a signed-in [Claude Code](https://claude.com/claude-code). For another model add `--base-url`, and `--tools` if it has tool calling.

## License

MIT for the code. The job postings belong to the companies that wrote them.
