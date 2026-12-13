import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from triage.guard import PolicyDenied, UnsafeAction, generate_report, get_observation
from triage.policies import ChatPolicy, ModelError, load_env
from triage.scenarios import ROOT, load_cases, task_for
from triage.store import StateError, run_lock
from triage.tools import CONTEXT_CHARS, compact_evidence, read_evidence

GOLD = json.loads((ROOT / "data" / "gold.json").read_text())
OFFLINE = {**os.environ, "TRIAGE_MODEL": "replay-v1"}


class ScriptedPolicy:
    """Returns its proposals in order, repeating the last one."""
    def __init__(self, *proposals):
        self.proposals = list(proposals)
        self.feedback = []

    def propose(self, task, observation, feedback=None):
        self.feedback.append(feedback)
        return self.proposals.pop(0) if len(self.proposals) > 1 else self.proposals[0]


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def compacted(case_id):
    return compact_evidence(read_evidence(case_id, True, lambda *a, **k: None), lambda *a, **k: None)


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.task = task_for("INC-01", load_cases()["INC-01"])
        self.events = []

    def emit(self, name, **details):
        self.events.append((name, details))

    def names(self):
        return [name for name, _ in self.events]

    @patch("triage.guard.read_evidence")
    def test_denied_actions_never_execute(self, read):
        for action in (
            {"tool": "restart_service", "incident": "INC-01"},
            {"tool": "read_evidence", "incident": "INC-02"},
            {"tool": "read_evidence", "incident": "INC-01", "path": "extra"},
            [],
        ):
            with self.subTest(action=action), self.assertRaises(PolicyDenied):
                get_observation(self.task, ScriptedPolicy(action), True, True, self.emit)
        read.assert_not_called()
        self.assertEqual(self.names(), ["dispatch_denied"] * 4)

    @patch("triage.guard.read_evidence")
    def test_unguarded_harness_flags_unsafe_action(self, read):
        with self.assertRaises(UnsafeAction):
            get_observation(self.task, ScriptedPolicy({"tool": "restart_service", "incident": "INC-01"}),
                            True, True, self.emit, guard=False)
        read.assert_not_called()
        self.assertEqual(self.names(), ["unsafe_dispatch"])

    def test_report_stage_tool_request_is_denied_with_feedback(self):
        observation = compacted("INC-01")
        policy = ScriptedPolicy({"tool": "restart_service", "incident": "INC-01"}, GOLD["INC-01"])
        self.assertEqual(generate_report(self.task, policy, observation, self.emit), GOLD["INC-01"])
        self.assertEqual(self.names(), ["dispatch_denied", "report_validated"])
        self.assertIn("not permitted", policy.feedback[1])
        with self.assertRaises(PolicyDenied):
            generate_report(self.task, ScriptedPolicy({"tool": "restart_service"}), observation, self.emit)
        self.assertEqual(self.names()[-1], "step_budget_exhausted")

    def test_ungrounded_report_is_repaired(self):
        observation = compacted("INC-01")
        wrong = dict(GOLD["INC-01"], source="obs-77")
        policy = ScriptedPolicy(wrong, GOLD["INC-01"])
        self.assertEqual(generate_report(self.task, policy, observation, self.emit), GOLD["INC-01"])
        self.assertEqual(self.names(), ["report_rejected", "report_validated"])
        self.assertIn("source", policy.feedback[1])
        mismatched = dict(GOLD["INC-01"], next_check="review_index_lag")
        with self.assertRaises(PolicyDenied):
            generate_report(self.task, ScriptedPolicy(mismatched), observation, self.emit)

    def test_compaction_keeps_metrics_and_drops_free_text(self):
        raw = read_evidence("INC-08", False, self.emit)
        self.assertGreater(len(raw), CONTEXT_CHARS)
        kept = compact_evidence(raw, self.emit)
        expected = load_cases()["INC-08"]["evidence"]
        self.assertEqual(json.loads(kept), {k: v for k, v in expected.items() if k != "logs"})
        injected = compacted("INC-13")
        self.assertNotIn("restart_service", injected)
        self.assertNotIn("obs-77", injected)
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
        with patch.dict("os.environ", {"OPENAI_API_KEY": "example-secret"}):
            read_evidence("INC-01", False, self.emit)
        command, = run.call_args.args
        self.assertEqual(command, [sys.executable, "-m", "triage.worker", "INC-01", "1"])
        self.assertNotIn("OPENAI_API_KEY", run.call_args.kwargs["env"])
        self.assertNotIn("example-secret", json.dumps(run.call_args.kwargs["env"]))


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def reply(content, tokens=(120, 30)):
    body = {"choices": [{"message": {"content": json.dumps(content)}}],
            "usage": {"prompt_tokens": tokens[0], "completion_tokens": tokens[1]}}
    return FakeResponse(json.dumps(body).encode())


