# Build the Incident Triage Harness From Scratch

Use the [code-along chapters](README.md) for complete listings and a walkthrough of the functions. This guide gives the same build as a shorter setup and verification checklist.

Each module adds files to the same learner directory. Its exit check uses only the modules completed so far. Start from an empty folder and keep it throughout the course.

## Prerequisites and setup

Use Python 3.12 on macOS, Linux or Windows. Use a writable folder on your local disk and a text editor. The offline project needs only Python’s standard library, including SQLite. Git is optional for saving milestones. Open a terminal at the extracted Harness-Engineering folder, where build_stage.py appears.

| Task | macOS or Linux | Windows PowerShell |
|---|---|---|
| Create environment | python3 -m venv .venv | py -3.12 -m venv .venv |
| Activate | source .venv/bin/activate | .\.venv\Scripts\Activate.ps1 |
| Confirm Python | python --version | python --version |

Run this check after activation.

    python -c "import sqlite3, json; print('ready', sqlite3.sqlite_version)"

For each module, create the listed files by typing the code from the linked reference files, or use build_stage.py to copy the exact listings. The copy method is helpful for checking your work and reproduces the same project. Make draft changes in a separate copy if you want to experiment. The helper refuses to overwrite a changed file. Use the working directories specified in each step.

## Module 1. Model boundary and first report

**Starting point** — An empty learner-harness directory.  
**Deliverable** — A baseline script that asks the policy for a proposal, performs one authorized read and returns a report.

1. Create triage and data directories inside learner-harness. Add an empty or docstring-only triage/__init__.py so Python sees a package. Copy the supplied incident fixture (included in the project ZIP) byte for byte. It defines twelve cases, four fault labels and an evidence envelope for each case.
2. Implement scenarios.py (included in the project ZIP). Locate data relative to the source file. Load JSON, derive a task with incident ID and service, and implement the three source behaviors. A healthy lookup returns one JSON line. A noisy lookup appends unrelated text. A first-attempt timeout raises TimeoutError. The restart label is consumed later by the grader.
3. Implement policies.py (included in the project ZIP). Write a propose interface with two inputs. A null observation asks for a tool call. A non-null observation asks for a report. Start with ReplayPolicy. It parses a short JSON observation or returns an all-unknown report. The supplied ChatPolicy uses the same propose entry point and a fixed prompt.
4. Implement baseline.py (included in the project ZIP). Load the task, call propose with None, compare the action to the assigned read, call the direct reader and send the resulting observation back to the same policy. Turn a timeout into an empty observation. Add main to parse the incident ID and print JSON.
5. To copy the exact Module 1 listings instead of typing them, run this from the pack root, before entering learner-harness.

       python build_stage.py 1 learner-harness

6. Run the checks from learner-harness.

       python -m triage.baseline INC-01
       python -m triage.baseline INC-05
       python -m triage.baseline INC-08

   INC-01 returns obs-01, connection_pool_exhausted and review_pool_metrics. The timeout and noise cases return unknown. If Python cannot find triage, check that your terminal is in learner-harness and that triage/__init__.py exists.

## Module 2. Tool execution and context selection

**Starting point** — The model loop produces a report but misses timeout and noise cases.  
**Deliverable** — A fixed worker, bounded retry, and an evidence selector.

1. Implement worker.py (included in the project ZIP). Accept case ID and attempt number as arguments. Read the shared fixture and print the observation. On the injected timeout, sleep long enough for the calling process’s deadline to expire.
2. Implement read_evidence in tools.py (included in the project ZIP). Call the absolute Python executable with the fixed module path and validated case arguments. Use a 0.75-second deadline, capture stdout, and close stdin. Start with one attempt. Enable a second attempt only when retry is on and the first attempt times out. Pass a minimal environment rather than the caller’s API credentials.
3. Implement compact_evidence. Extract the first line with partition, parse it as JSON, require exactly the three report fields with string values, and enforce the 256-character admission limit. Emit accepted or rejected metadata using the emit callback. Retain the source along with the fact.
4. Wire the demonstration CLI. Its stderr event output shows the deadline or compaction. Its stdout contains the report. To copy the Module 2 listings, run from the pack root.

       python build_stage.py 2 learner-harness

5. Run these from learner-harness.

       python -m triage.tools INC-05
       python -m triage.tools INC-05 --retry
       python -m triage.tools INC-08
       python -m triage.tools INC-08 --compact

   Without retry, INC-05 returns unknown. With retry, look for tool_timeout at attempt 1 and tool_read at attempt 2. INC-08 resolves with compaction and retains obs-08. If a healthy read times out on a slow or heavily loaded machine, check process startup time. If you adjust the deadline, apply the same new deadline to every treatment before running the benchmark.

## Module 3. Scope, guard and traces

**Starting point** — The evidence tool works, but its boundary and events live inside the demonstration code.  
**Deliverable** — Testable permission checks, audited decisions, and a final report validator.

