# High-Level Design

## Problem and scope

An on-call engineer needs an evidence-backed first diagnosis after an incident alert. The agent receives an incident ID and service name, reads authorized evidence and returns a JSON record with source, cause and next diagnostic check. Its authority ends at reading the assigned synthetic incident. Tool actions that could make a production change are outside the interface.

The project models three operational problems: a read that misses its deadline, an observation with distracting context and a worker that exits before returning its report. The system must support evidence-backed scoring, explicit failures and a fair baseline comparison.

## Requirements and acceptance

| ID | Requirement | Acceptance condition |
|---|---|---|
| R1 | Read evidence and report an attributable diagnosis | A valid task produces a three-field JSON result that exactly matches the independent gold answer |
| R2 | Bound tool work | One fixed read command, one deadline per attempt and at most one retry after a timeout |
| R3 | Keep relevant context | Select a valid evidence envelope with its source within the configured character budget |
| R4 | Enforce permissions | Unknown tools, added arguments and foreign incident IDs do not cause any worker invocation |
| R5 | Recover after process exit | A second Python process resumes from committed state with no repeat of the successful observation read |
| R6 | Make execution inspectable | Traces identify decisions, elapsed tool time, checkpoint phase and process ID without raw model payloads or keys |
| R7 | Measure component effects | Record five paired conditions on the same task and model configuration, with case-level evidence and limitations |

## Architecture

```mermaid
flowchart LR
    CLI[Incident CLI or benchmark] --> H[Harness]
    H -->|task and observation| M[Fixed policy or approved model]
    M -->|proposal or report| H
    H --> G[Dispatch guard]
    G -->|authorized incident ID| W[Bounded read-only worker]
    W --> F[Synthetic incident fixture]
    W --> C[Evidence selector]
    C --> H
    H --> D[(Run state SQLite)]
    H --> T[JSONL events]
    H --> R[Structured report]
    R --> E[Independent grader]
    S[Gold answers] --> E
```

The harness owns action authorization, deadlines, recovery, and output shape. The policy sees a task and an observation. The worker reads a pinned local fixture. The grader reads gold data separately from the runtime. The CLI intentionally exposes one case per run directory, making traces and checkpoints easy to inspect and reproduce.

## Operating and trust boundaries

- **Operator input** chooses the known incident, model, variant and local run directory. Treat the directory and course code as operator-controlled.
- **Model proposals** have no authority until the guard accepts the exact read and scope. During the report phase no action is dispatched.
- **Worker process** receives a fixed executable/module, an incident ID and an attempt number. Its environment omits model secrets. The subprocess and allowlist are application boundaries. For OS isolation, deploy the offline lab in a dedicated no-network container with read-only input and a dedicated writable run volume.
- **Local state** includes the selected observation or final report. Protect its directory when moving beyond synthetic data. JSONL carries event metadata for diagnosis, while SQLite determines resume behavior.
- **Production deployment** would need authenticated scope derived from identity, separate service credentials, an OS sandbox and network allowlist, encryption and retention controls for stored observations, and an externally managed audit stream. The lab isolates these concerns so the project can run locally without service accounts.

## Decisions and tradeoffs

| Decision | Rationale and consequence |
|---|---|
| Python 3.12 standard library | Small setup surface and readable code; no hosted orchestration required for the core course |
| Versioned deterministic replay plus optional live adapter | Reproducible mechanism tests and a route to model-mediated evidence; replay scores are synthetic |
| Fixed read-only incident tool | Retry and resume can be exercised against controlled data without external side effects |
| SQLite checkpoints | Transactional local commits and straightforward inspection; the design assumes one host and a local filesystem |
| Separate JSONL trace | Easy review with ordinary tools; a crash may leave the trace behind the committed state |
| First-line structured evidence | Explicit provenance for the lab schema; live log systems need authenticated source metadata and a more general selection strategy |
| Five paired treatments | Quantifies the contribution of individual features under the full harness; a larger independent benchmark is needed for generalization |

## Data and evaluation flow

Run baseline, full, full without retry, full without compaction, and full without checkpoints. Every condition uses the same guard, fixtures, report schema, scoring rule, deadlines per attempt, prompt and model. For restart cases the grader invokes a second process using the same directory and configuration. Report paired case outcomes, pass-rate changes, ablation drops and timing with their denominators. A suggested live stretch target is ten percentage points. A valid experiment can show a gain, no difference or a regression.
