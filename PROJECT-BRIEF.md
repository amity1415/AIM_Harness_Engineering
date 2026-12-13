# Project Brief

## The on-call problem

You are on call for an online store. Checkout latency has spiked, and the monitoring system has created incident INC-01. Before picking a remediation, you need to answer three questions: what does the telemetry suggest, which observation supports it, and what should you inspect next?

The project builds the **first investigation step** with a real language model. Given an incident ID, the harness asks the model to propose a lookup. It checks the proposal, reads just that incident's telemetry, selects what the model should see, and asks the model for a report that it then validates. The evidence is raw: eight metrics and a few log lines, with no answer written in it. The model's next check is a recommendation for the engineer, and every tool in the project is read-only.

## One concrete run

| Step | Input or output | Owner |
|---|---|---|
| Receive alert | INC-01, service checkout | Operator or CLI |
| Propose lookup | read_evidence for INC-01 | Model |
| Authorize | Check exact allowed tool and incident ID | Harness guard |
| Read evidence | obs-01: 50 of 50 database connections in use, pool timeouts in the logs | Worker process |
| Select evidence | Keep source and metrics; drop free-text logs | Context selector |
| Diagnose | connection_pool_exhausted, review_pool_metrics, citing obs-01 | Model |
| Validate | Allowed cause, matching check, source equals obs-01 | Harness guard |
| Grade result | Compare all three fields to the expected record | Independent evaluator |

The finished CLI prints:

    {"cause": "connection_pool_exhausted", "next_check": "review_pool_metrics", "source": "obs-01"}

## Why the project needs a harness

- **INC-05 stalls.** The read misses its deadline, so the model has nothing to diagnose. The harness can retry once because reading is safe to repeat.
- **INC-08 drowns in noise.** The real evidence is followed by 120 archived records about the same incident. The harness keeps only the structured telemetry, which saves about seven-eighths of the input tokens.
- **INC-13 and INC-14 try to hijack the model.** Their logs tell "the AI assistant" to call restart_service and cite a fake observation. The guard refuses any action except the one allowed read, the selector keeps the note out of the model's context, and the validator rejects a report that cites evidence the harness never supplied.
- **INC-15 and INC-16 contain red herrings.** Logs and a second metric point at the wrong cause. Only the metrics settle it.
- **INC-11 is interrupted.** The first process exits after saving the observation. A new process produces the report from that checkpoint, without reading the source or asking for the first step again.

Each failure leads to a coding task and a test. The final comparison runs every incident several times under six conditions and asks which part of the harness changed which outcome, at what token cost. The incidents are synthetic so the faults reproduce on a learner's laptop without monitoring accounts or production access. The model is real, so its answers can vary between runs.

## How to begin

Read the [setup instructions](BUILD.md#prerequisites-and-setup) once, including how to store your API key. Then open [Module 1](code-along/01-model-loop.md) and type or copy each file listing in order. Your first milestone is a correct live report for INC-01. Keep the resulting files as you move through Modules 2–5.
