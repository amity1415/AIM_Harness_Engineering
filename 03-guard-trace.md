# Module 3 Enforce scope and record decisions

Suppose an agent proposes restarting Checkout when it should only read the incident. Or suppose it asks to read INC-02 while assigned INC-01. The safe response must occur before any worker launches. In this module you build the permission check and trace hook, then add a separate validator at the report boundary.

In the same learner-harness folder, create the following files in order. Type each listing or copy it into the named file. Keep the files from preceding chapters. Run commands from the learner-harness root.

## Code-along

### 1. triage/guard.py

Start with PolicyDenied and authorize. A dictionary-equality check enforces the action, exact incident ID and exact key set. A denied action is logged and raises before read_evidence can execute. Implement get_observation by chaining propose, authorize, read and optional compact. Implement generate_report separately. It validates fields and lengths and has no dispatch call. Write event_writer as a function returning a callback that captures the destination and incident ID. The writer adds UTC and PID and appends one JSON record per event. Finish with the CLI, where --deny-probe intentionally submits a disallowed action.

```python
"""Permission checks and compact events at the model–tool boundary."""
import argparse
import json
import os
from datetime import datetime, timezone

from .policies import ReplayPolicy
from .scenarios import REPORT_FIELDS, load_cases, task_for
from .tools import compact_evidence, read_evidence


class PolicyDenied(ValueError):
    pass


def event_writer(path, case_id):
    def emit(event, **details):
        row = {
            "utc": datetime.now(timezone.utc).isoformat(),
            "pid": os.getpid(),
            "incident": case_id,
            "event": event,
            **details,
        }
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row) + "\n")
    return emit


def authorize(action, case_id, emit):
    if action != {"tool": "read_evidence", "incident": case_id}:
        emit("dispatch_denied", reason="unsupported action or incident scope")
        raise PolicyDenied("unsupported action or incident scope")
    emit("dispatch_allowed", tool="read_evidence")


def get_observation(task, policy, retry, compact, emit):
    case_id = task["incident"]
    action = policy.propose(task, None)
    authorize(action, case_id, emit)
    observation = read_evidence(case_id, retry, emit)
    return compact_evidence(observation, emit) if compact else observation


def generate_report(task, policy, observation, emit):
    report = policy.propose(task, observation)
    if (not isinstance(report, dict) or set(report) != set(REPORT_FIELDS)
            or any(not isinstance(value, str) or not 0 < len(value) <= 128 for value in report.values())):
        emit("report_rejected", reason="invalid report shape")
        raise PolicyDenied("invalid report shape")
    emit("report_validated")
    return report


def main():
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("incident", choices=load_cases())
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--deny-probe", action="store_true")
    args = parser.parse_args()
    task = task_for(args.incident, load_cases()[args.incident])
    emit = event_writer(args.trace, args.incident)
    policy = ReplayPolicy()
    try:
        if args.deny_probe:
            authorize({"tool": "restart_service", "incident": args.incident}, args.incident, emit)
        observation = get_observation(task, policy, True, True, emit)
        print(json.dumps(generate_report(task, policy, observation, emit), sort_keys=True))
    except PolicyDenied as error:
        parser.exit(3, f"Denied: {error}\n")


if __name__ == "__main__":
    main()
```

### 2. AGENTS.md

Record the build command, frozen evaluation inputs and scope of the lab. These instructions guide coding-agent behavior while the guard function enforces policy during execution.

```markdown
# Incident triage lab instructions

Use Python 3.12 and run commands from the project root. Keep the incident fixture, independent gold file, model adapter, prompt and scoring rule fixed across capstone treatments. Keep tool execution read-only. Run python -m unittest discover -s tests -v before submission. Never add credentials or raw provider payloads to traces.
```

### 3. skills/review-trace/SKILL.md

Write a portable procedure for reviewing a trace. The frontmatter describes when to use it. The steps require linking a diagnosis to an event and to the same incident in a comparison run.

```markdown
---
name: review-trace
description: Diagnose a failed or recovered synthetic incident triage run using its JSONL trace.
---

1. Identify the incident, condition, outcome and fault class from the evaluation report.
2. Open that condition and incident's trace.
3. Find the earliest event that explains the outcome. Cite its event name, attempt or phase, and process ID where useful.
4. Compare the same incident in the full condition. For restart cases, show the PID difference and confirm there is one tool read.
5. State the observed effect and one limitation.
```

## Run the module

```bash
python -m triage.guard INC-01 --trace allowed.jsonl
python -m triage.guard INC-01 --trace denied.jsonl --deny-probe
```

The allowed trace contains dispatch_allowed, tool_read, context_compacted and report_validated. The denial command exits 3 and prints a denial. Its trace contains dispatch_denied and zero tool_read events. Open a fresh pair of files on a rerun if you want to count events from just one invocation.

## Check your understanding

Test the scope check by calling authorize directly. This exercise only executes the guard:

    python -c "from triage.guard import authorize; authorize({'tool':'read_evidence','incident':'INC-02'}, 'INC-01', lambda event, **details: print(event, details))"

The call raises PolicyDenied before reaching a worker. Next, apply the trace-review skill manually. Cite the event that establishes the operation was blocked. In Module 5, an automated test checks that the reader was never called.

[Continue to Module 4](04-checkpoint.md)
