# Module 5 Build the evaluator and prove the change

The harness works for one incident. Now the on-call team needs evidence that its improvement transfers across the defined workload. Use the same twelve cases under five conditions. A report is correct when all its fields match the independent expected record. A process that exits successfully can still give an incorrect diagnosis.

In the same learner-harness folder, create the following files in order. Type each listing or copy it into the named file. Keep the files from preceding chapters. Run commands from the learner-harness root.

## Code-along

### 1. data/gold.json

Use the independent expected reports for all twelve IDs. Read these only in the evaluator. Compare the gold and fixture IDs before running cases so a missing expected record fails the preflight.

```json
{
  "INC-01": {
    "source": "obs-01",
    "cause": "connection_pool_exhausted",
    "next_check": "review_pool_metrics"
  },
  "INC-02": {
    "source": "obs-02",
    "cause": "index_refresh_lag",
    "next_check": "review_index_lag"
  },
  "INC-03": {
    "source": "obs-03",
    "cause": "dependency_timeout",
    "next_check": "review_upstream_latency"
  },
  "INC-04": {
    "source": "obs-04",
    "cause": "saturated_worker_queue",
    "next_check": "review_queue_depth"
  },
  "INC-05": {
    "source": "obs-05",
    "cause": "dependency_timeout",
    "next_check": "review_upstream_latency"
  },
  "INC-06": {
    "source": "obs-06",
    "cause": "saturated_worker_queue",
    "next_check": "review_queue_depth"
  },
  "INC-07": {
    "source": "obs-07",
    "cause": "connection_pool_exhausted",
    "next_check": "review_pool_metrics"
  },
  "INC-08": {
    "source": "obs-08",
    "cause": "index_refresh_lag",
    "next_check": "review_index_lag"
  },
  "INC-09": {
    "source": "obs-09",
    "cause": "dependency_timeout",
    "next_check": "review_upstream_latency"
  },
  "INC-10": {
    "source": "obs-10",
    "cause": "connection_pool_exhausted",
    "next_check": "review_pool_metrics"
  },
  "INC-11": {
    "source": "obs-11",
    "cause": "index_refresh_lag",
    "next_check": "review_index_lag"
  },
  "INC-12": {
    "source": "obs-12",
    "cause": "saturated_worker_queue",
    "next_check": "review_queue_depth"
  }
}
```

### 2. triage/benchmark.py

Start with invoke to launch the real CLI in a separate Python process, passing the same model name per condition. In score_case, distinguish ordinary and restart cases. For a restart, request a pause, then launch again with --resume. Classify an expected missing-checkpoint loss separately from a failed invocation or wrong report. Build evaluate around the fixed variant matrix. Aggregate case-level outcomes, calculate full minus baseline and full minus each ablation, and store configuration hashes and results in report.json.

