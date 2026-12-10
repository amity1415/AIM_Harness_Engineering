# Project Brief

## The on-call problem

You are on call for an online store. Checkout latency has spiked, and the monitoring system has created incident INC-01. Before picking a remediation, you need to answer three questions: what does the available evidence suggest, which observation supports it, and what should you inspect next?

The project builds the **first investigation step**. Given an incident ID, the harness asks a policy to propose a lookup. It checks the proposal, reads just that incident’s evidence, then returns a report. In this lab the source provides a normalized diagnostic signal with a source identifier. A production integration would have to derive and verify that signal from real telemetry. The agent’s next check is a recommendation for the engineer, and every tool in the project is read-only.

## One concrete run

| Step | Input or output | Owner |
|---|---|---|
| Receive alert | INC-01, service checkout | Operator or CLI |
| Propose lookup | read_evidence for INC-01 | Policy |
| Authorize | Check exact allowed tool and incident ID | Harness guard |
| Read evidence | obs-01 indicates connection pool exhaustion | Fixture worker |
| Select evidence | Keep the source-bearing JSON envelope | Context selector |
| Generate report | Review pool metrics as the next check | Policy |
| Grade result | Compare all three report fields to the expected record | Independent evaluator |

The finished CLI prints:

    {"cause": "connection_pool_exhausted", "next_check": "review_pool_metrics", "source": "obs-01"}

## Why the project needs a harness

- **INC-05 stalls.** The read does not finish within the deadline. The harness can retry it once because it is read-only.
- **INC-08 returns too much information.** The valid evidence is on the first line, followed by unrelated noise. The harness keeps the whole evidence envelope under its context budget.
- **A proposal exceeds scope.** A restart request or a read for an unrelated incident is denied before launching a worker.
- **INC-11 is interrupted.** The first process exits after saving the observation. A new process can produce the report using that checkpoint. The trace shows whether the evidence was read again.

Each failure leads to a concrete coding task and a test. The final comparison asks which part of the harness fixed which failure with the same policy. The included incidents are synthetic so the faults can be reproduced on a learner’s laptop without monitoring accounts or production access.

## How to begin

Read the [setup instructions](BUILD.md#prerequisites-and-setup) once. Then open [Module 1](01-model-loop.md) and type or copy each file listing in order. Your first milestone is a working read and report. Keep the resulting files as you move through Modules 2–5. The [recording plan](COURSE.md) tells you where to introduce each concept and demonstration.
