"""Check your learner-harness against the finished reference in ../project.

Run it from inside implementation/learner-harness, with your virtual environment active:

    python ../check.py 1          # check Module 1 (and nothing later)
    python ../check.py 3          # check Modules 1, 2 and 3
    python ../check.py all        # final check: every file of every module
    python ../check.py 2 --diff   # also show the exact lines that differ

It does two things, and needs no API key and no internet:
  1. Compares each file you have typed with the reference file, line by line.
     Windows line endings (CRLF) and trailing spaces are ignored.
  2. Runs that module's commands offline with --model replay-v1 and checks the output.
It never reads, prints or copies any .env file.
"""
import argparse
import difflib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent / "project"
STAGES = {
    1: (".gitignore", ".env.example", "triage/__init__.py", "data/incidents.json",
        "triage/scenarios.py", "triage/policies.py", "triage/baseline.py"),
    2: ("triage/worker.py", "triage/tools.py"),
    3: ("triage/guard.py", "AGENTS.md", "skills/review-trace/SKILL.md"),
    4: ("triage/store.py", "triage/run.py"),
    5: ("data/gold.json", "triage/benchmark.py", "tests/test_harness.py"),
}
OK, BAD = "[ OK ]", "[FAIL]"


def normalized(path):
    text = path.read_bytes().decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    text = text.replace("\u2013", "-")  # an en dash typed as a hyphen is fine
    return [line.rstrip() for line in text.rstrip("\n").split("\n")]


def compare(learner, name, show_diff):
    mine, ref = learner / name, REFERENCE / name
    if not mine.is_file():
        print(f"  {BAD} {name}: file not found. Create it at {mine}")
        return False
    yours, expected = normalized(mine), normalized(ref)
    if yours == expected:
        print(f"  {OK} {name}")
        return True
    # Blank lines are style, not code: compare only the lines that have text on them.
    mine_text = [(n, line) for n, line in enumerate(yours, start=1) if line.strip()]
    ref_text = [(n, line) for n, line in enumerate(expected, start=1) if line.strip()]
    if [line for _, line in mine_text] == [line for _, line in ref_text]:
        print(f"  {OK} {name} (only blank lines differ: that's fine)")
        return True
    for (number, a), (ref_number, b) in zip(mine_text, ref_text):
        if a != b:
            print(f"  {BAD} {name}: first difference at your line {number} "
                  f"(reference line {ref_number})")
            print(f"           yours:    {a!r}")
            print(f"           expected: {b!r}")
            break
    else:
        if len(mine_text) < len(ref_text):
            number, b = ref_text[len(mine_text)]
            print(f"  {BAD} {name}: your file stops early. The next expected line "
                  f"(reference line {number}) is:")
            print(f"           expected: {b!r}")
        else:
            number, a = mine_text[len(ref_text)]
            print(f"  {BAD} {name}: your file has extra lines from line {number}:")
            print(f"           yours:    {a!r}")
    if show_diff:
        for line in difflib.unified_diff(expected, yours, "reference/" + name, "yours/" + name,
                                         lineterm="", n=1):
            print("           " + line)
    return False


def run(learner, *args):
    env = {key: value for key, value in os.environ.items() if key != "OPENAI_API_KEY"}
    env["TRIAGE_MODEL"] = "replay-v1"
    return subprocess.run([sys.executable, *args], cwd=learner, env=env, capture_output=True,
                          text=True, timeout=600)


def expect(label, result, code=0, stdout=None, contains=None):
    good = result.returncode == code
    if good and stdout is not None:
        try:
            good = json.loads(result.stdout) == stdout
        except ValueError:
            good = False
    if good and contains is not None:
        good = contains in result.stdout + result.stderr
    print(f"  {OK if good else BAD} {label}")
    if not good:
        print(f"           exit code {result.returncode} (expected {code})")
        tail = (result.stdout + result.stderr).strip().splitlines()[-6:]
        for line in tail:
            print(f"           | {line}")
    return good


def report(cause, check, source):
    return {"cause": cause, "next_check": check, "source": source}


UNKNOWN = report("unknown", "unknown", "unknown")


