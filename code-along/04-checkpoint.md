# Module 4 Resume in a new process

INC-11 has already been read, but the process exits before it gives the engineer a report. A restart should reuse the committed observation instead of reading the source again. With a live model there is a second reason: every repeated step costs time and tokens. The new process checks that it is resuming the same incident, harness variant, fixture, prompt and model before it continues.

In the same learner-harness folder, create the following files in order. Type each listing or copy it into the named file. Keep the files from preceding chapters. Run commands from the learner-harness root.

## Code-along

### 1. triage/store.py

Create the singleton state table. Build run_lock using a separate SQLite file and BEGIN IMMEDIATE. That separate connection keeps one owner active while checkpoint writes commit in state.sqlite. Implement save as a bound INSERT OR REPLACE inside a transaction. Implement load as a read followed by an exact comparison of the saved run spec. Decode the payload only after the spec passes.

```python
"""Single-owner run directory and transactional state."""
from contextlib import contextmanager, closing
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    spec TEXT NOT NULL,
    phase TEXT NOT NULL CHECK (phase IN ('ready', 'done')),
    payload TEXT NOT NULL
)
"""


class StateError(ValueError):
    pass


@contextmanager
def run_lock(directory):
    # A separate SQLite transaction holds the lock while checkpoints commit.
    with closing(sqlite3.connect(directory / "owner.sqlite", timeout=0)) as lock:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as error:
            raise StateError("run directory busy or unwritable") from error
        yield


@contextmanager
def open_store(directory):
    with closing(sqlite3.connect(directory / "state.sqlite")) as db:
        db.execute(SCHEMA)
        yield db


def save(db, spec, phase, payload):
    with db:
        db.execute("INSERT OR REPLACE INTO state VALUES (1, ?, ?, ?)",
                   (json.dumps(spec, sort_keys=True), phase, json.dumps(payload)))


def load(db, spec):
    row = db.execute("SELECT spec, phase, payload FROM state WHERE id=1").fetchone()
    if row is None:
        raise StateError("no committed checkpoint")
    if json.loads(row[0]) != spec:
        raise StateError("incident, configuration, benchmark or model changed")
    return row[1], json.loads(row[2])
```

### 2. triage/run.py

First define the four features and the six variants: baseline with none, full with all, and one ablation per feature. In execute, choose a fresh directory for a new run and require an existing directory when resuming. Capture the reproducibility spec, including the model identity, before opening the run. Inside the lock, branch once on resume. A ready checkpoint returns the saved observation. A done checkpoint returns the cached report without calling the model. In a fresh run, obtain evidence, commit ready if enabled, and stop early when a pause was requested. Generate and validate the report, commit done, and return it. In main, expose pause and resume as mutually exclusive flags and map each failure to its own exit code: 3 denied, 4 state mismatch, 5 run or model error, 6 unsafe action, 75 paused.

```python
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
```

## Run the module

```bash
python -m triage.run INC-11 --run-dir runs/recovery --pause-after-read
python -m triage.run INC-11 --variant no-retry --run-dir runs/recovery --resume
python -m triage.run INC-11 --run-dir runs/recovery --resume
python -m triage.run INC-11 --run-dir runs/recovery --resume
```

Run each command on its own. The first makes one model call, reads the evidence, commits ready and exits 75. The second exits 4 because the variant differs. The third starts a new process, loads ready, makes one model call for the report and prints the obs-11 report: index_refresh_lag and review_index_lag. The fourth returns the same report from the done checkpoint with no model call at all. The trace has one tool_read across all four commands, checkpoint_loaded appears under a different PID, and there are exactly two model_call events.

## Check your understanding

After pausing and before resuming, inspect only the saved phase in SQLite:

    python -c "import sqlite3; print(sqlite3.connect('runs/recovery/state.sqlite').execute('SELECT phase FROM state').fetchone())"

It should print ('ready',). After a successful resume it prints ('done',). Count the model_call events in runs/recovery/trace.jsonl. If the process had crashed after the provider answered but before done was committed, how many report calls would you pay for, and why can't the harness promise exactly one?

[Continue to Module 5](05-benchmark.md)
