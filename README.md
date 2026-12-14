# Harness Engineering

Build a **durable incident triage agent** on a real OpenAI model. It reads synthetic telemetry and returns a cause, the observation it relied on and a next diagnostic check. Then improve its reliability and safety by changing how the agent runs, while holding the model, prompt and evaluation fixed.

**New to harness engineering?** Read [HARNESS-ENGINEERING-THEORY.md](HARNESS-ENGINEERING-THEORY.md) first: the theory from zero, with a glossary, common misunderstandings, check questions and a 30-minute teaching plan. Present it with [Harness-Engineering-Theory-Deck.pptx](Harness-Engineering-Theory-Deck.pptx): each section of the page is marked with its slide number. Then read [PROJECT-EXPLAINED.md](PROJECT-EXPLAINED.md): what every incident contains, what the model actually does and what each harness file adds.

**New to this? Start with [implementation/README.md](implementation/README.md):** a beginner, step-by-step guide that builds the whole project module by module in `implementation/learner-harness`, with macOS and Windows commands and a progress checker.

Start with the [project brief](PROJECT-BRIEF.md) and the [setup instructions](BUILD.md#prerequisites-and-setup). Then follow the five code-along chapters in order, or work through [STEP-BY-STEP.md](STEP-BY-STEP.md), a checklist with every command and its expected result. [WALKTHROUGH.md](WALKTHROUGH.md) shows a complete live run with screenshots.

| Chapter | Code you write |
|---|---|
| [01 Model loop](code-along/01-model-loop.md) | Telemetry fixture, OpenAI adapter with a strict schema, offline stand-in and baseline CLI |
| [02 Tool execution and context](code-along/02-tools-context.md) | Read-only worker, timeout and retry, structured context selection |
| [03 Permissions and traces](code-along/03-guard-trace.md) | Dispatch guard, report validation with repair, event hooks and trace-review skill |
| [04 Durable execution](code-along/04-checkpoint.md) | SQLite state, run lock, pause and resume |
| [05 Evaluation and ablations](code-along/05-benchmark.md) | Independent scorer, repeated live trials, token accounting and regression tests |

The [six-hour recording plan](COURSE.md) pairs each chapter with its theory and a worked example. The [video recording script](VIDEO-SCRIPT.md) gives the talk track for every theory segment, the order to type each file from scratch on camera, and the recommended IDE setup. The [high-level design](HLD.md) explains the architecture and the [low-level design](LLD.md) defines the interfaces. The [build guide](BUILD.md) gives a shorter route using the exact reference files. The finished project lives under project/. [Verified results](evidence/VERIFICATION.md) include live and offline reports and representative traces. A [teaching deck](Harness-Engineering-Teaching-Deck.pptx) covers the whole course.

## Run the finished reference

Use Python 3.12. No packages are needed. Put your OpenAI key in project/.env first:

    cd project
    cp .env.example .env        # then add your key after OPENAI_API_KEY=
    python -m triage.run INC-01 --run-dir runs/first
    python -m unittest discover -s tests -v
    python -m triage.benchmark --out runs/live-1 --trials 3

The first command prints a three-field JSON report. The tests run offline. The benchmark calls the model a few hundred times; see BUILD.md for timing and token use. Every command also accepts --model replay-v1, a deterministic offline stand-in that needs no key. Use a fresh run directory for each new run.
