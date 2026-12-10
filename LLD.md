# Low-Level Design

## Source layout and responsibilities

| Module | Files | Interfaces |
|---|---|---|
| 1 | triage/scenarios.py, policies.py, baseline.py, data/incidents.json | load_cases, task_for, evidence_for, Policy.propose, run_once |
| 2 | triage/worker.py, tools.py | read_evidence(case_id, retry, emit), compact_evidence(observation, emit) |
| 3 | triage/guard.py, AGENTS.md, trace-review skill | authorize, get_observation, generate_report, event_writer |
| 4 | triage/store.py, run.py | run_lock, open_store, save, load, execute |
| 5 | triage/benchmark.py, data/gold.json, tests/test_harness.py | score_case, evaluate, regression checks |

## Data contracts

A task holds incident, service and request. A policy implements propose(task, observation). The first call passes null as observation and accepts this exact action for the assigned incident.

```json
{"tool":"read_evidence","incident":"INC-01"}
```

The worker emits a first-line JSON evidence envelope. Noisy fixtures append extra text. A valid report has exactly three string values, each 1–128 characters. An unavailable observation permits an all-unknown result, which the grader scores as an incorrect diagnosis.

```json
{"source":"obs-01","cause":"connection_pool_exhausted","next_check":"review_pool_metrics"}
```

The worker uses an explicit command vector, a scrubbed environment and a 0.75-second deadline. Read-only timeouts may trigger one additional attempt. Process launch and exit errors produce an unavailable observation and a tool_failed event. The captured output admission limit is 4,096 characters after process completion. It relies on the bounded synthetic worker and is not a streaming memory cap. Compaction admits the first line only when it has the expected schema and fits in 256 characters.

## Run lifecycle

```mermaid
stateDiagram-v2
    [*] --> ReadEvidence
    ReadEvidence --> Denied: invalid proposal
    ReadEvidence --> Ready: authorized read returns an observation
    Ready --> Paused: operator requested pause
    Paused --> Ready: new process loads checkpoint
    Paused --> StateError: no matching checkpoint
    Ready --> Report: policy produces a valid report
    Ready --> Denied: final report shape rejected
    Report --> Done: optional final report commit
    Done --> Done: completed checkpoint returns cached report
```

At startup a new run creates a fresh directory, while resume requires an existing directory and matching checkpoint settings. owner.sqlite gives one caller the run lock using BEGIN IMMEDIATE. state.sqlite has a single row identified by id=1, with spec, phase and payload columns. A ready record carries the observation, and a done record carries the report. Its spec contains schema version, incident ID, variant, model identity, fixture SHA-256 and prompt SHA-256. A different spec fails before any new tool call. The owning transaction is separate from the state transaction so state commits survive process exit.

A clean pause returns only after committing ready state. A resume after a committed observation never re-reads the fixture. A run interrupted before its first checkpoint has no recoverable state and requires a fresh run directory. An interruption after provider response but before committing done can repeat the report-generation request. The lab has no once-only guarantee for remote model requests.

## CLI contracts

| Command | Result |
|---|---|
| python -m triage.baseline INC-01 | Starter direct-read example |
| python -m triage.tools INC-05 --retry | Module 2 bounded worker demonstration |
| python -m triage.guard INC-01 --trace guard.jsonl --deny-probe | Denied write demonstration |
| python -m triage.run INC-11 --run-dir runs/recovery --pause-after-read | Writes ready state and exits 75 |
| python -m triage.run INC-11 --run-dir runs/recovery --resume | Resumes with the same model and variant; emits a report |
| python -m triage.benchmark --out runs/eval | Writes paired results and per-case traces |

Exit codes for triage.run are 0 for a valid report, 2 for CLI misuse, 3 for a policy or shape denial, 4 for a state mismatch or unsupported resume, 5 for an execution error, and 75 for an intentional pause. A 0 exit says the shape is valid. The external grader still verifies the values.

## Audit and scoring

A trace row has UTC time, process ID, incident ID, event and bounded metadata. Important event sequences are:

- Retry: dispatch_allowed → tool_timeout → tool_read.
- Scope denial: dispatch_denied, with no tool_read.
- Compaction: tool_read → context_compacted with before and after lengths.
- Resume: checkpoint_saved ready → run_paused → checkpoint_loaded ready with a new process ID → report_validated → checkpoint_saved done.

The grader compares the complete JSON object to its gold answer, records case ID, fault, outcome, first and final exit, actual result and elapsed time, and hashes the input and expected-answer files. The report records the model identity and prompt hash. Baseline is the Module 5 runner with all three reliability features off. The Module 1 command is a smaller teaching entry point with a direct in-process lookup.

## Verification plan

- Unit and component checks cover scope, unexpected keys, final action shape, context schema, bounded retry and worker environment.
- Process integration checks cover intentional pause, a hard process exit after commit, incompatible resume, new PID, a single tool read, cached replay of the completed report, and run lock contention.
- The evaluation must exercise all twelve cases across the five treatments. A subprocess failure counts against that treatment. The resulting counts describe this dataset.
