# Build the Incident Triage Harness From Scratch

Use the [code-along chapters](README.md) for complete listings and a walkthrough of every function. This guide gives the same build as a shorter setup and verification checklist.

Each module adds files to the same learner directory. Its exit check uses only the modules completed so far. Start from an empty folder and keep it throughout the course.

## Prerequisites and setup

Use Python 3.12 on macOS, Linux or Windows, a text editor and an OpenAI API key. The project uses only Python's standard library, including SQLite and urllib, so there is nothing to install. Open a terminal at the extracted Harness-Engineering folder, where build_stage.py appears.

| Task | macOS or Linux | Windows PowerShell |
|---|---|---|
| Create environment | python3 -m venv .venv | py -3.12 -m venv .venv |
| Activate | source .venv/bin/activate | .\.venv\Scripts\Activate.ps1 |
| Confirm Python | python --version | python --version |

Run this check after activation.

    python -c "import sqlite3, json, urllib.request; print('ready', sqlite3.sqlite_version)"

**Your API key.** In Module 1 you copy .env.example to .env in learner-harness and put your key after OPENAI_API_KEY=. Never paste the key into code, a chat, a commit or a trace. .gitignore already excludes .env, and the worker process never receives it. If you share a key by accident, revoke it in the OpenAI dashboard and create a new one.

**Model and cost.** TRIAGE_MODEL pins gpt-5.5-2026-04-23, a dated snapshot, so the model can't change under your experiment. A single incident makes two model calls of a few seconds each and uses about 1,000 tokens. The full benchmark with three trials makes about 570 calls and uses about 350,000 tokens; check current prices on the OpenAI pricing page. Every command accepts --model replay-v1, a deterministic rule-based stand-in that needs no key, for working offline.

For each module, create the listed files by typing the code from the chapter, or use build_stage.py to copy the exact listings. The helper refuses to overwrite a file you have changed.

## Module 1. Model boundary and first report

**Starting point** — An empty learner-harness directory.  
**Deliverable** — A bare loop in which a live model asks for evidence, reads raw telemetry and returns a report.

1. Create triage and data directories inside learner-harness, and an empty or docstring-only triage/__init__.py. Copy the [incident fixture](project/data/incidents.json) byte for byte. It defines sixteen incidents and six fault classes.
2. Add [.gitignore](project/.gitignore) and [.env.example](project/.env.example). Copy .env.example to .env and add your key.
3. Implement [scenarios.py](project/triage/scenarios.py): fixture loading, task_for without evidence, evidence_for with the stall and the noise archive, and envelope_source.
4. Implement [policies.py](project/triage/policies.py): the prompt and strict schema, ChatPolicy with retries and token accounting, ReplayPolicy and make_policy.
5. Implement [baseline.py](project/triage/baseline.py): propose, check the one allowed read, read directly, propose again.
6. To copy the exact Module 1 listings instead, run from the pack root:

       python build_stage.py 1 learner-harness

7. Run the checks from learner-harness:

       python -m triage.baseline INC-01
       python -m triage.baseline INC-05
       python -m triage.baseline INC-16

   INC-01 returns obs-01, connection_pool_exhausted and review_pool_metrics. INC-05 returns unknown because the source stalled. INC-16 usually returns index_refresh_lag, which is wrong: the misleading logs win. If you see "OPENAI_API_KEY is not set", check that .env sits in learner-harness.

## Module 2. Tool execution and context selection

**Starting point** — The model loop works but has no deadline and sees everything the source returns.  
**Deliverable** — A fixed worker, bounded retry and a structured evidence selector.

1. Implement [worker.py](project/triage/worker.py). Accept case ID and attempt, print the observation, and sleep past the deadline on an injected stall.
2. Implement read_evidence in [tools.py](project/triage/tools.py): the absolute Python executable, a fixed module path, a 0.75-second deadline, closed stdin, an allowlisted environment without the API key, and one retry after a timeout when enabled.
3. Implement compact_evidence: parse the first line, require the five envelope keys and numeric metrics, keep source, service, window and metrics, drop the logs, and enforce the 512-character budget.
4. Copy the Module 2 listings if needed:

       python build_stage.py 2 learner-harness

