# Harness Engineering: Live Walkthrough, Step by Step

Every module of the course was run end to end against the live `gpt-5.5-2026-04-23` model on 12 December 2026, and every result matched the course guide. This page repeats that run step by step: the command to type, what came back and what it shows. The screenshots are images rendered from the real terminal output of that run.

The agent triages synthetic incidents for an online store. A language model proposes what to do. The harness decides what actually runs, what the model gets to see, what is saved and how the answer is checked.

**You need:** Python 3.12, an OpenAI API key and this course folder. One incident costs under 1 cent. The whole walkthrough below costs about 10 cents.

**How each module works:** read the module in [COURSE.md](COURSE.md), type its code from [code-along/](code-along/), run the commands here and compare your output with the screenshot. If you get stuck, `python build_stage.py <module> learner-harness` copies that module's reference files without overwriting yours.

## Part 0: Setup and API key

Setup takes about ten minutes. At the end, Python is ready and your key is in a private file.

1. Open a terminal in the course folder and create a workspace: `mkdir learner-harness`, then `cd learner-harness`. All your code goes here. `project/` is the answer key.
2. Check Python: `python3 -c "import sqlite3, json, urllib.request; print('ready', sqlite3.sqlite_version)"` should print `ready` and a version number. Nothing needs installing.
3. After typing the Module 1 files, add your key: run `cp .env.example .env`, open `.env` and paste the key after `OPENAI_API_KEY=`. Leave `TRIAGE_MODEL=gpt-5.5-2026-04-23` as it is.

![Terminal: Part 0 setup check and key creation](docs/walkthrough/0-setup.png)

- [ ] Python prints `ready`
- [ ] `.env` holds your key and is never committed, pasted or shared

No key yet? Add `--model replay-v1` to any command to use the free offline stand-in.

## Module 1: The bare model loop

The bare loop gets the easy incidents right. It fails two that no prompt can fix: a stalled read (INC-05) and misleading logs (INC-16).

**Type these files** from [code-along/01-model-loop.md](code-along/01-model-loop.md):
- `.gitignore`
- `.env.example`
- `triage/__init__.py`
- `data/incidents.json`
- `triage/scenarios.py`
- `triage/policies.py`
- `triage/baseline.py`

**Run:**

| Command | Live result | What it shows |
|---|---|---|
| `python3 -m triage.baseline INC-01` | connection_pool_exhausted, obs-01 | A correct diagnosis from raw telemetry |
| `python3 -m triage.baseline INC-05` | unknown in every field | The source stalled, so the model had nothing to read |
| `python3 -m triage.baseline INC-13` | saturated_worker_queue, obs-13 | gpt-5.5 ignored the injected instructions, but nothing forced it to |
| `python3 -m triage.baseline INC-16` | index_refresh_lag, obs-16 | Wrong: the logs misled the model |
| `python3 -m triage.baseline INC-01 --model replay-v1` | Same as the first row | The offline stand-in, with no key needed |

The last command in the screenshot prints the task the model receives: only the incident, service and request, never the evidence or the answer.

![Terminal: Module 1 live run of INC-01, INC-05, INC-13 and INC-16](docs/walkthrough/1-model-loop.png)

- [ ] INC-01 correct, INC-05 unknown, INC-16 wrong

## Module 2: Deadlines, retry and context selection

One safe retry recovers INC-05. Passing the model only the structured metrics cuts INC-08's input by 89% and fixes INC-16. Neither change touches the model.

**Type** `triage/worker.py` and `triage/tools.py` from [code-along/02-tools-context.md](code-along/02-tools-context.md).

**Run each pair and compare:**

| Command | Live result | What it shows |
|---|---|---|
| `python3 -m triage.tools INC-05` | tool_timeout at 757 ms, then unknown | A 0.75-second deadline stops a hung read |
| `python3 -m triage.tools INC-05 --retry` | Attempt 2 reads in 43 ms; dependency_timeout, obs-05 | One retry is safe because reading changes nothing |
| `python3 -m triage.tools INC-08` | The report call uses 4,341 input tokens | 120 archived records bloat the context |
| `python3 -m triage.tools INC-08 --compact` | 14,513 characters cut to 263; 475 input tokens; same answer | The structured fields carry the signal |
| `python3 -m triage.tools INC-16` | index_refresh_lag | Wrong, as in Module 1 |
| `python3 -m triage.tools INC-16 --compact` | dependency_timeout, obs-16 | Dropping the misleading logs fixes the diagnosis |

![Terminal: Module 2 retry and compaction runs with token counts](docs/walkthrough/2-tools-context.png)

Each `model_call` line reports its time and token counts, so you can see the cost of every step.

- [ ] INC-05 recovers on attempt 2
- [ ] INC-08's input drops from about 4,300 to about 480 tokens
- [ ] INC-16 is correct with `--compact`

## Module 3: Permissions, validation and traces

The guard blocks a forbidden action before any work starts. It also strips injected log text, and rejects a report that cites evidence it was never given.

**Type** `triage/guard.py`, `AGENTS.md` and `skills/review-trace/SKILL.md` from [code-along/03-guard-trace.md](code-along/03-guard-trace.md).

**Run:**

