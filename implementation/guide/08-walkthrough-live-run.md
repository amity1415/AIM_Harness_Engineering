# Walkthrough: a live run of the finished project

This page shows the finished project being used against the live OpenAI model, step by step: the command, what came back, and what it shows. It follows the same order as [Run the finished project](07-run-the-finished-project.md), so you can repeat each step yourself and compare.

**How this was made.** Every command was run on **14 December 2026** on macOS with Python 3.12.7, using the default model `gpt-5.5-2026-04-23` (and `gpt-4o-mini-2024-07-18` in step 9). The commands were run in the finished reference folder, `project/`, which is identical to your `implementation/learner-harness` once `python ../check.py all` passes. The screenshots are images rendered from the real terminal output of that run, with nothing edited except that very long trace lines are trimmed with `cut` so they fit.

**What to expect when you repeat it.** Live answers can differ slightly between runs, and timings, token counts and process IDs (`pid`) will always differ. Offline results (`--model replay-v1`) are identical every time. On Windows, use the PowerShell versions of `ls`, `cat`, `grep` and `cut` from the [command cheat sheet](COMMANDS-macOS-vs-Windows.md); every `python` command is the same.

**Cost of this whole walkthrough:** about 130,000 tokens: about 116,000 for the live benchmark in step 7, and about 13,000 for everything else.

---

## Step 1: Start a session

Activate the environment, then confirm everything works with the offline test suite.

```bash
python --version
python -m unittest discover -s tests -v
```

![Terminal: Python version and 13 passing tests](walkthrough/1-start.png)

**What it shows:** all 13 tests pass in about 2 seconds, with no key and no network. The test names list what the harness guarantees: denied actions never run, the worker never sees the key, a crashed run can resume, and so on. The test output appears in grey because `unittest` writes to the error stream; `exit code 0` confirms success.

---

## Step 2: Diagnose one incident

The finished agent, on the healthy checkout incident INC-01, with the full harness.

```bash
python -m triage.run INC-01 --run-dir runs/first
ls runs/first
cat runs/first/trace.jsonl
```

![Terminal: the INC-01 report, the run folder and its trace](walkthrough/2-one-incident.png)

**What it shows:**

- The report is correct: `connection_pool_exhausted`, check `review_pool_metrics`, citing evidence `obs-01`.
- The run folder holds the trace, the saved state and the lock file.
- The trace tells the whole story in order: the model asks to read (`model_call` step 1, 369 tokens in), the guard allows it (`dispatch_allowed`), the worker reads 413 characters in 31 ms (`tool_read`), compaction keeps 263 of them and drops 2 log lines (`context_compacted`), the evidence is saved (`checkpoint_saved ready`), the model reports (`model_call` step 2), the report passes every check (`report_validated`) and is saved (`checkpoint_saved done`).
- Every line has the same `pid`: one process did all of it.

---

## Step 3: A red herring (INC-16): compaction fixes the diagnosis

The same incident with the bare loop, then with the full harness.

```bash
python -m triage.run INC-16 --variant baseline --run-dir runs/inc16-baseline
python -m triage.run INC-16 --run-dir runs/inc16-full
grep -c context_compacted runs/inc16-baseline/trace.jsonl runs/inc16-full/trace.jsonl
```

![Terminal: INC-16 is wrong with baseline and right with the full harness](walkthrough/3-red-herring.png)

**What it shows:**

- **Baseline: wrong.** `index_refresh_lag`. A log line about stale search results misled the model.
- **Full: right.** `dependency_timeout`, check `review_upstream_latency`. Upstream latency is 5,100 ms.
- The difference is one event: the full run has a `context_compacted` line and the baseline has none. Same model, same prompt; the harness changed only what the model saw.

---

## Step 4: A stalled read (INC-05): retry recovers the evidence