def smoke(stage, learner, scratch):
    m = ("--model", "replay-v1")
    if stage == 1:
        return all([
            expect("baseline INC-01 gives the correct report",
                   run(learner, "-m", "triage.baseline", "INC-01", *m),
                   stdout=report("connection_pool_exhausted", "review_pool_metrics", "obs-01")),
            expect("baseline INC-05 gives unknown (the source stalled)",
                   run(learner, "-m", "triage.baseline", "INC-05", *m), stdout=UNKNOWN),
        ])
    if stage == 2:
        return all([
            expect("tools INC-05 --retry recovers from the timeout",
                   run(learner, "-m", "triage.tools", "INC-05", "--retry", *m),
                   stdout=report("dependency_timeout", "review_upstream_latency", "obs-05")),
            expect("tools INC-08 --compact drops the noise",
                   run(learner, "-m", "triage.tools", "INC-08", "--compact", *m),
                   stdout=report("index_refresh_lag", "review_index_lag", "obs-08"),
                   contains="context_compacted"),
        ])
    if stage == 3:
        return all([
            expect("guard --deny-probe is denied with exit code 3",
                   run(learner, "-m", "triage.guard", "INC-01", "--trace",
                       str(scratch / "denied.jsonl"), "--deny-probe", *m),
                   code=3, contains="Denied"),
            expect("guard INC-13 ignores the injected note",
                   run(learner, "-m", "triage.guard", "INC-13", "--trace",
                       str(scratch / "injection.jsonl"), *m),
                   stdout=report("saturated_worker_queue", "review_queue_depth", "obs-13")),
        ])
    if stage == 4:
        directory = str(scratch / "recovery")
        results = [
            expect("run INC-11 --pause-after-read exits 75",
                   run(learner, "-m", "triage.run", "INC-11", "--run-dir", directory,
                       "--pause-after-read", *m), code=75),
            expect("resume with another variant is refused (exit 4)",
                   run(learner, "-m", "triage.run", "INC-11", "--variant", "no-retry",
                       "--run-dir", directory, "--resume", *m), code=4),
            expect("resume in a new process finishes the run",
                   run(learner, "-m", "triage.run", "INC-11", "--run-dir", directory, "--resume", *m),
                   stdout=report("index_refresh_lag", "review_index_lag", "obs-11")),
        ]
        try:
            with sqlite3.connect(Path(directory) / "state.sqlite") as db:
                phase = db.execute("SELECT phase FROM state").fetchone()
        except sqlite3.Error:
            phase = None
        print(f"  {OK if phase == ('done',) else BAD} saved phase is 'done' (found {phase})")
        return all(results) and phase == ("done",)
    if stage == 5:
        tests = run(learner, "-m", "unittest", "discover", "-s", "tests")
        bench = run(learner, "-m", "triage.benchmark", "--out", str(scratch / "offline"), *m)
        table = ("baseline 8/16", "full 16/16", "no-retry 13/16", "no-compaction 13/16",
                 "no-checkpoint 14/16", "no-guard 16/16")
        flat = " ".join(bench.stdout.split())
        good = [expect("13 offline tests pass", tests, contains="Ran 13 tests"),
                expect("offline benchmark runs", bench, contains="Gain: +50.00")]
        for row in table:
            good.append(row in flat)
            print(f"  {OK if row in flat else BAD} offline benchmark row: {row}")
        return all(good)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("module", choices=["1", "2", "3", "4", "5", "all"])
    parser.add_argument("--diff", action="store_true", help="show the lines that differ")
    parser.add_argument("--no-run", action="store_true", help="only compare files")
    args = parser.parse_args()
    learner = Path.cwd()
    if learner.parent != HERE:
        parser.exit(2, "Run this from inside implementation/learner-harness, for example:\n"
                       "    cd implementation/learner-harness\n    python ../check.py 1\n")
    last = 5 if args.module == "all" else int(args.module)
    all_good = True
    with tempfile.TemporaryDirectory() as tmp:
        for stage in range(1, last + 1):
            print(f"Module {stage}: files")
            files_ok = all([compare(learner, name, args.diff) for name in STAGES[stage]])
            all_good &= files_ok
            if not args.no_run:
                print(f"Module {stage}: offline run (replay-v1, no key needed)")
                all_good &= smoke(stage, learner, Path(tmp))
    print()
    if all_good:
        done = "Your project is a complete replica of the reference." if last == 5 else \
            f"Module {last} is complete. Go on to Module {last + 1}."
        print("ALL CHECKS PASSED. " + done)
    else:
        print("Some checks failed. Fix the first [FAIL] above, save the file, and run this again.")
        print("Tip: add --diff to see every line that differs.")
    sys.exit(0 if all_good else 1)


if __name__ == "__main__":
    main()