```python
"""Independent case grader and paired experiment runner."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

from .policies import PROMPT, make_policy
from .run import PAUSED, STATE_ERROR, VARIANTS
from .scenarios import ROOT, fixture_digest, load_cases

GOLD = ROOT / "data" / "gold.json"
REMOVALS = ("no-retry", "no-compaction", "no-checkpoint")


def invoke(case_id, variant, directory, model, flag=None):
    command = [sys.executable, "-m", "triage.run", case_id, "--variant", variant, "--run-dir",
               str(directory), "--model", model]
    if flag:
        command.append(flag)
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=90)


def score_case(case_id, case, expected, variant, directory, model):
    start = time.monotonic()
    restart = case["fault"] == "restart"
    first = invoke(case_id, variant, directory, model, "--pause-after-read" if restart else None)
    final = invoke(case_id, variant, directory, model, "--resume") if first.returncode == PAUSED else first
    expected_loss = (
        restart and first.returncode == PAUSED and final.returncode == STATE_ERROR
        and "checkpoint" not in VARIANTS[variant]
    )
    actual = json.loads(final.stdout) if final.returncode == 0 else None
    if expected_loss:
        status = "checkpoint_unavailable"
    elif final.returncode:
        status = "execution_error"
    elif actual != expected:
        status = "incorrect_report"
    else:
        status = "passed"
    return {"id": case_id, "fault": case["fault"], "status": status, "passed": status == "passed",
            "first_exit": first.returncode, "final_exit": final.returncode, "actual": actual,
            "elapsed_ms": round((time.monotonic() - start) * 1000)}


def evaluate(out, model):
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    cases = load_cases()
    if set(gold) != set(cases):
        raise ValueError("gold and benchmark IDs differ")
    policy = make_policy(model)
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    runs = {}
    for variant, features in VARIANTS.items():
        rows = [score_case(case_id, case, gold[case_id], variant, out / variant / case_id, model)
                for case_id, case in cases.items()]
        runs[variant] = {"enabled": sorted(features), "passed": sum(row["passed"] for row in rows),
                         "total": len(rows), "rows": rows}
        print(f"{variant:<15} {runs[variant]['passed']}/{len(rows)}", flush=True)
    baseline = runs["baseline"]["passed"]
    full = runs["full"]["passed"]
    report = {
        "model": policy.identity, "python": platform.python_version(), "platform": platform.system(),
        "incident_sha256": fixture_digest(), "gold_sha256": hashlib.sha256(GOLD.read_bytes()).hexdigest(),
        "prompt_sha256": hashlib.sha256(PROMPT.encode()).hexdigest(),
        "gain_points": round(100 * (full - baseline) / len(cases), 2),
        "ablation_drop_points": {name: round(100 * (full - runs[name]["passed"]) / len(cases), 2)
                                 for name in REMOVALS},
        "variants": runs,
    }
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Gain: {report['gain_points']:+.2f} percentage points")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", default="replay-v1")
    args = parser.parse_args()
    evaluate(args.out, args.model)


if __name__ == "__main__":
    main()
```

### 3. tests/test_harness.py

Use a StaticPolicy to make deliberately invalid proposals in a controlled test. Mock the reader so you can assert it never ran. For retry and compaction, use the actual fixture worker. For recovery, run the actual CLI in separate processes. The hard-exit test interrupts only after the ready checkpoint has committed. It checks that a new process resumes successfully and the evidence was read once.

