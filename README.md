# Harness Engineering

Build a **durable incident triage agent** that reads synthetic observability data and returns a cause, source, and next diagnostic check. Improve reliability by changing how the agent runs while holding its model and evaluation fixed.

Start with the [project brief](PROJECT-BRIEF.md) and the [Python setup instructions](BUILD.md#prerequisites-and-setup). Then follow the five code-along chapters in order. Each chapter includes complete file listings, a walkthrough of the implementation, and commands with expected results.

| Chapter | Code you write |
|---|---|
| [01 Model loop](01-model-loop.md) | Incident fixture, task contract, replay policy and baseline CLI |
| [02 Tool execution and context](02-tools-context.md) | Read-only worker, timeout and retry, structured context selection |
| [03 Permissions and traces](03-guard-trace.md) | Dispatch guard, report validation, event hooks and trace-review skill |
| [04 Durable execution](04-checkpoint.md) | SQLite state, run lock, pause and resume |
| [05 Evaluation and ablations](05-benchmark.md) | Independent scorer, comparison runner and regression tests |

The [six-hour recording plan](COURSE.md) pairs each code-along with its theory and worked example. The [high-level design](HLD.md) explains the architecture and [low-level design](LLD.md) defines the interfaces. The [build guide](BUILD.md) also provides a shorter route using exact reference files. The completed project lives under project/. [Verified results](VERIFICATION.md) include an evaluation report and representative traces.

## Download and run the project

[Download the complete course and runnable project](Harness-Engineering-Incident-Triage.zip). Extract the archive to get the source tree and build helper.

### Run the finished reference

Use Python 3.12. No dependency installation is needed for the offline path. From the extracted Harness-Engineering directory:

    cd project
    python -m triage.run INC-01 --run-dir runs/first
    python -m unittest discover -s tests -v
    python -m triage.benchmark --out runs/benchmark

The first command outputs a three-field JSON report. Use a fresh run directory for each new run. See BUILD.md for a process-resume demonstration and optional live model configuration.