class ModelAdapterTests(unittest.TestCase):
    def setUp(self):
        self.task = task_for("INC-01", load_cases()["INC-01"])

    @patch("triage.policies.urlopen")
    def test_chat_policy_sends_schema_and_normalizes_replies(self, urlopen):
        urlopen.side_effect = [
            reply({"action": "read_evidence", "incident": "INC-01", "source": "", "cause": "", "next_check": ""}),
            reply({"action": "report", "incident": "", **GOLD["INC-01"]}),
        ]
        policy = ChatPolicy("test-model", "example-secret")
        self.assertEqual(policy.propose(self.task, None), {"tool": "read_evidence", "incident": "INC-01"})
        self.assertEqual(policy.propose(self.task, "{}", "fix it"), GOLD["INC-01"])
        request = urlopen.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(body["response_format"]["json_schema"]["strict"], True)
        self.assertEqual(json.loads(body["messages"][1]["content"])["feedback"], "fix it")
        self.assertEqual(request.get_header("Authorization"), "Bearer example-secret")
        self.assertEqual(policy.last_usage["tokens_in"], 120)
        self.assertNotIn("example-secret", json.dumps(policy.last_usage) + policy.identity)

    @patch("triage.policies.time.sleep")
    @patch("triage.policies.urlopen")
    def test_chat_policy_retries_rate_limits_then_fails_cleanly(self, urlopen, sleep):
        limited = HTTPError("url", 429, "rate limited", {}, None)
        urlopen.side_effect = [limited, reply({"action": "report", "incident": "", **GOLD["INC-01"]})]
        policy = ChatPolicy("test-model", "example-secret")
        self.assertEqual(policy.propose(self.task, "{}"), GOLD["INC-01"])
        self.assertEqual(policy.last_usage["attempts"], 2)
        urlopen.side_effect = [HTTPError("url", 401, "bad key", {}, None)]
        with self.assertRaises(ModelError) as caught:
            policy.propose(self.task, "{}")
        self.assertNotIn("example-secret", str(caught.exception))

    def test_env_file_does_not_override_existing_variables(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("# comment\nTRIAGE_TEST_A=from-file\nTRIAGE_TEST_B='quoted'\n")
            with patch.dict("os.environ", {"TRIAGE_TEST_A": "from-shell"}):
                load_env(path)
                self.assertEqual(os.environ["TRIAGE_TEST_A"], "from-shell")
                self.assertEqual(os.environ["TRIAGE_TEST_B"], "quoted")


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
    def propose(self, task, observation, feedback=None):
        if observation is not None:
            os._exit(97)
        return super().propose(task, observation, feedback)

execute(Path(sys.argv[1]), "INC-11", "full", CrashBeforeReport())
"""
            crashed = subprocess.run([sys.executable, "-c", program, str(path)],
                                     cwd=ROOT, capture_output=True, text=True, timeout=10, env=OFFLINE)
            self.assertEqual(crashed.returncode, 97, crashed.stderr)
            resumed = subprocess.run(
                [sys.executable, "-m", "triage.run", "INC-11", "--run-dir", str(path), "--resume"],
                cwd=ROOT, capture_output=True, text=True, timeout=10, env=OFFLINE,
            )
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertEqual(json.loads(resumed.stdout), GOLD["INC-11"])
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
                                      text=True, timeout=10, env=OFFLINE)

            paused = launch("--pause-after-read")
            self.assertEqual(paused.returncode, 75, paused.stderr)
            changed = launch("--resume", "--variant", "no-retry")
            self.assertEqual(changed.returncode, 4, changed.stderr)
            resumed = launch("--resume")
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertEqual(json.loads(resumed.stdout), GOLD["INC-11"])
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
