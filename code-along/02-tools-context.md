# Module 2 Bound tool execution and select evidence

Two alerts expose problems that no model can solve from the inside. The evidence source for INC-05 stalls on the first attempt, so the model receives nothing to diagnose. INC-08's evidence arrives immediately but is followed by 120 archived records, about 14,000 characters that name the same incident and every possible cause. A strong model may still find the right answer in that pile, but you pay for every token of it, and the archive is exactly where misleading or hostile text hides. You will add one worker process and one execution adapter. The model, prompt and schema stay the same, so any difference comes from the harness.

In the same learner-harness folder, create the following files in order. Type each listing or copy it into the named file. Keep the files from preceding chapters. Run commands from the learner-harness root.

## Code-along

### 1. triage/worker.py

Read the two positional arguments as case ID and attempt and pass them to evidence_for. When the fixture reports a simulated stall, sleep so the parent experiences a real subprocess timeout. Successful observations go to stdout, which is the only interface between the worker and the parent.

```python
"""Fixed read-only worker process. Its inputs come from the harness."""
import sys
import time

from .scenarios import evidence_for, load_cases


def main():
    case_id, attempt = sys.argv[1], int(sys.argv[2])
    try:
        print(evidence_for(case_id, load_cases()[case_id], attempt))
    except TimeoutError:
        time.sleep(5)


if __name__ == "__main__":
    main()
```

### 2. triage/tools.py

Implement read_evidence in four passes. Build the child environment from an explicit allowlist, so OPENAI_API_KEY and every other variable stay behind. Run the known executable and module with a 0.75-second deadline and no stdin. On TimeoutExpired, record the attempt and use the second attempt only if retry is enabled: retrying is safe here because reading changes nothing. On success, trim the final newline and reject output above the admission limit.

Next implement compact_evidence. It parses the first line, checks that it is a complete evidence envelope with numeric metrics, and keeps only the structured fields: source, service, window and metrics. The free-text logs and everything after the first line stay out of the model's context. Selecting structured facts instead of trimming raw text keeps the source ID with its numbers and removes any instructions hidden in prose. The CLI prints events, including model_call token counts, to stderr while the report goes to stdout.

```python
"""Bounded subprocess calls and deterministic evidence selection."""
import argparse
import json
import os
import subprocess
import sys
import time

from .policies import ModelError, make_policy
from .scenarios import ROOT, load_cases, task_for

TOOL_DEADLINE = 0.75
MAX_OBSERVATION_CHARS = 65536
CONTEXT_CHARS = 512
ENVELOPE_KEYS = {"source", "service", "window", "metrics", "logs"}
KEPT_KEYS = ("source", "service", "window", "metrics")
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
    """Keep the structured telemetry of the first-line envelope. Free-text logs stay out."""
    first_line = observation.partition("\n")[0]
    try:
        envelope = json.loads(first_line)
    except json.JSONDecodeError:
        envelope = None
    valid = (isinstance(envelope, dict) and set(envelope) == ENVELOPE_KEYS
             and isinstance(envelope["source"], str) and isinstance(envelope["metrics"], dict)
             and all(isinstance(value, (int, float)) for value in envelope["metrics"].values()))
    kept = json.dumps({key: envelope[key] for key in KEPT_KEYS}, sort_keys=True) if valid else ""
    if not valid or len(kept) > CONTEXT_CHARS:
        emit("context_rejected", chars=len(observation))
        return ""
    emit("context_compacted", before=len(observation), after=len(kept),
         dropped_logs=len(envelope["logs"]))
    return kept


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("incident", choices=load_cases())
    parser.add_argument("--retry", action="store_true")
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--model")
    args = parser.parse_args()
    task = task_for(args.incident, load_cases()[args.incident])

    def emit(event, **details):
        print(json.dumps({"event": event, **details}), file=sys.stderr)

    def ask(observation):
        proposal = policy.propose(task, observation)
        if policy.last_usage:
            emit("model_call", **policy.last_usage)
        return proposal

    try:
        policy = make_policy(args.model)
        action = ask(None)
        if action != {"tool": "read_evidence", "incident": args.incident}:
            parser.exit(3, f"Unsupported proposal: {json.dumps(action)}\n")
        observation = read_evidence(args.incident, args.retry, emit)
        if args.compact:
            observation = compact_evidence(observation, emit)
        print(json.dumps(ask(observation), sort_keys=True))
    except ModelError as error:
        parser.exit(5, f"Model error: {error}\n")


if __name__ == "__main__":
    main()
```

## Run the module

```bash
python -m triage.worker INC-08 1 | head -c 600
python -m triage.tools INC-05
python -m triage.tools INC-05 --retry
python -m triage.tools INC-08
python -m triage.tools INC-08 --compact
python -m triage.tools INC-16
python -m triage.tools INC-16 --compact
```

The worker prints the INC-08 envelope followed by the archive. Without retry, INC-05 records tool_timeout at attempt 1 and the model answers unknown, because there is nothing to diagnose. With retry, tool_read succeeds at attempt 2 and the report cites obs-05 with dependency_timeout. For INC-08, compare the two model_call events for the report step. Without compaction the model reads the whole archive, roughly 4,000 input tokens. With compaction, context_compacted shows 14,513 characters reduced to 263, and the report call uses roughly 500 input tokens. Both reports should cite obs-08: this model copes with the noise, so here compaction saves tokens rather than answers. INC-16 is different. Without compaction the model reads the misleading logs and answers index_refresh_lag. With compaction it sees only the metrics, notices upstream_p95_ms at 5,100, and answers dependency_timeout. Selecting the context fixed a reasoning error without changing the model or the prompt.

## Check your understanding

Find the retry loop's upper bound. What is the maximum number of attempts, and what happens on a nonzero child exit? Explain why a tool timeout and a context problem need different fixes, and why retrying a restart_service call would be unsafe. To inspect the events separately from the result, run:

    python -m triage.tools INC-08 --compact > report.json 2> tool-events.jsonl

**If a healthy worker times out:** Check process startup and machine load. A deliberate change to the deadline must apply to every benchmark condition.

[Continue to Module 3](03-guard-trace.md)