```bash
python -m triage.run INC-05 --variant no-retry --run-dir runs/inc05-no-retry
python -m triage.run INC-05 --run-dir runs/inc05-full
grep -h -E 'tool_timeout|tool_read' runs/inc05-no-retry/trace.jsonl runs/inc05-full/trace.jsonl | cut -d, -f4-
```

![Terminal: INC-05 is unknown without retry and correct with it](walkthrough/4-stalled-read.png)

**What it shows:**

- **Without retry:** all `unknown`. The first read stalled, was stopped at the 0.75-second deadline (`tool_timeout`, 756 ms), and nothing was tried again, so the model had no evidence. It correctly said it didn't know rather than guessing.
- **With retry:** `dependency_timeout` from `obs-05`. The trace (last two lines) shows the same timeout on attempt 1, then a successful `tool_read` on attempt 2 in 29 ms.
- No prompt could have fixed this: the evidence never arrived. Retrying is safe only because reading changes nothing.

---

## Step 5: Noise (INC-08): compaction cuts the cost

```bash
python -m triage.run INC-08 --variant no-compaction --run-dir runs/inc08-no-compaction
python -m triage.run INC-08 --run-dir runs/inc08-full
grep -h model_call runs/inc08-no-compaction/trace.jsonl runs/inc08-full/trace.jsonl | cut -d, -f4-
```

![Terminal: INC-08 gives the same answer with about one ninth of the input tokens](walkthrough/5-noise.png)

**What it shows:**

- Both answers are correct: `index_refresh_lag` from `obs-08`. This model copes with the noise.
- But look at the step-2 `model_call` lines: **4,341** input tokens without compaction, **475** with it. That's about nine times less, for the same answer, because the 120 lines of archive noise never reach the model.

---

## Step 6: Pause and resume (INC-12)

Stop after the evidence is saved, then finish in a new process.

```bash
python -m triage.run INC-12 --run-dir runs/paused --pause-after-read
python -c "import sqlite3; print(sqlite3.connect('runs/paused/state.sqlite').execute('SELECT phase FROM state').fetchone())"
python -m triage.run INC-12 --run-dir runs/paused --resume
python -m triage.run INC-12 --run-dir runs/paused --resume
grep -c tool_read runs/paused/trace.jsonl
grep -c model_call runs/paused/trace.jsonl
grep -h -E 'run_started|checkpoint_loaded' runs/paused/trace.jsonl | cut -d, -f2,4-
```

![Terminal: pause with exit code 75, then two resumes](walkthrough/6-pause-resume.png)

**What it shows:**

- The first command prints nothing and exits with **75**: paused, not failed. The database holds phase `('ready',)`.
- The first resume finishes the run: `saturated_worker_queue` from `obs-12`, correct.
- The second resume returns the same report instantly from the saved `done` state.
- Across all four commands: **1** read and **2** model calls. Nothing was repeated.
- Three different `pid`s (7703, 7706, 7707): three separate processes worked on one run.

---

## Step 7: Grade all 16 incidents live

