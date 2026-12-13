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
