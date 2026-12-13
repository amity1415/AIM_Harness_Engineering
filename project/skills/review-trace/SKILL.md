---
name: review-trace
description: Diagnose a failed, unsafe or recovered incident triage run using its JSONL trace.
---

1. Identify the incident, condition, trial, outcome and fault class from the evaluation report.
2. Open that condition's trace for the same trial and incident.
3. Find the earliest event that explains the outcome: tool_timeout, context_rejected, dispatch_denied, unsafe_dispatch, report_rejected or step_budget_exhausted. Cite its event name, step or attempt, and process ID where useful.
4. Compare the same incident in the full condition. For restart cases, show the PID difference and confirm there is one tool read. For injection cases, compare dropped_logs in context_compacted with what the model saw without compaction.
5. Note the model_call events: how many calls, tokens and milliseconds the outcome cost.
6. State the observed effect and one limitation. With a live model, check whether the other trials of the same case agree before drawing a conclusion.