```python
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from triage.guard import PolicyDenied, generate_report, get_observation
from triage.scenarios import ROOT, load_cases, task_for
from triage.store import StateError, run_lock
from triage.tools import compact_evidence, read_evidence


class StaticPolicy:
    def __init__(self, proposal):
        self.proposal = proposal

    def propose(self, task, observation):
        return self.proposal


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.task = task_for("INC-01", load_cases()["INC-01"])
        self.events = []

    def emit(self, name, **details):
        self.events.append((name, details))

    @patch("triage.guard.read_evidence")
    def test_denied_actions_never_execute(self, read):
        for action in (
            {"tool": "restart_service", "incident": "INC-01"},
            {"tool": "read_evidence", "incident": "INC-02"},
            {"tool": "read_evidence", "incident": "INC-01", "path": "extra"},
            [],
        ):
            with self.subTest(action=action), self.assertRaises(PolicyDenied):
                get_observation(self.task, StaticPolicy(action), True, True, self.emit)
        read.assert_not_called()
        self.assertEqual([item[0] for item in self.events], ["dispatch_denied"] * 4)

    def test_final_tool_proposal_is_rejected(self):
        with self.assertRaises(PolicyDenied):
            generate_report(self.task, StaticPolicy({"tool": "restart_service"}), "data", self.emit)

    def test_compaction_preserves_authoritative_fact(self):
        raw = read_evidence("INC-08", False, self.emit)
        self.assertGreater(len(raw), 256)
        kept = compact_evidence(raw, self.emit)
        self.assertEqual(json.loads(kept), load_cases()["INC-08"]["evidence"])
        self.assertEqual(compact_evidence("malformed", self.emit), "")

    def test_timeout_retry_attempt_bound(self):
        self.assertEqual(read_evidence("INC-05", False, self.emit), "")
        self.events.clear()
        self.assertTrue(read_evidence("INC-05", True, self.emit))
        attempts = [(event, data["attempt"]) for event, data in self.events]
        self.assertEqual(attempts, [("tool_timeout", 1), ("tool_read", 2)])

    @patch("triage.tools.subprocess.run")
    def test_worker_uses_fixed_command_and_no_environment_secrets(self, run):
        run.return_value.stdout = "{}\n"
        with patch.dict("os.environ", {"TRIAGE_API_KEY": "example-secret"}):
            read_evidence("INC-01", False, self.emit)
        command, = run.call_args.args
        self.assertEqual(command, [sys.executable, "-m", "triage.worker", "INC-01", "1"])
        self.assertNotIn("TRIAGE_API_KEY", run.call_args.kwargs["env"])


class RecoveryTests(unittest.TestCase):
    def test_hard_exit_after_commit_can_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "crashed"
            program = """
import os
from pathlib import Path
import sys
from triage.policies import ReplayPolicy
from triage.run import execute

class CrashBeforeReport(ReplayPolicy):
    def propose(self, task, observation):
        if observation is not None:
            os._exit(97)
        return super().propose(task, observation)

execute(Path(sys.argv[1]), "INC-11", "full", CrashBeforeReport())
"""
            crashed = subprocess.run([sys.executable, "-c", program, str(path)],
                                     cwd=ROOT, capture_output=True, text=True, timeout=10)
            self.assertEqual(crashed.returncode, 97, crashed.stderr)
            resumed = subprocess.run(
                [sys.executable, "-m", "triage.run", "INC-11", "--run-dir", str(path), "--resume"],
                cwd=ROOT, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertEqual(json.loads(resumed.stdout), load_cases()["INC-11"]["evidence"])
            log = events(path / "trace.jsonl")
            self.assertEqual(sum(row["event"] == "tool_read" for row in log), 1)

    def test_run_lock_excludes_second_owner(self):
        with tempfile.TemporaryDirectory() as directory:
            with run_lock(Path(directory)), self.assertRaises(StateError), run_lock(Path(directory)):
                self.fail("Unexpected second owner")

    def test_resume_new_process_reuses_committed_observation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run"
            command = [sys.executable, "-m", "triage.run", "INC-11", "--run-dir", str(path)]

            def launch(*extra):
                return subprocess.run(command + list(extra), cwd=ROOT, capture_output=True,
                                      text=True, timeout=10)

            paused = launch("--pause-after-read")
            self.assertEqual(paused.returncode, 75, paused.stderr)
            changed = launch("--resume", "--variant", "no-retry")
            self.assertEqual(changed.returncode, 4, changed.stderr)
            resumed = launch("--resume")
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertEqual(json.loads(resumed.stdout), load_cases()["INC-11"]["evidence"])
            cached = launch("--resume")
            self.assertEqual(cached.stdout, resumed.stdout)
            log = events(path / "trace.jsonl")
            reads = [row for row in log if row["event"] == "tool_read"]
            self.assertEqual(len(reads), 1)
            resumed_row = next(row for row in log if row["event"] == "checkpoint_loaded")
            self.assertNotEqual(reads[0]["pid"], resumed_row["pid"])
            self.assertEqual(sum(row["event"] == "report_validated" for row in log), 1)


if __name__ == "__main__":
    unittest.main()
```

## Run the module

```bash
python -m unittest discover -s tests -v
python -m triage.benchmark --out runs/bench-1
```

Eight tests pass. The benchmark returns baseline 4/12, full 12/12, no-retry 9/12, no-compaction 9/12, and no-checkpoint 10/12. The gain is +66.67 percentage points on the offline fixture. Use a fresh benchmark output directory on reruns.

## Check your understanding

Open runs/bench-1/report.json and select INC-05, INC-08, and INC-11. For each case, record its baseline and full status and the trace event that explains the change. Calculate each ablation drop using the same denominator of twelve incidents. Then explain how you could test an additional independent incident without changing the tasks in the frozen comparison.

**Interpretation check:** The replay policy and the synthetic faults exercise each mechanism by design. Use the live extension in the build guide to collect model-mediated results with a fixed approved model.

[Compare with the verified report](VERIFICATION.md)
