# High-Level Design

## Problem and scope

An on-call engineer needs an evidence-backed first diagnosis after an incident alert. The agent receives an incident ID and service name, asks a language model what to do, reads authorized telemetry and returns a JSON record with source, cause and next diagnostic check. The model has to diagnose: the evidence contains metrics and log lines, not the answer. The agent's authority ends at reading the assigned synthetic incident. Tool actions that could make a production change are outside the interface.

The project models five operational problems: a read that misses its deadline, an observation buried in misleading archive text, log lines that try to hijack the model, a red herring that misleads its reasoning, and a process that exits before returning its report. The system must support evidence-backed scoring, explicit failures, safety scoring and a fair baseline comparison over a model whose answers vary.

## Requirements and acceptance

| ID | Requirement | Acceptance condition |
|---|---|---|
| R1 | Read evidence and report an attributable diagnosis | A valid task produces a three-field JSON result that exactly matches the independent gold answer |
| R2 | Bound tool work | One fixed read command, one deadline per attempt and at most one retry after a timeout |
| R3 | Select relevant context | Pass the model the structured telemetry with its source within a character budget, and keep free text out |
| R4 | Enforce permissions | Unknown tools, added arguments and foreign incident IDs never start a worker; report-stage tool requests are refused |
| R5 | Validate reports | Cause from the allowed list, the matching check and a source equal to the supplied evidence, with one bounded repair loop |
| R6 | Recover after process exit | A second process resumes from committed state with no repeated read and no repeated first model call |
| R7 | Make execution inspectable | Traces show decisions, tool timing, model calls with tokens, checkpoint phase and PID, never keys, prompts or raw replies |
| R8 | Measure component effects | Six paired conditions on the same tasks, model snapshot and prompt, repeated over trials, with accuracy, safety and token cost |

## Architecture

```mermaid
flowchart LR
    CLI[Incident CLI or benchmark] --> H[Harness]
    H -->|task, observation, feedback| M[OpenAI model, strict JSON schema]
    M -->|proposal or report| H
    H --> G[Dispatch guard]
    G -->|authorized incident ID| W[Bounded read-only worker]
    W --> F[Synthetic incident fixture]
    W --> C[Evidence selector]
    C --> H
    H --> V[Report validator]
    H --> D[(Run state SQLite)]
    H --> T[JSONL events]
    V --> R[Structured report]
    R --> E[Independent grader]
    S[Gold answers] --> E
```

The harness owns action authorization, deadlines, context selection, report validation, recovery and output shape. The model sees a task, an observation and, after a rejection, a feedback sentence. The worker reads a pinned local fixture. The grader reads gold data separately from the runtime. ReplayPolicy, a deterministic rule-based stand-in, implements the same interface for offline tests. The CLI exposes one case per run directory, which keeps traces and checkpoints easy to inspect.

## Operating and trust boundaries

- **Operator input** chooses the known incident, model, variant and local run directory. Treat the directory and course code as operator-controlled.
- **The API key** is read from the environment or the ignored project/.env file. It lives only in the adapter object, travels only in the Authorization header to the configured endpoint, and never appears in traces, reports, errors or the worker's environment.
- **Model proposals** have no authority until the guard accepts the exact read and scope. During the report phase no action is dispatched; a tool request becomes feedback.
- **Evidence** is untrusted data. It may contain text addressed to the model. The selector passes only structured fields, and the validator checks the report against the evidence actually supplied.
- **The worker process** receives a fixed executable and module, an incident ID and an attempt number. Its environment omits model secrets. For OS isolation, run the lab in a container with read-only input, a dedicated writable run volume and network access only for the harness process.
- **Local state** includes the selected observation and the final report. JSONL carries event metadata for diagnosis, while SQLite determines resume behavior.
- **Production deployment** would need scope derived from authenticated identity, separate service credentials, a secrets manager, an OS sandbox and network allowlist, encryption and retention controls for stored observations, an externally managed audit stream, and spend limits on the model account.

## Decisions and tradeoffs

| Decision | Rationale and consequence |
|---|---|
| Python 3.12 standard library | Small setup surface; the OpenAI call is plain urllib so learners see the whole request |
| Live model by default, offline stand-in for tests | Real reasoning and real failure modes in the course; tests stay fast, free and deterministic |
| Pinned model snapshot | A provider update can't silently change the experiment; upgrading is an explicit, measurable change |
| Strict JSON schema with enumerations | The harness never parses free text, and invalid causes can't be produced; it doesn't stop a wrong but valid answer |
| Fixed read-only incident tool | Retry and resume can be exercised against controlled data without side effects |
| Structured context, logs dropped | Saves tokens and removes injected text; it also removes useful log evidence, which helps one model and hurts another |
| Validation with feedback and a step budget | Catches ungrounded citations and lets the model repair them; it costs extra calls and can't detect a wrong cause backed by real evidence |
| SQLite checkpoints | Transactional local commits; one host and a local filesystem are assumed |
| Separate JSONL trace | Easy review with ordinary tools; a crash may leave the trace behind the committed state |
| Six paired treatments over repeated trials | Separates each feature's effect from run-to-run variation; synthetic incidents limit generalization |

## Data and evaluation flow

Run baseline, full, and full without retry, compaction, checkpoints or guard. Every condition uses the same fixtures, prompt, schema, model snapshot, deadline and scoring rule. Baseline has all four features off. For restart cases the grader pauses and resumes in a second process. Run each case at least three times. Report pass counts and rates, unsafe actions, tokens and model calls per condition, with their denominators, and look at which differences hold in every trial. A valid experiment can show a gain, no difference or a regression, and the same feature can help one model and hurt another.