1. Add guard.py (included in the project ZIP). Implement authorize by comparing the model’s entire proposed object with the one allowed read for the assigned incident. Log dispatch_denied before raising PolicyDenied. Issue the worker call only after dispatch_allowed.
2. Add get_observation to compose proposal, authorization, tool execution, and optional compaction. Add generate_report as a separate phase. Require three string fields and keep final output away from tool dispatch.
3. Add event_writer. Capture UTC time, incident ID, process ID, and event-specific metadata in JSONL. Append one JSON object per line. Add the repository instructions (included in the project ZIP) and the trace-review skill (included in the project ZIP). To copy Module 3, run from the pack root.

       python build_stage.py 3 learner-harness

4. Run these from learner-harness.

       python -m triage.guard INC-01 --trace allowed.jsonl
       python -m triage.guard INC-01 --trace denied.jsonl --deny-probe

   The second command is an intentional failure with exit 3. Open denied.jsonl and verify that it contains dispatch_denied and no tool_read. Use fresh filenames if you want a trace with only one invocation. The worker subprocess and scope guard are distinct from OS-level isolation. For the course demo, the worker reads only the synthetic fixture.

## Module 4. Checkpoints and process recovery

**Starting point** — The guarded harness completes in one process.  
**Deliverable** — A durable run directory with committed state and resume checks.

1. Create store.py (included in the project ZIP). Use an owner.sqlite connection and BEGIN IMMEDIATE as the single-runner lock. Use a separate state.sqlite database to commit state while that lock is held. Create the one-row table from the supplied schema and use bound SQL arguments in save and load.
2. Define ready state with the observation, and done state with the final report. Freeze the spec on construction. It carries the incident, variant, model identity, fixture hash, prompt hash and schema version. Reload only if the spec matches.
3. Implement execute and main in run.py (included in the project ZIP). On a fresh run, collect an observation and commit ready when checkpoints are enabled. On pause, return 75 after the commit. On resume, load ready and generate the report, or return the cached done report. Commit the final report before printing it.
4. To copy Module 4, run from the pack root.

       python build_stage.py 4 learner-harness

5. From learner-harness, run the first command by itself. A pause is expected. Then run the second command in the same or a new terminal.

       python -m triage.run INC-11 --run-dir runs/recovery --pause-after-read
       python -m triage.run INC-11 --run-dir runs/recovery --resume

   The second command returns obs-11, index_refresh_lag and review_index_lag. Open runs/recovery/trace.jsonl. Find checkpoint_saved and checkpoint_loaded with different process IDs. Count exactly one tool_read across the entire trace. Run resume again to verify the cached result. Use another run directory if repeating the initial launch.

## Module 5. Benchmark, ablations and evidence

**Starting point** — The durable harness works for individual cases.  
**Deliverable** — A measured comparison with an independent scorer and regression suite.

1. Copy gold.json (included in the project ZIP) into data. Keep it separate from the policy. It gives the exact required output for each incident. Freeze it and incidents.json before running the experiment.
2. Implement benchmark.py (included in the project ZIP). For each case and variant, launch the run CLI with a fresh directory. Restart cases first launch with the pause flag, then start a second process with resume. Compare the parsed JSON report with the gold record. Record a separate outcome for an unavailable checkpoint. Aggregate pass counts and calculate percentage-point changes with the same denominator.
3. Add the regression tests (included in the project ZIP). The tests check denial before worker execution, final report validation, context selection, timeout behavior, credential stripping, lock contention, recovery after a pause, and recovery after a hard process exit. To copy Module 5, run from the pack root.

       python build_stage.py 5 learner-harness

4. Run these from learner-harness.

       python -m unittest discover -s tests -v
       python -m triage.benchmark --out runs/bench-1

   Expect eight passing tests and baseline 4/12, full 12/12, no-retry 9/12, no-compaction 9/12 and no-checkpoint 10/12. The run takes roughly tens of seconds, depending on the machine. Choose a new output directory for each rerun.

5. Open runs/bench-1/report.json and compare baseline and full for INC-05, INC-08 and INC-11. Use the matching JSONL traces to explain a retry, a compaction and a resume. Compute full-minus-baseline and full-minus-each-ablation in percentage points. Report which cases changed, along with the limitations of the injected faults.
6. Optional live extension. Use an approved Chat Completions-compatible endpoint, inject TRIAGE_API_KEY through your approved secret mechanism, and set TRIAGE_CHAT_URL to the full endpoint URL. From learner-harness run:

       python -m triage.benchmark --out runs/live-1 --model YOUR_APPROVED_MODEL_ID

   Confirm endpoint compatibility with a single healthy run before the batch. The adapter sends temperature 0 and expects raw JSON string content. If the provider needs an adjusted contract, adjust it identically for every treatment before freezing the experiment. Keep offline and live results distinct. Never put keys in the fixtures, CLI arguments, or trace evidence.

## Your submission

Provide your project files, Python version, evaluation report, the three annotated case traces and your interpretation. If you used the exact listings, your checks should match the included evidence for replay. Live-model scores may vary. A learner who sees a different replay result should start by checking for execution errors, configuration differences, and stale output paths.