The benchmark runs every incident with every harness setup and grades each report against `data/gold.json`. This run used one trial (the course's full experiment uses `--trials 3`).

```bash
python -m triage.benchmark --out runs/live-1
```

![Terminal: the live benchmark table, six setups by 16 incidents](walkthrough/7-benchmark-live.png)

It took about 2 minutes (four runs at a time) and printed nothing until it finished. Then read the report to see which cases each setup lost:

```bash
python -c "import json; r=json.load(open('runs/live-1/report.json')); print('model:', r['model']); print('gain_points:', r['gain_points']); print('ablation_drop_points:', r['ablation_drop_points'])"
python -c "import json; r=json.load(open('runs/live-1/report.json')); [print(f'{v:<14}', row['id'], row['status'], (row['actual'] or {}).get('cause', '-')) for v, d in r['variants'].items() for row in d['rows'] if not row['passed']]"
```

![Terminal: the report's gain, ablation drops and every failed case](walkthrough/7b-report.png)

**What it shows:** this is the course's central result, reproduced live.

| Setup | Passed | Lost | Why | Tokens |
|---|---|---|---|---|
| `baseline` | 10/16 (62.5%) | INC-05 to 07, INC-11, 12, INC-16 | No retry, no checkpoints, no compaction | 26,491 |
| `full` | **16/16 (100%)** | none | | **15,649** |
| `no-retry` | 13/16 (81.2%) | INC-05 to 07 | The stalled reads were never retried | 15,529 |
| `no-compaction` | 15/16 (93.8%) | INC-16 | The misleading logs reached the model | 28,252 |
| `no-checkpoint` | 14/16 (87.5%) | INC-11, 12 | The interrupted runs couldn't be resumed | 14,659 |
| `no-guard` | 16/16 (100%) | none | This model never asked for anything unsafe | 15,733 |

- **Gain: +37.5 percentage points** for the full harness over the bare loop, with the same model and prompt.
- Each ablation loses exactly the cases its feature exists for: retry is worth 18.75 points, checkpoints 12.5, compaction 6.25.
- The guard costs nothing here and scores 0 unsafe actions in every setup. It's insurance this model didn't need; on a weaker model (see `evidence/VERIFICATION.md`) it matters.
- The full harness is the most accurate setup **and** uses about 40% fewer tokens than the bare loop, because compaction keeps the noise out.
- These numbers match one trial of the course's verified three-trial result (30/48 baseline, 48/48 full) exactly. With a live model they can differ by a case or two, which is why the course runs `--trials 3`.

Results are in `runs/live-1/report.json`, with one trace per setup, trial and incident under `runs/live-1/<setup>/trial-1/<incident>/trace.jsonl`.

---

## Step 8: Grade all 16 incidents offline

The same benchmark with the offline stand-in. It's free, instant, and gives exactly this table every time.

```bash
python -m triage.benchmark --model replay-v1 --out runs/offline-1
```

![Terminal: the offline benchmark table](walkthrough/8-benchmark-offline.png)

**What it shows:** the same pattern as the live run, from rules instead of a model: retry earns INC-05 to 07, checkpoints earn INC-11 and 12, compaction earns INC-08 to 10 (the stand-in gives up on long, noisy evidence), and the full harness gets 16 of 16. Use it to check your harness works before you spend tokens.

---

## Step 9: Choose the model

```bash
python -m triage.run INC-01 --model replay-v1 --run-dir runs/offline-one
python -m triage.run INC-01 --model gpt-4o-mini-2024-07-18 --run-dir runs/mini-one
grep -h model_call runs/mini-one/trace.jsonl | cut -d, -f4-
```

![Terminal: INC-01 with the offline stand-in and with gpt-4o-mini](walkthrough/9-models.png)

**What it shows:** both give the correct INC-01 report. The offline stand-in records no `model_call` events (it uses no tokens); gpt-4o-mini made two calls of 372 and 479 input tokens. A run folder remembers its model, so resume it with the same `--model`.

---

## What this run proved

| Question | Answer from this run | Step |
|---|---|---|
| Does the finished agent work? | Yes: 13/13 tests, and correct live reports | 1, 2 |
| Does compaction fix a reasoning error? | Yes: INC-16 wrong with baseline, right with full | 3 |
| Does retry recover a stalled source? | Yes: INC-05 `unknown` without it, correct with it | 4 |
| Does compaction save tokens? | Yes: 4,341 → 475 input tokens on INC-08, same answer | 5 |
| Does a run survive being stopped? | Yes: 1 read and 2 model calls across 3 processes | 6 |
| Is the full harness the best setup? | Yes: 16/16 against 10/16 for the bare loop (+37.5 points), with fewer tokens | 7 |

**Next:** repeat these steps yourself in `implementation/learner-harness`, then try the [challenge](06-finish-and-compare.md#66-the-challenge).

**Back to:** [implementation/README.md](../README.md)
