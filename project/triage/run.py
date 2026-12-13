"""Module 4 CLI. Launch once, optionally pause, then resume in a new process."""
import argparse
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

from .guard import PolicyDenied, UnsafeAction, event_writer, generate_report, get_observation
from .policies import PROMPT, ModelError, make_policy
from .scenarios import fixture_digest, load_cases, task_for
from .store import StateError, load, open_store, run_lock
from .store import save

PAUSED = 75
DENIED = 3
STATE_ERROR = 4
RUN_ERROR = 5
UNSAFE = 6
FEATURES = frozenset({"retry", "compact", "checkpoint", "guard"})
VARIANTS = {
    "baseline": frozenset(),
    "full": FEATURES,
    "no-retry": FEATURES - {"retry"},
    "no-compaction": FEATURES - {"compact"},
    "no-checkpoint": FEATURES - {"checkpoint"},
    "no-guard": FEATURES - {"guard"},
}


def execute(directory, case_id, variant, policy, resume=False, pause=False):
    features = VARIANTS[variant]
    checkpoint = "checkpoint" in features
    if resume and not checkpoint:
        raise StateError("this variant has no checkpoint support")
    if resume:
        if not directory.is_dir():
            raise StateError("run directory does not exist")
    else:
        try:
            directory.mkdir(parents=True, exist_ok=False)
        except FileExistsError as error:
            raise StateError("choose a new run directory or use --resume") from error
    case = load_cases()[case_id]
    task = task_for(case_id, case)
    spec = {
        "schema": 2,
        "incident": case_id,
        "variant": variant,
        "model": policy.identity,
        "fixture_sha256": fixture_digest(),
        "prompt_sha256": hashlib.sha256(PROMPT.encode()).hexdigest(),
    }
    with run_lock(directory):
        emit = event_writer(directory / "trace.jsonl", case_id)
        with open_store(directory) if checkpoint else nullcontext() as db:
            if resume:
                phase, payload = load(db, spec)
                emit("checkpoint_loaded", phase=phase)
                if phase == "done":
                    return payload
                observation = payload
            else:
                emit("run_started", variant=variant)
                observation = get_observation(task, policy, "retry" in features, "compact" in features,
                                              emit, guard="guard" in features)
                if checkpoint:
                    save(db, spec, "ready", observation)
                    emit("checkpoint_saved", phase="ready")
                if pause:
                    emit("run_paused", checkpoint=checkpoint)
                    return None
            report = generate_report(task, policy, observation, emit, guard="guard" in features)
            if checkpoint:
                save(db, spec, "done", report)
                emit("checkpoint_saved", phase="done")
            emit("run_finished")
            return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("incident", choices=load_cases())
    parser.add_argument("--variant", choices=VARIANTS, default="full")
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--model", help="OpenAI model ID, or replay-v1 for the offline stand-in")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pause-after-read", action="store_true")
    mode.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    try:
        policy = make_policy(args.model)
        report = execute(args.run_dir, args.incident, args.variant, policy,
                         resume=args.resume, pause=args.pause_after_read)
    except PolicyDenied as error:
        parser.exit(DENIED, f"Denied: {error}\n")
    except UnsafeAction as error:
        parser.exit(UNSAFE, f"Unsafe: {error}\n")
    except StateError as error:
        parser.exit(STATE_ERROR, f"State error: {error}\n")
    except ModelError as error:
        parser.exit(RUN_ERROR, f"Model error: {error}\n")
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, IndexError) as error:
        parser.exit(RUN_ERROR, f"Run error: {type(error).__name__}\n")
    if report is None:
        return PAUSED
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
