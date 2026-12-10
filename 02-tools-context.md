# Module 2 Bound tool execution and select evidence

Two alerts now expose different failures. The evidence source for INC-05 is too slow on the first attempt. INC-08 returns evidence immediately but appends unrelated information. You will add one new worker and one execution adapter. The replay policy stays the same so the difference is attributable to the harness.

In the same learner-harness folder, create the following files in order. Type each listing or copy it into the named file. Keep the files from preceding chapters. Run commands from the learner-harness root.

## Code-along

### 1. triage/worker.py

Read the two position arguments as case ID and attempt. Give those to evidence_for. When that fixture reports a simulated stall, sleep so the parent experiences a real subprocess timeout. Successful observations go to stdout, which is the interface between the worker and the parent.

```python
"""Fixed read-only worker process. Its inputs come from the harness."""
import sys
import time

from .scenarios import evidence_for, load_cases


def main():
    case_id, attempt = sys.argv[1], int(sys.argv[2])
    try:
        print(evidence_for(load_cases()[case_id], attempt))
    except TimeoutError:
        time.sleep(5)


if __name__ == "__main__":
    main()
```

### 2. triage/tools.py

Implement read_evidence in four passes. Construct the child environment from the explicit allowlist. Run the known executable and module with a deadline and no stdin. On TimeoutExpired, emit an attempt event and use the remaining attempt only if retry is enabled. On successful exit, trim the final newline and reject observations that exceed the admission limit. This is a post-read check; the bundled source bounds the worker's output. Next implement compact_evidence: partition on the first newline, parse and validate the envelope and return the selected line only as a complete record under the character budget. The module CLI passes an event callback that writes diagnostics to stderr while the answer stays on stdout.

```python
"""Bounded subprocess calls and deterministic evidence selection."""
import argparse
import json
import os
import subprocess
import sys
import time

from .policies import ReplayPolicy
from .scenarios import REPORT_FIELDS, ROOT, load_cases, task_for

TOOL_DEADLINE = 0.75
MAX_OBSERVATION_CHARS = 4096
CONTEXT_CHARS = 256
WORKER_ENV = ("SYSTEMROOT", "WINDIR")
WORKER_ENV_EXTRAS = {"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}


def read_evidence(case_id, retry, emit):
    env = {key: os.environ[key] for key in WORKER_ENV if key in os.environ}
    env.update(WORKER_ENV_EXTRAS)
    for attempt in range(1, 3 if retry else 2):
        start = time.monotonic()
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "triage.worker", case_id, str(attempt)],
                cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                text=True, encoding="utf-8", timeout=TOOL_DEADLINE, check=True,
            )
        except subprocess.TimeoutExpired:
            emit("tool_timeout", attempt=attempt, ms=round((time.monotonic() - start) * 1000))
            continue
        except (OSError, subprocess.CalledProcessError, UnicodeError):
            emit("tool_failed", attempt=attempt)
            return ""
        observation = completed.stdout.rstrip("\n")
        if len(observation) > MAX_OBSERVATION_CHARS:
            emit("tool_output_rejected", chars=len(observation))
            return ""
        emit("tool_read", attempt=attempt, chars=len(observation),
             ms=round((time.monotonic() - start) * 1000))
        return observation
    return ""


def compact_evidence(observation, emit):
    first_line = observation.partition("\n")[0]
    try:
        envelope = json.loads(first_line)
    except json.JSONDecodeError:
        envelope = None
    if (len(first_line) > CONTEXT_CHARS or not isinstance(envelope, dict)
            or set(envelope) != set(REPORT_FIELDS)
            or any(not isinstance(value, str) for value in envelope.values())):
        emit("context_rejected", chars=len(observation))
        return ""
    emit("context_compacted", before=len(observation), after=len(first_line))
    return first_line


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("incident", choices=load_cases())
    parser.add_argument("--retry", action="store_true")
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()
    task = task_for(args.incident, load_cases()[args.incident])
    policy = ReplayPolicy()

    def emit(event, **details):
        print(json.dumps({"event": event, **details}), file=sys.stderr)

    action = policy.propose(task, None)
    if action != {"tool": "read_evidence", "incident": args.incident}:
        raise ValueError("unsupported read")
    observation = read_evidence(args.incident, args.retry, emit)
    if args.compact:
        observation = compact_evidence(observation, emit)
    print(json.dumps(policy.propose(task, observation), sort_keys=True))


if __name__ == "__main__":
    main()
```

## Run the module

```bash
python -m triage.worker INC-01 1
python -m triage.tools INC-05
python -m triage.tools INC-05 --retry
python -m triage.tools INC-08
python -m triage.tools INC-08 --compact
```

The worker prints the raw INC-01 evidence. On INC-05 with retry, tool_timeout records attempt 1, tool_read records attempt 2, and the final report has source obs-05. On INC-08 with compaction, context_compacted shows the retained character count below 256 and the report has source obs-08. The matching feature-off runs return unknown.

## Check your understanding

Find the retry loop's upper bound. Determine the maximum number of attempts and what happens on a nonzero child exit. Then explain why a tool timeout and a context rejection need different fixes. To inspect the context event separately from the result, run:

    python -m triage.tools INC-08 --compact > report.json 2> tool-events.jsonl

**If a healthy worker times out:** Check process startup and machine load. A deliberate change to the deadline must apply to every benchmark condition. Restore the reference value before comparing against the published offline results.

[Continue to Module 3](03-guard-trace.md)