5. Run from learner-harness:

       python -m triage.tools INC-05 --retry
       python -m triage.tools INC-08
       python -m triage.tools INC-08 --compact
       python -m triage.tools INC-16 --compact

   With retry, look for tool_timeout at attempt 1 and tool_read at attempt 2. For INC-08, the report call uses about 4,300 input tokens without compaction and about 480 with it. INC-16 with compaction answers dependency_timeout correctly.

## Module 3. Scope, guard and traces

**Starting point** — Evidence is bounded and selected, but nothing checks what the model asks for or reports.  
**Deliverable** — Testable permission checks, report validation with one repair round, and audited decisions.

1. Add [guard.py](project/triage/guard.py): authorize, the unsafe dispatch_unchecked path used by the no-guard ablation, get_observation, check_report with the grounding rule, generate_report with a three-step budget and feedback, and event_writer with model_call events.
2. Add the [repository instructions](project/AGENTS.md) and the [trace-review skill](project/skills/review-trace/SKILL.md).
3. Copy the Module 3 listings if needed:

       python build_stage.py 3 learner-harness

4. Run from learner-harness:

       python -m triage.guard INC-01 --trace denied.jsonl --deny-probe
       python -m triage.guard INC-13 --trace injection.jsonl

   The probe exits 3 without calling the model, and denied.jsonl has dispatch_denied and no tool_read. The INC-13 trace shows context_compacted with dropped_logs 3 and report_validated, and the report cites obs-13.

## Module 4. Checkpoints and process recovery

**Starting point** — The guarded harness completes in one process.  
**Deliverable** — A durable run directory with committed state and resume checks.

1. Create [store.py](project/triage/store.py): owner.sqlite with BEGIN IMMEDIATE as the single-runner lock, and state.sqlite for committed state.
2. Implement execute and main in [run.py](project/triage/run.py): six variants over four features, the spec with model identity, ready and done states, pause and resume, and exit codes 3, 4, 5, 6 and 75.
3. Copy the Module 4 listings if needed:

       python build_stage.py 4 learner-harness

4. From learner-harness, run each command on its own:

       python -m triage.run INC-11 --run-dir runs/recovery --pause-after-read
       python -m triage.run INC-11 --run-dir runs/recovery --resume

   The first exits 75. The second returns obs-11, index_refresh_lag and review_index_lag from a new process. runs/recovery/trace.jsonl has one tool_read and two model_call events. Run resume again to get the cached result with no model call.

## Module 5. Benchmark, ablations and evidence

**Starting point** — The durable harness works for individual incidents.  
**Deliverable** — A measured comparison over repeated live trials, with an independent scorer and an offline regression suite.

1. Copy [gold.json](project/data/gold.json) into data. Only the evaluator reads it.
2. Implement [benchmark.py](project/triage/benchmark.py): pause-and-resume for restart incidents, six outcome classes, token totals from traces, trials, parallel jobs, and report.json with gains, ablation drops and input hashes.
3. Add the [regression tests](project/tests/test_harness.py).
4. Copy the Module 5 listings if needed:

       python build_stage.py 5 learner-harness

5. Run from learner-harness:

       python -m unittest discover -s tests -v
       python -m triage.benchmark --model replay-v1 --out runs/offline-1
       python -m triage.benchmark --out runs/live-1 --trials 3

   Thirteen tests pass offline. The offline benchmark always gives baseline 8/16, full 16/16, no-retry 13/16, no-compaction 13/16, no-checkpoint 14/16 and no-guard 16/16. The live benchmark takes about ten minutes; compare it with [the verified results](evidence/VERIFICATION.md). Live numbers can differ slightly between runs, which is why you run trials. Use a new --out directory for every run, and --variants or --cases to run a smaller slice while developing.

6. Open runs/live-1/report.json. For INC-05, INC-08, INC-11, INC-13 and INC-16, compare baseline and full across all trials and find the trace event that explains each difference. Compare tokens_in for full and no-compaction.

## Your submission

Provide your project files (never .env), Python version, model ID, both evaluation reports, three annotated case traces and your interpretation. Offline results should match the published table exactly. If live results differ, check the model ID, look for execution_error rows and their error text, and compare the variation across your trials before drawing a conclusion.
