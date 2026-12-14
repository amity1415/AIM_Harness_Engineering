# Module 4: Durable execution (surviving a crash)

**Time:** about 75 minutes. **Video:** Module 4. **Files you'll create:** 2.

**Goal:** INC-11 stops halfway through. A **new process** finishes it **without reading the evidence again or repeating the first model call**.

### Before you start

- [ ] `python ../check.py 3` passes.
- [ ] The terminal prompt starts with `(.venv)` and ends in `learner-harness`.

### The ideas

- **States.** A run moves: start → **`ready`** (the observation is saved) → **`done`** (the report is saved). At each state, ask: what would I need to continue from here? At `ready`, the observation. At `done`, the report.
- **Commits survive exits.** When SQLite says a transaction is committed, it's on disk. The process can die a millisecond later and the data is still there. SQLite is built into Python, so there's nothing to install.
- **One owner at a time.** Two processes resuming the same run would both pay for the model call. A lock makes sure only one process can work in a run directory at a time.
- **The spec.** Each checkpoint records exactly what produced it: the incident, the variant, the model, and fingerprints of the data and the prompt. A different model must never finish another model's run.
- **Exactly-once is impossible.** If the model answers and we crash before saving `done`, we'll call it again. No harness can promise exactly-once remote calls. What it can promise is: no repeated **committed** work.

### New files this module

```text
learner-harness/triage/
├── store.py      (new)
└── run.py        (new)
```

---

## Step 4.1: `triage/store.py`

Create `triage/store.py` and type the blocks in order.

### Block 1: the table, and the error type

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
```

- One run, one row: `CHECK (id = 1)` means the table can never hold a second row.
- `CHECK (phase IN ('ready', 'done'))`: the database itself refuses any other phase.
- `spec` and `payload` are stored as JSON text.

### Block 2: the owner lock and the state database

```python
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
```

- `run_lock` opens a **separate** database, `owner.sqlite`, and starts a `BEGIN IMMEDIATE` transaction, which takes a write lock. `timeout=0` means: if someone else already owns this run, fail **immediately** instead of waiting.
- `open_store` opens `state.sqlite` and creates the table if needed.
- `@contextmanager` lets us use these with `with ...:`, so they always close properly.

### Block 3: save and load

```python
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

- `save`: `with db:` **commits** on success and rolls back on error. `INSERT OR REPLACE` overwrites the one row.
- `load`: no row → error; a different spec → error ("incident, configuration, benchmark or model changed"). If anything changed, we refuse to resume.

<details>
<summary><b>Show the complete <code>triage/store.py</code></b> (use it to compare, or if you get lost)</summary>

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

</details>

---

## Step 4.2: `triage/run.py`

The main command-line program from now on. It runs one incident with one **variant** (which harness features are switched on), and can pause and resume. Create `triage/run.py`.

### Block 1: imports, exit codes and variants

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
```

- Exit codes: `75` means **paused** (the standard "try again later" code), `3` denied, `4` state error, `5` run error, `6` unsafe. The benchmark in Module 5 relies on them.
- `FEATURES`: the four harness features. `VARIANTS` is the experiment design: `full` (everything), `baseline` (nothing) and four variants that each **remove exactly one** feature.

### Block 2: `execute`: directory rules

```python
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
```

- Resuming needs a variant with checkpoints and an existing directory.
- A fresh run creates the directory with `exist_ok=False`, so you can't start a run on top of an old one by accident.

### Block 3: `execute`: the spec

```python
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
```

This continues the same function (keep the 4-space indentation). The spec records the incident, variant, model identity, and SHA-256 fingerprints of the data and the prompt.

### Block 4: `execute`: the body

```python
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
```

Read this slowly; it's the heart of the module.

- Take the lock, open the trace and (if checkpoints are on) the store.
- **Resume:** load the phase. `done` → return the saved report straight away, with **no model call**. `ready` → reuse the saved observation, with **no new read**.
- **New run:** get the observation (Modules 2–3), save `ready`, and if `--pause-after-read` was given, stop here.
- Then generate the report and save `done`.

The slow, costly steps (model calls) happen **between** commits.

### Block 5: the command-line entry point

```python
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

