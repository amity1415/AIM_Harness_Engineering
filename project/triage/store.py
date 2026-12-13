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
