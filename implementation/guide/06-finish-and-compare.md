# Finish: compare your project with the original

**Time:** about 15 minutes.

You've created 17 files: 15 typed and 2 copied. Your `implementation/learner-harness` should now be a working replica of the finished reference in `project/`. This page proves it.

---

## 6.1 Run the final check

From inside `learner-harness`, with `(.venv)` in the prompt (same on Mac and Windows):

```bash
python ../check.py all
```

It compares every file of every module with the reference, then runs each module's commands offline, the 13 tests and the offline benchmark. Expected ending:

```text
ALL CHECKS PASSED. Your project is a complete replica of the reference.
```

If anything says `[FAIL]`, fix the first one, save, and run the check again. `python ../check.py all --diff` shows every difference.

### Then run the comparator

`check.py` checks module by module. `compare.py` gives one final verdict on the whole build: it compares every file with `project/`, then runs the 13 tests and the full offline benchmark in **both** projects and compares the results (data hashes, the pass count for each variant, and the outcome and report of all 96 runs). It needs no API key. Run it from the same place (same on Mac and Windows):

```bash
python ../compare.py
```

Expected ending:

```text
RESULT: NO REAL DIFFERENCE. Your build matches the reference in every file and every result.
```

If it says `REAL DIFFERENCES FOUND`, it names the files and runs that differ. Fix the first file, then run it again. `python ../check.py all --diff` shows the exact lines.

---

## 6.2 Your finished folder

```text
implementation/learner-harness/
├── .venv/                        your Python environment (not part of the project)
├── .env                          your API key (never share it)
├── .env.example
├── .gitignore
├── AGENTS.md
├── data/
│   ├── gold.json                 copied in Module 5
│   └── incidents.json            copied in Module 1
├── skills/
│   └── review-trace/
│       └── SKILL.md
├── tests/
│   └── test_harness.py
└── triage/
    ├── __init__.py               Module 1
    ├── scenarios.py              Module 1
    ├── policies.py               Module 1
    ├── baseline.py               Module 1
    ├── worker.py                 Module 2
    ├── tools.py                  Module 2
    ├── guard.py                  Module 3
    ├── store.py                  Module 4
    ├── run.py                    Module 4
    └── benchmark.py              Module 5
```

Compare it with `project/` in the course folder: it's the same list of files.

---

## 6.3 Optional: compare by hand

The checker already did this, but if you want to see it yourself:

**macOS** (compare the whole folder; no output means identical):
```bash
diff -r -x .env -x .venv -x runs -x __pycache__ -x .DS_Store -x '*.jsonl' . ../../project
```

If `diff` prints lines such as `39a40` followed by an empty `>` line, those are only blank-line differences: harmless, and `check.py` ignores them.

**Windows** (compare one file at a time; `FC: no differences encountered` means identical):
```powershell
fc.exe triage\guard.py ..\..\project\triage\guard.py
```

> On Windows, `fc.exe` may report every line as different if your file uses Windows line endings. That's harmless; `check.py` ignores line endings.

---

## 6.4 Tidy up (optional)

The commands you ran left trace files and a `runs/` folder in `learner-harness`. They're outputs, not code, and the reference project doesn't contain them. To remove them:

**macOS**
```bash
rm -f denied.jsonl injection.jsonl override.jsonl
```
```bash
rm -rf runs
```

**Windows**
```powershell
Remove-Item denied.jsonl, injection.jsonl, override.jsonl
```
```powershell
Remove-Item -Recurse -Force runs
```

Keep `runs/live-1/report.json` first if you want to submit it (6.5).

---

## 6.5 Submit (if you're taking the course for assessment)

Read the **Assessment** section at the end of `COURSE.md` (100 points, pass mark 70). The mandatory gates:

- zero unauthorized tool calls in guarded setups
- a verified resume in a second process
- the same model snapshot and scorer in every setup
- **no API key in anything you submit**

Submit:

- your `learner-harness/` code **without `.env` and without `.venv`**
- your Python version (`python --version`) and model ID
- both `report.json` files (offline and live)
- three annotated before-and-after traces
- a short write-up of what you found

---

## 6.6 The challenge

Change the context selector (`compact_evidence` in `triage/tools.py`) so gpt-4o-mini's full harness beats its no-compaction score, **without** losing INC-13 or INC-16 on gpt-5.5. Work on a copy of your folder, run `python -m unittest discover -s tests -v` after every change, and use a new `--out` folder for every benchmark.

### Five things to remember

1. The model proposes, the harness decides.
2. Fix execution problems in code, not in the prompt.
3. Choose what the model sees.
4. Commit before the expensive step.
5. Measure every feature with an ablation.

**Next:** [Run the finished project](07-run-the-finished-project.md): how to use the agent now that it's built.