- `--variant` (default `full`), `--run-dir` (required), `--model`.
- `--pause-after-read` and `--resume` can't be used together.
- Each type of failure maps to its own exit code.

<details>
<summary><b>Show the complete <code>triage/run.py</code></b> (use it to compare, or if you get lost)</summary>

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

</details>

---

## Step 4.3: Check your files

```bash
python ../check.py 4
```

Expected ending: `ALL CHECKS PASSED. Module 4 is complete.`

---

## Step 4.4: Run it: pause and resume INC-11

Run each command on its own. After each one, show its exit code: **`echo $?`** on macOS, **`$LASTEXITCODE`** on Windows.

**1. Start, and pause after the read**
```bash
python -m triage.run INC-11 --run-dir runs/recovery --pause-after-read
```
**Expected:** no output, exit code **75**. One model call, one read, `ready` saved, and the process exits. Check the saved phase (same command on Mac and Windows):

```bash
python -c "import sqlite3; print(sqlite3.connect('runs/recovery/state.sqlite').execute('SELECT phase FROM state').fetchone())"
```
**Expected:** `('ready',)`

**2. Try to resume with a different variant**
```bash
python -m triage.run INC-11 --variant no-retry --run-dir runs/recovery --resume
```
**Expected:** `State error: incident, configuration, benchmark or model changed`, exit code **4**. The harness won't mix settings.

**3. Resume properly, in a new process**
```bash
python -m triage.run INC-11 --run-dir runs/recovery --resume
```
**Expected (live):** `{"cause": "index_refresh_lag", "next_check": "review_index_lag", "source": "obs-11"}`, exit code **0**. It loaded `ready` and made one model call, for the report.

**4. Resume again**
```bash
python -m triage.run INC-11 --run-dir runs/recovery --resume
```
**Expected:** the same report, instantly, loaded from `done` with **no** model call.

### Check the evidence in the trace

| Check | macOS | Windows |
|---|---|---|
| Tool reads (expect **1**) | `grep -c tool_read runs/recovery/trace.jsonl` | `(Select-String tool_read runs\recovery\trace.jsonl).Count` |
| Model calls (expect **2**) | `grep -c model_call runs/recovery/trace.jsonl` | `(Select-String model_call runs\recovery\trace.jsonl).Count` |

One read and two model calls across four commands: nothing was repeated. Now open the trace in VS Code (same on both):

```bash
code runs/recovery/trace.jsonl
```

Compare the `pid` on the `run_started` line with the `pid` on the `checkpoint_loaded` lines. They're **different**: a different process finished the run.

> Optional: with the **SQLite Viewer** extension installed, click `runs/recovery/state.sqlite` in the Explorer to see the single saved row.

### Run it again from scratch

`runs/recovery` now exists, so a new `--pause-after-read` run will refuse with `State error: choose a new run directory`. Either use a new name (`runs/recovery-2`) or delete the old folder:

**macOS**
```bash
rm -rf runs/recovery
```

**Windows**
```powershell
Remove-Item -Recurse -Force runs\recovery
```

> **Offline:** add `--model replay-v1` to every `triage.run` command (including the resumes; a different model would be refused). The exit codes are the same, and there are no `model_call` lines in the trace.

---

## Step 4.5: Check your understanding

1. What happens if the process dies before the first checkpoint commits? *(Nothing was saved, so a fresh run is needed.)*
2. Why is the model ID part of the spec? *(A different model must not finish another model's run.)*
3. If the process crashed after the model answered but before `done` was saved, which call would be repeated? Why can't any harness promise exactly-once?

### Stuck?

- `python ../check.py 4 --diff` shows every difference from the reference.
- See [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
- Last resort, from inside `learner-harness`: `python ../../build_stage.py 4 .` (Mac) or `python ..\..\build_stage.py 4 .` (Windows).

**Next:** [Module 5: Evaluate and explain reliability](05-module-5-benchmark.md)
