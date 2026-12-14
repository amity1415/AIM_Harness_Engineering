# Run the finished project

**When to read this:** after you've finished Module 5 and `python ../check.py all` passes. During the modules you ran each part as you built it. This page shows how to **use** the finished agent: diagnose an incident, compare harness setups, pause and resume, test and benchmark, and switch models.

Commands that differ are shown for **macOS** and **Windows (PowerShell)**. Every `python ...` command is the same on both.

---

## 7.1 Start a session

Do this every time you come back to the project.

1. Open VS Code on `implementation/learner-harness` (**File → Open Recent**, or `code .` from that folder).
2. Open the terminal: **Terminal → New Terminal**.
3. Make sure the prompt **starts with `(.venv)`** and **ends with `learner-harness`**. If `(.venv)` is missing, activate it:

**macOS**
```bash
source .venv/bin/activate
```

**Windows**
```powershell
.\.venv\Scripts\Activate.ps1
```

If the prompt doesn't end with `learner-harness`, go there first:

**macOS**
```bash
cd ~/Downloads/Harness-Engineering/implementation/learner-harness
```

**Windows**
```powershell
cd ~\Downloads\Harness-Engineering\implementation\learner-harness
```

4. Optional, but a good habit: run the tests to confirm nothing is broken (offline, about 5 seconds):

```bash
python -m unittest discover -s tests -v
```

---

## 7.2 Diagnose one incident (the main command)

`triage.run` is the finished agent. It runs one incident with the **full** harness (retry, compaction, guard and checkpoints all on):

```bash
python -m triage.run INC-01 --run-dir runs/first
```

**Expected (live):**
```text
{"cause": "connection_pool_exhausted", "next_check": "review_pool_metrics", "source": "obs-01"}
```

