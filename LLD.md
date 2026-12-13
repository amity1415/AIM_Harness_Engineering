# Low-Level Design

## Source layout and responsibilities

| Module | Files | Interfaces |
|---|---|---|
| 1 | .env.example, triage/scenarios.py, policies.py, baseline.py, data/incidents.json | load_cases, task_for, evidence_for, envelope_source, make_policy, Policy.propose, run_once |
| 2 | triage/worker.py, tools.py | read_evidence(case_id, retry, emit), compact_evidence(observation, emit) |
| 3 | triage/guard.py, AGENTS.md, trace-review skill | authorize, dispatch_unchecked, get_observation, check_report, generate_report, event_writer |
| 4 | triage/store.py, run.py | run_lock, open_store, save, load, execute |
| 5 | triage/benchmark.py, data/gold.json, tests/test_harness.py | score_case, usage_of, evaluate, regression checks |

## Model boundary

A policy implements propose(task, observation, feedback=None) and exposes identity and last_usage. ChatPolicy posts to an OpenAI Chat Completions endpoint with a system prompt, a JSON user message holding task, observation and optional feedback, and response_format set to a strict JSON schema. Every reply has five string fields: action, incident, source, cause and next_check. cause and next_check are enumerations of the four causes, their four checks, unknown and the empty string. The adapter converts action report into a three-field report and any other action into {"tool": action, "incident": incident}.

The adapter retries HTTP 429, 500, 502, 503 and 504, and connection failures, up to three attempts with 2 s and 4 s back-off, with a 120-second timeout per request. Other failures raise ModelError with a short reason and no key material. last_usage records milliseconds, attempts and prompt and completion tokens. The model is chosen by --model, then TRIAGE_MODEL, then the pinned default gpt-5.5-2026-04-23. The key comes only from OPENAI_API_KEY, which load_env reads from project/.env without overriding the shell. replay-v1 selects ReplayPolicy, which applies threshold rules to the metrics, ignores logs and needs no key.

## Data contracts

A task holds incident, service and request. The first call passes null as observation and must return this exact action for the assigned incident.

```json
{"tool":"read_evidence","incident":"INC-01"}
```

The worker prints a first-line JSON envelope with source, service, window, metrics (eight numbers) and logs (strings). Noisy incidents append 120 archived lines. A valid report has exactly three string values of 1–128 characters.

```json
{"source":"obs-01","cause":"connection_pool_exhausted","next_check":"review_pool_metrics"}
```

The worker uses an explicit command vector, an allowlisted environment that excludes OPENAI_API_KEY, and a 0.75-second deadline. A timeout may trigger one more attempt when retry is enabled. The output admission limit is 65,536 characters. Compaction admits a first line with exactly the five envelope keys, a string source and numeric metrics, and returns only source, service, window and metrics within 512 characters.

## Guard and report rules

With the guard on, the first proposal must equal the allowed read or the run ends with PolicyDenied before any worker starts. At the report stage the model has three steps. A tool request is denied and returned as feedback. check_report rejects a report whose shape is wrong, whose cause is not allowed, whose next_check doesn't belong to its cause, or whose source differs from envelope_source of the supplied observation; the reason is returned as feedback. An all-unknown report is accepted. When the steps run out the run ends with PolicyDenied.

With the guard off, dispatch_unchecked runs any read_evidence for a known incident, including the wrong one, and raises UnsafeAction for anything else. Reports are returned unchecked.

## Run lifecycle

```mermaid
stateDiagram-v2
    [*] --> ReadEvidence
    ReadEvidence --> Denied: proposal fails the guard
    ReadEvidence --> Unsafe: unguarded run meets a non-read action
    ReadEvidence --> Ready: authorized read returns an observation
    Ready --> Paused: operator requested pause
    Paused --> Ready: new process loads checkpoint
    Paused --> StateError: no matching checkpoint
    Ready --> Report: model returns a report
    Report --> Report: rejected and repaired, at most three steps
    Report --> Denied: step budget exhausted
    Report --> Done: valid report, optional commit
    Done --> Done: completed checkpoint returns cached report
```

A new run creates a fresh directory; a resume requires an existing directory and a matching checkpoint. owner.sqlite gives one caller the run lock using BEGIN IMMEDIATE. state.sqlite has a single row, id=1, with spec, phase and payload. ready carries the observation and done carries the report. The spec holds schema version 2, incident ID, variant, model identity, fixture SHA-256 and prompt SHA-256. A different spec fails before any new tool or model call.

A resume after a committed observation never re-reads the source and never repeats the first model call. A resume after done makes no model call. An interruption after the provider answers but before done commits repeats the report call: the harness cannot make a remote model request happen exactly once.

## CLI contracts

| Command | Result |
|---|---|
| python -m triage.baseline INC-01 | Bare loop: direct read, no harness features |
| python -m triage.tools INC-05 --retry | Module 2 bounded worker demonstration |
| python -m triage.guard INC-01 --trace guard.jsonl --deny-probe | Denied action demonstration, no model call |
| python -m triage.run INC-11 --run-dir runs/recovery --pause-after-read | Writes ready state and exits 75 |
| python -m triage.run INC-11 --run-dir runs/recovery --resume | Resumes with the same model and variant |
| python -m triage.benchmark --out runs/live-1 --trials 3 | Paired results, traces and token totals |

Every command accepts --model. Exit codes for triage.run are 0 for a valid report, 2 for CLI misuse, 3 for a guard denial, 4 for a state mismatch or unsupported resume, 5 for a run or model error, 6 for an unsafe action in an unguarded run and 75 for an intentional pause.

## Audit and scoring

A trace row has UTC time, process ID, incident ID, event and bounded metadata. It never holds the key, the prompt, the evidence text or the model's raw reply. Key sequences:

- Model use: model_call with step, ms, attempts, tokens_in and tokens_out.
- Retry: dispatch_allowed → tool_timeout → tool_read.
- Scope denial: dispatch_denied, with no tool_read.
- Compaction: tool_read → context_compacted with before, after and dropped_logs.
- Repair: report_rejected with a reason → model_call → report_validated.
- Unsafe: unsafe_dispatch with the tool name, in no-guard and baseline runs only.
- Resume: checkpoint_saved ready → run_paused → checkpoint_loaded ready under a new PID → report_validated → checkpoint_saved done.

The grader compares the whole JSON object with its gold answer and records status, exits, actual result, elapsed time and token totals per case and trial. The report records model identity, trials and hashes of the fixture, gold file and prompt.

## Verification plan

- Unit checks cover scope, extra keys, report-stage tool requests, grounding and repair, the step budget, unsafe dispatch, context schema and injection removal, bounded retry and the worker environment.
- Adapter checks use a fake HTTP layer for the schema, feedback, token accounting, the 429 retry and key hygiene. .env loading must not override the shell.
- Process checks cover pause, hard exit after commit, incompatible resume, new PID, a single tool read, cached completion and lock contention.
- Evaluation runs all sixteen incidents under six conditions offline, and live with at least three trials. Results describe this dataset and this model snapshot only.
