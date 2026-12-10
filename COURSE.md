# Harness Engineering Course Content

**Project** — A durable, read-only incident triage agent.  
**Audience** — AI and software engineers, including freshers who can run a Python file and read JSON.  
**Recorded runtime** — 360 minutes in five cumulative modules. Independent lab time is additional.

## Coding workbook

Use the complete code listings and checks while recording each guided build. Follow the [project brief](PROJECT-BRIEF.md), then open [Module 1](01-model-loop.md), [Module 2](02-tools-context.md), [Module 3](03-guard-trace.md), [Module 4](04-checkpoint.md), and [Module 5](05-benchmark.md). The five guided-build segments total 120 minutes of the six-hour recording.

## Why this topic

Durable execution is a strong current focus within harness engineering. OpenAI describes deploying agent harnesses in operational workflows, and Anthropic documents long-running harnesses and agent evaluation practices. Incident triage brings the relevant design problems together in one project: constrained tools, messy context, interruption, recovery and measurable reliability. This choice reflects current engineering signals rather than a market-wide popularity ranking. [OpenAI on the open agent harness](https://developers.openai.com/blog/codex-as-a-platform) · [Anthropic on long-running harnesses](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) · [Anthropic on agent evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)

| Module | Recorded time | Learner can demonstrate |
|---|---:|---|
| 1. Build the model–harness loop | 65 min | Produce a report using a stable task and model contract |
| 2. Add deadlines, retry and context selection | 75 min | Recover a timed-out read and retain sourced evidence under a budget |
| 3. Enforce permissions and instrument the tool boundary | 70 min | Prove a denied action never launches a worker |
| 4. Implement durable execution | 75 min | Resume in a second process without repeating the read |
| 5. Evaluate and explain reliability | 75 min | Compare five conditions and justify which feature changed each outcome |
| **Total** | **360 min** | |

## Module 1. Build the model–harness loop

**0–25 min · Theory lecture.** Begin with a checkout alert. Draw task → policy → proposed action → harness → tool result → policy → report. Each arrow carries a contract. The model sees task and observation. The harness owns the execution decision. The tool reads assigned evidence. The evaluator scores the report outside the loop. Compare deterministic replay, which gives stable teaching examples, with a live model, which can vary between trials. Draw the fixture, model input and gold answer as separate surfaces. Explain how exposing labels to the model would invalidate the comparison.

**25–40 min · Worked example.** Give learners the task for INC-01. Ask them to predict the initial proposal and identify who chooses the incident scope. Reveal obs-01 and build the output JSON field by field. Distinguish evidence, diagnosis and proposed next check.

**40–60 min · Guided build.** Follow Module 1 of BUILD.md. Create the fixture and package. Run a healthy case, a timeout case and a noisy case. Inspect the replay adapter’s unknown answer.

**60–65 min · Knowledge check.** Who authorizes a tool call? The harness. Who checks the diagnosis against the label? The evaluator. Module exit is a valid INC-01 report.

## Module 2. Add deadlines, retry and context selection

**0–30 min · Theory lecture.** A deadline controls one attempt. A retry policy controls work after failure. Draw attempt 1 at 0.75 seconds, then attempt 2 after timeout. A read can be repeated here because it reads local fixtures. For a real write, a timeout leaves the effect uncertain and requires reconciliation or an idempotency mechanism. Differentiate captured size, retained evidence size and a real model’s tokenizer-specific budget. Show why cutting raw text at 256 characters can split a JSON field or lose provenance.

**30–45 min · Worked example.** Show INC-05 timing out on attempt 1 and returning evidence on attempt 2. Show INC-08’s source line and noisy suffix. Ask learners which part the model needs and why the source field survives.

**45–70 min · Guided build.** Follow Module 2. Create the worker process, set its deadline, and select compact evidence. Compare the two fault cases with the corresponding feature disabled. Show attempt numbers and retained lengths in the event output.

**70–75 min · Knowledge check.** Which failure triggers a retry? A tool timeout. What happens to malformed evidence? The selector rejects it and supplies an empty observation.

## Module 3. Enforce permissions and instrument the tool boundary

**0–25 min · Theory lecture.** Draw the model-to-harness, harness-to-worker and worker-to-host boundaries. The first validates proposals and scope. The second uses a fixed command and strips inherited credentials. The third relies on OS permissions and process isolation. Explain how AGENTS.md and skills guide decisions while the guard enforces operations. Pre-dispatch events show decisions. Post-dispatch events show tool outcome and elapsed time. Keep raw payloads and secrets out of diagnostic logs.

**25–40 min · Worked example.** Compare an authorized read with a restart proposal and a read for another incident. Ask learners to predict the output. Read the denial event and check that no evidence read took place.

**40–65 min · Guided build.** Follow Module 3. Implement the allowlist, final report validator and event writer. Run the allowed and denied cases. Use the trace-review skill manually and place OS isolation on the boundary diagram.

**65–70 min · Knowledge check.** Does a well-formed proposal grant authority? The guard also checks scope and allowed operations. Module exit is a denied action with no worker invocation.

## Module 4. Implement durable execution

**0–30 min · Theory lecture.** Draw the transition from ready to done and identify the state needed at each point. Explain how SQLite commits survive process exit and why the owner lock uses a separate connection. Show the difference between a saved report and its trace event. Discuss what can happen if a remote request succeeds immediately before the local checkpoint commits.

**30–45 min · Worked example.** Pause INC-11 after committing its observation. Try resuming with a different variant and show the rejection. Resume with the original settings, compare process IDs, and count evidence reads.

**45–70 min · Guided build.** Follow Module 4. Create the state table and operations for locking, saving and loading. Wire the CLI’s new-run, pause and resume modes. Resume a completed run to show the cached report.

**70–75 min · Knowledge check.** What happens before the first checkpoint commits? A fresh run is required. What happens if the final report is already committed? A matching resume can return it.

## Module 5. Evaluate and explain reliability

**0–30 min · Theory lecture.** Define the pass rule before running the benchmark. Distinguish answer quality, safety and elapsed time. Freeze cases, model, prompt and scorer. Define each ablation as full with one component removed. Illustrate percentage points by comparing 9/12 to 12/12, a gain of 25 points. Synthetic fault distributions and deterministic replay limit generalization. Use independent held-out cases and repeated live trials to investigate broader effects.

**30–45 min · Worked example.** Build a paired score table and follow a changed case through its trace. Distinguish lost checkpoint from incorrect diagnosis. Show how file hashes document experimental controls.

**45–70 min · Guided build.** Follow Module 5. Build the grader, run the regression suite and run all five treatments. Inspect report.json and connect a case-level change to the trace.

**70–75 min · Knowledge check.** Which ablation should lose restart cases? No-checkpoint. Can a flat live result pass? Yes, if the controls, safety gates, and evidence hold.

## Assessment

| Area | Points | Evidence |
|---|---:|---|
| Runnable build and model boundary | 20 | Clean project and stage-gate results |
| Bounded execution and context | 20 | Timeout, retry and context traces |
| Scope and audit | 20 | Denied operations with zero worker calls |
| Durable process recovery | 20 | Matching checkpoint, different PIDs and one tool read |
| Controlled evaluation | 20 | Paired results, ablations, limitations and environment details |

Passing target is 70/100. Mandatory gates are zero unauthorized tool dispatches, verified second-process recovery, and fixed model and scorer across treatments. Submit the project, report JSON, three traced case comparisons, and a short interpretation. A ten-percentage-point gain is an optional live challenge.
