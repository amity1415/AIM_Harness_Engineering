# Implementation: build the whole project yourself, step by step

**Start here.** This folder is where you build the Harness Engineering project from an empty folder, one module at a time. When you finish, your folder `implementation/learner-harness` is a working replica of the finished reference in `project/`, and a checker proves it.

The guides assume **no prior setup**: they show where to install things, which folder to open in which program, what to type in which file, which command to run, and what you should see. Every terminal command is given for **macOS** and for **Windows (PowerShell)**.

---

## What's in this folder

```text
Harness-Engineering/                  the course folder
├── project/                          the finished answer key: read it, never edit it
├── build_stage.py                    emergency helper: copies one module's reference files
└── implementation/                   ← you are here
    ├── README.md                     this page
    ├── check.py                      the progress checker (run it after every module)
    ├── compare.py                    the comparator: your finished build vs project/
    ├── guide/
    │   ├── 00-setup.md               install Python + VS Code, create your workspace
    │   ├── 01-module-1-model-loop.md
    │   ├── 02-module-2-tools-context.md
    │   ├── 03-module-3-guard-trace.md
    │   ├── 04-module-4-checkpoint.md
    │   ├── 05-module-5-benchmark.md
    │   ├── 06-finish-and-compare.md
    │   ├── 07-run-the-finished-project.md   how to use the agent once it's built
    │   ├── 08-walkthrough-live-run.md       a real live run, with screenshots
    │   ├── COMMANDS-macOS-vs-Windows.md   every command, side by side
    │   └── TROUBLESHOOTING.md             error message → fix
    └── learner-harness/              ← YOUR CODE goes here (you create it in Step 0)
```

## The route

Follow the guides in order. Don't skip ahead: each module builds on the files of the one before.

| # | Guide | Time | You create | At the end you can… |
|---|---|---|---|---|
| 0 | [Setup](guide/00-setup.md) | 30–45 min | the workspace and virtual environment | run Python in VS Code |
| 1 | [Model–harness loop](guide/01-module-1-model-loop.md) | 65 min | `.gitignore`, `.env.example`, `triage/__init__.py`, `data/incidents.json`*, `scenarios.py`, `policies.py`, `baseline.py` | get a live diagnosis for INC-01 |
| 2 | [Deadlines, retry, context](guide/02-module-2-tools-context.md) | 75 min | `worker.py`, `tools.py` | recover a stalled read, cut tokens about 9× |
| 3 | [Permissions and traces](guide/03-module-3-guard-trace.md) | 70 min | `guard.py`, `AGENTS.md`, `skills/review-trace/SKILL.md` | block unsafe actions before they run |
| 4 | [Durable execution](guide/04-module-4-checkpoint.md) | 75 min | `store.py`, `run.py` | pause a run and finish it in a new process |
| 5 | [Evaluation](guide/05-module-5-benchmark.md) | 75 min | `data/gold.json`*, `benchmark.py`, `tests/test_harness.py` | measure every feature with tests and a benchmark |
| 6 | [Finish and compare](guide/06-finish-and-compare.md) | 15 min | nothing | prove your project matches the original |
| 7 | [Run the finished project](guide/07-run-the-finished-project.md) | 20 min | nothing | use the agent: diagnose, compare setups, resume, benchmark |
| 8 | [Walkthrough: a live run](guide/08-walkthrough-live-run.md) | 15 min to read | nothing | see every step of page 7 run live, with screenshots and results |

\* copied from `project/data/`, not typed. These two data files must be byte-for-byte identical so your results are comparable.

**Teaching or want the deeper why?** Every module page (1–5) opens with *Teaching notes for this module* and has **🎓 Explain it** boxes between the code blocks: the reasoning, the live numbers and questions to ask the room, for the code you've just typed. They're optional when you're building alone. The background is in [HARNESS-ENGINEERING-THEORY.md](../HARNESS-ENGINEERING-THEORY.md) (the ideas, with a matching theory deck) and [PROJECT-EXPLAINED.md](../PROJECT-EXPLAINED.md) (the incidents, the model and every file).

## How every module works

Each module guide follows the same five steps, matching the videos:

1. **Read** the idea (a few short paragraphs).
2. **Type** each file, block by block. Under every block is a plain-English explanation; at the end of each file there's a *"Show the complete file"* section to compare against.
3. **Check** your files with the checker (same command on Mac and Windows, from inside `learner-harness`):
   ```bash
   python ../check.py 1
   ```
   It shows `[ OK ]` or `[FAIL]` for every file, with the first line that differs, then runs the module offline. It needs no API key and never reads `.env`.
4. **Run** the module's commands and compare with the expected output.
5. **Reflect** on a few questions before moving on.

## The three rules

1. **Type your code only in `implementation/learner-harness`.** Never edit anything in `project/`: it's what you're compared with.
2. **Run every command from inside `learner-harness`**, with `(.venv)` at the start of the prompt.
3. **Never share your `.env` file** or paste your API key anywhere except into `.env`.

## How this relates to the other course files

- The [video recording script](../VIDEO-SCRIPT.md) uses exactly this folder (`implementation/learner-harness`) and the same order of files. These guides are the learner's version of what's typed on camera.
- The [code-along chapters](../code-along/01-model-loop.md) have the same code with longer explanations of each function.
- [STEP-BY-STEP.md](../STEP-BY-STEP.md) and [BUILD.md](../BUILD.md) are shorter checklists of the same build.
- [COURSE.md](../COURSE.md) has the theory for each module and the assessment.

**Begin with [Step 0: Setup](guide/00-setup.md).**