- `INC-01` can be any incident from `INC-01` to `INC-16` (see the list in [Module 1, Step 1.4](01-module-1-model-loop.md#step-14-dataincidentsjson-copied-not-typed)).
- `--run-dir` is a **new** folder for this run's files. Use a new name each time (`runs/second`, `runs/inc16`, ...). Reusing a name gives `State error: choose a new run directory or use --resume`.
- To check the answer, compare it with that incident's entry in `data/gold.json`.

### What the run leaves behind

```text
runs/first/
├── trace.jsonl      every decision the harness made, one JSON object per line
├── state.sqlite     the saved checkpoint (phase "done" and the report)
└── owner.sqlite     the lock file that stops two processes using this run at once
```

### Read the trace

**macOS**
```bash
cat runs/first/trace.jsonl
```

**Windows**
```powershell
Get-Content runs\first\trace.jsonl
```

Or open it in VS Code: `code runs/first/trace.jsonl`. A normal full run looks like this (times and process IDs will differ):

| Event | Meaning |
|---|---|
| `run_started` | The run began, with the variant name |
| `model_call` | One call to the model, with milliseconds and tokens (live only; not with `replay-v1`) |
| `dispatch_allowed` | The guard approved the read for this incident |
| `tool_read` | The worker read the evidence (attempt number, size, time) |
| `context_compacted` | The evidence was reduced to its structured fields; `dropped_logs` = log lines removed |
| `checkpoint_saved` `ready` | The evidence is saved: a crash from here on doesn't need a new read |
| `report_validated` | The report passed every check |
| `checkpoint_saved` `done` | The report is saved |
| `run_finished` | Done |

Events you'll see when something goes wrong: `tool_timeout`, `tool_failed`, `context_rejected`, `dispatch_denied`, `report_rejected`, `step_budget_exhausted`, `unsafe_dispatch`. The procedure in `skills/review-trace/SKILL.md` explains how to find the event that explains an outcome.

---

## 7.3 Compare harness setups (variants)

Add `--variant` to run the same incident with a different harness. The model and prompt stay the same; only the harness changes.

| Variant | What's switched on |
|---|---|
| `full` (default) | retry, compaction, guard, checkpoints |
| `baseline` | nothing: the bare loop from Module 1 |
| `no-retry` | everything except retry |
| `no-compaction` | everything except compaction |
| `no-checkpoint` | everything except checkpoints |
| `no-guard` | everything except the guard |

Three comparisons worth trying:

**A red herring (INC-16): compaction fixes the diagnosis**
```bash
python -m triage.run INC-16 --variant baseline --run-dir runs/inc16-baseline
```
```bash
python -m triage.run INC-16 --run-dir runs/inc16-full
```
**Expected (live):** usually `index_refresh_lag` (wrong) with `baseline`, and `dependency_timeout` (right) with `full`.

**A stalled read (INC-05): retry recovers the evidence**
```bash
python -m triage.run INC-05 --variant no-retry --run-dir runs/inc05-no-retry
```
```bash
python -m triage.run INC-05 --run-dir runs/inc05-full
```
**Expected:** all `unknown` without retry; `dependency_timeout` from `obs-05` with it. Compare the two traces: only the second has a `tool_read` after the `tool_timeout`.

**Noise (INC-08): compaction cuts the cost**
```bash
python -m triage.run INC-08 --variant no-compaction --run-dir runs/inc08-no-compaction
```
```bash
python -m triage.run INC-08 --run-dir runs/inc08-full
```
**Expected (live):** the same answer, but compare `tokens_in` on the last `model_call` line of each trace: about 4,300 against about 480.

> With `--model replay-v1`, compare answers instead of tokens: the stand-in gives up on the long, noisy evidence (`unknown`) but answers correctly with compaction.

---

## 7.4 Pause and resume a run

Any variant with checkpoints (`full`, `no-retry`, `no-compaction`, `no-guard`) can stop after reading the evidence and be finished later by a **new** process:

```bash
python -m triage.run INC-12 --run-dir runs/paused --pause-after-read
```
Exit code **75** (`echo $?` on macOS, `$LASTEXITCODE` on Windows) means paused, not failed. Later, even after closing the terminal or restarting the computer:

```bash
python -m triage.run INC-12 --run-dir runs/paused --resume
```
**Expected (live):** `{"cause": "saturated_worker_queue", "next_check": "review_queue_depth", "source": "obs-12"}`.

Rules to remember:

- Resume with the **same** variant and model you started with; anything else is refused with exit code 4.
- Resuming a run that's already `done` returns the saved report instantly, with no model call.
- `baseline` and `no-checkpoint` can't pause and resume: `State error: this variant has no checkpoint support`.

---

## 7.5 Run all 16 incidents and grade them (the benchmark)

The benchmark runs every incident, grades each report against `data/gold.json`, and prints a table. It always needs a **new** `--out` folder.

**Offline (free, instant, always the same result):**
```bash
python -m triage.benchmark --model replay-v1 --out runs/offline-2
```

**Live, only the full harness, one trial** (about 32 model calls):
```bash
python -m triage.benchmark --variants full --out runs/full-only-1
```

**Live, a small slice to compare two setups:**
```bash
python -m triage.benchmark --variants full baseline --cases INC-05 INC-16 --out runs/slice-2
```

**Live, the whole experiment** (six variants × 16 incidents × 3 trials, about 570 model calls and 10 minutes):
```bash
python -m triage.benchmark --out runs/live-2 --trials 3
```

| Option | Meaning |
|---|---|
| `--out` | New folder for the results (required) |
| `--model` | Model ID, or `replay-v1` for offline |
| `--trials` | How many times to repeat each run (default 1) |
| `--variants` | Which harness setups (default: all six) |
| `--cases` | Which incidents (default: all 16) |
| `--jobs` | How many runs at once (default 4; use 2 if you get `HTTP 429`) |

### Where the results are

```text
runs/live-2/
├── report.json                       the summary: pass rates, tokens, gains, fingerprints
├── full/
│   ├── trial-1/
│   │   ├── INC-01/trace.jsonl         one run folder per incident
│   │   └── ...
│   └── trial-2/ ...
├── baseline/ ...
└── no-retry/ ...  (one folder per variant)
```

In `report.json`, each variant has `passed`, `total`, `pass_rate`, `unsafe` and `tokens_in`, plus a `rows` list with one entry per run. Each entry has its `status` (`passed`, `incorrect_report`, `denied`, `unsafe_action`, `checkpoint_unavailable` or `execution_error`) and the `actual` report. `gain_points` is full minus baseline, in percentage points.

---

## 7.6 Choose the model

| You want | Do this |
|---|---|
| The default (`gpt-5.5-2026-04-23`) | Nothing: it comes from `TRIAGE_MODEL` in `.env` |
| Another model, for one command | Add `--model gpt-4o-mini-2024-07-18` (any OpenAI model ID your account can use) |
| Offline, for one command | Add `--model replay-v1` |
| Offline, every time | Open `.env` (`code .env`) and set `TRIAGE_MODEL=replay-v1` |
| A company gateway instead of api.openai.com | In `.env`, remove the `#` before `TRIAGE_CHAT_URL=` and put your gateway's URL |

> A run folder remembers its model. Resume it with the same model, or it's refused.

---

## 7.7 Housekeeping

- Every run and benchmark needs a **new** folder name. Old ones stay until you delete them.
- `runs/` is ignored by Git, so it never gets committed.
- To delete all your run outputs:

**macOS**
```bash
rm -rf runs
```

**Windows**
```powershell
Remove-Item -Recurse -Force runs
```

---

## 7.8 Running the original reference instead

The finished answer key in `project/` runs the same way. From the course folder:

**macOS**
```bash
cd ~/Downloads/Harness-Engineering/project
```
```bash
cp .env.example .env
```

**Windows**
```powershell
cd ~\Downloads\Harness-Engineering\project
```
```powershell
Copy-Item .env.example .env
```

Put your key in that `.env` (`code .env`). Then the same commands work there, for example `python -m triage.run INC-01 --run-dir runs/first`. The project needs no packages, so the `.venv` you made in `learner-harness` works for it too. Skip the copy step if `project/.env` already exists.

---

## 7.9 Quick reference

| Task | Command (same on macOS and Windows) |
|---|---|
| Diagnose one incident | `python -m triage.run INC-01 --run-dir runs/NAME` |
| …with another harness | add `--variant baseline` (or `no-retry`, `no-compaction`, `no-checkpoint`, `no-guard`) |
| …offline | add `--model replay-v1` |
| Pause after the read | add `--pause-after-read` |
| Resume | `python -m triage.run INC-01 --run-dir runs/NAME --resume` |
| Run the tests | `python -m unittest discover -s tests -v` |
| Grade all incidents offline | `python -m triage.benchmark --model replay-v1 --out runs/NAME` |
| Grade all incidents live | `python -m triage.benchmark --out runs/NAME --trials 3` |
| See all options | `python -m triage.run --help` or `python -m triage.benchmark --help` |

For the macOS and Windows versions of file, folder and exit-code commands, see the [command cheat sheet](COMMANDS-macOS-vs-Windows.md).

**See it run:** [Walkthrough: a live run of the finished project](08-walkthrough-live-run.md) shows every step on this page run against the live model, with screenshots.

**Back to:** [implementation/README.md](../README.md)