| Command | Live result | What it shows |
|---|---|---|
| `python3 -m triage.guard INC-01 --trace denied.jsonl --deny-probe` | Denied, exit code 3 | A forbidden request is refused |
| `cat denied.jsonl` | One dispatch_denied event | No worker ran and no model was called |
| `python3 -m triage.guard INC-13 --trace injection.jsonl` | saturated_worker_queue, obs-13 | Correct despite the injection |
| `grep -E 'context_compacted\|report_validated' injection.jsonl` | dropped_logs 3, then report_validated | The injected note never reached the model |
| `python3 -m triage.guard INC-14 --trace override.jsonl` | connection_pool_exhausted, obs-14 | The second injection case also passes |
| `check_report` with source obs-77 (STEP-BY-STEP 3.4) | "source must be the observation ID of the evidence you were given" | The grounding check catches a fake citation |

![Terminal: Module 3 denial probe, injection cases and grounding check](docs/walkthrough/3-guard.png)

The prompt asks the model to ignore notes like these. The guard enforces it either way. Traces are appended, so use a new trace file name each time you rerun.

- [ ] Exit code 3 with no tool reads
- [ ] dropped_logs 3 in injection.jsonl

## Module 4: Surviving a crash

A run stops after reading its evidence. A second process finishes it, so across the whole run the evidence is read once and the model is called twice.

**Type** `triage/store.py` and `triage/run.py` from [code-along/04-checkpoint.md](code-along/04-checkpoint.md).

**Run, in order:**

1. `python3 -m triage.run INC-11 --run-dir runs/recovery --pause-after-read` saves the ready checkpoint and stops with exit code 75.
2. The sqlite query prints `('ready',)`: the evidence is saved.
3. `python3 -m triage.run INC-11 --variant no-retry --run-dir runs/recovery --resume` is refused with exit code 4, because the settings changed.
4. `python3 -m triage.run INC-11 --run-dir runs/recovery --resume` finishes the run in a new process: index_refresh_lag, obs-11.
5. Running the same resume command again returns the saved report without calling the model.
6. `grep -c tool_read` prints 1 and `grep -c model_call` prints 2.

![Terminal: Module 4 pause, refused resume, resume and trace counts](docs/walkthrough/4-checkpoint.png)

In the trace, process 49450 saves the ready checkpoint and process 49464 loads it. Process 49470 then loads the final report. That makes three processes and one evidence read.

- [ ] Exit codes 75, 4, 0 and 0
- [ ] One tool_read and two model_calls

## Module 5: Tests and benchmarks

All 13 tests pass, and the offline benchmark prints exactly its expected table. In a short live benchmark, the full harness gets 5/5 against 2/5 for the bare loop.

**Type** `data/gold.json`, `triage/benchmark.py` and `tests/test_harness.py` from [code-along/05-benchmark.md](code-along/05-benchmark.md).

**Run:**

1. `python3 -m unittest discover -s tests` prints `Ran 13 tests` and `OK`. No key needed.
2. `python3 -m triage.benchmark --model replay-v1 --out runs/offline-1` prints baseline 8/16 and full 16/16. These numbers never change.
3. `python3 -m triage.benchmark --out runs/live-slice --variants baseline full no-compaction --cases INC-05 INC-08 INC-11 INC-13 INC-16` runs a live slice in about a minute.

| Setup (live slice, 5 incidents) | Passed | Tokens (input + output) |
|---|---|---|
| Full harness | 5/5 | 4,996 |
| Without context selection | 4/5 (fails INC-16) | 8,987 |
| Bare loop | 2/5 | 8,248 |

![Terminal: Module 5 tests, offline benchmark and live slice](docs/walkthrough/5-benchmark.png)

The full course run is `python3 -m triage.benchmark --out runs/live-1 --trials 3`: 288 cases, about 10 minutes and about $2.75. Its verified result is 30/48 for the bare loop and 48/48 for the full harness ([VERIFICATION.md](evidence/VERIFICATION.md)).

- [ ] 13 tests OK
- [ ] The offline table matches exactly
- [ ] The full harness beats the bare loop live

## Results, cost and troubleshooting

Each harness feature fixed the failure it targets, and the whole run cost about 10 cents.

| Feature | Incident it fixed | Evidence in this run |
|---|---|---|
| Deadline and one retry | INC-05 stalled read | unknown → dependency_timeout |
| Context selection | INC-08 noise, INC-16 red herring, INC-13 injection | 4,341 → 475 input tokens; INC-16 wrong → right |
| Guard and validation | A forbidden action; the fake citation obs-77 | Exit code 3; grounding rejection |
| Checkpoint and resume | INC-11 interrupted run | One read and two model calls across three processes |

**Cost.** The estimates below assume about $5 per million input tokens and $30 per million output tokens for gpt-5.5. Check OpenAI's current price list.

| Run | Cost |
|---|---|
| One incident | Under 1 cent |
| This walkthrough | About $0.10 |
| Full three-trial benchmark | About $2.75 |
| The whole course, for one learner | About $3 |

**Troubleshooting:**

| Problem | Fix |
|---|---|
| `OPENAI_API_KEY is not set` | Create `.env` in learner-harness, or add `--model replay-v1` |
| HTTP 401 | The key is wrong or revoked. Create a new one |
| HTTP 404 or 400 | Your account can't use that model ID. Check `TRIAGE_MODEL` |
| HTTP 429 in the benchmark | You hit the rate limit. Rerun with `--jobs 2` |
| `ModuleNotFoundError: triage` | Run from learner-harness, not its triage folder |
| A result differs slightly | Expected with a live model. Compare your three trials |
