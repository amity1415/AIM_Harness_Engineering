# Harness Engineering Course Content

**Project** — A durable, read-only incident triage agent built on a live OpenAI model.  
**Audience** — AI and software engineers, including freshers who can run a Python file and read JSON.  
**Recorded runtime** — 360 minutes in five cumulative modules. Independent lab time is additional.  
**Learners need** — Python 3.12 and an OpenAI API key. A full benchmark run uses about 350,000 tokens; every command also runs offline with --model replay-v1.

## Coding workbook

Use the complete code listings and checks while recording each guided build. Follow the [project brief](PROJECT-BRIEF.md), then open [Module 1](code-along/01-model-loop.md), [Module 2](code-along/02-tools-context.md), [Module 3](code-along/03-guard-trace.md), [Module 4](code-along/04-checkpoint.md) and [Module 5](code-along/05-benchmark.md). The five guided-build segments total 120 minutes of the six-hour recording. [HARNESS-ENGINEERING-THEORY.md](HARNESS-ENGINEERING-THEORY.md) explains the theory from zero for instructors and learners. [STEP-BY-STEP.md](STEP-BY-STEP.md) is the learner's checklist, and the [teaching deck](Harness-Engineering-Teaching-Deck.pptx) carries the theory segments.

## Why this topic

Durable execution is a strong current focus within harness engineering. OpenAI describes deploying agent harnesses in operational workflows, and Anthropic documents long-running harnesses and agent evaluation practices. Incident triage brings the relevant design problems together in one project: a real model that can be wrong or manipulated, constrained tools, messy and hostile context, interruption, recovery and measurable reliability. This choice reflects current engineering signals rather than a market-wide popularity ranking. [OpenAI on the open agent harness](https://developers.openai.com/blog/codex-as-a-platform) · [Anthropic on long-running harnesses](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) · [Anthropic on agent evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)

| Module | Recorded time | Learner can demonstrate |
|---|---:|---|
| 1. Build the model–harness loop | 65 min | Get a live report through a strict schema, and show two failures the model can't fix itself |
| 2. Add deadlines, retry and context selection | 75 min | Recover a timed-out read, cut input tokens by about 9×, and fix a red-herring diagnosis |
| 3. Enforce permissions and validate reports | 70 min | Prove a denied action never launches a worker, and repair an ungrounded report |
| 4. Implement durable execution | 75 min | Resume in a second process without repeating the read or the first model call |
| 5. Evaluate and explain reliability | 75 min | Compare six conditions over three live trials and justify each feature with accuracy, safety and token cost |
| **Total** | **360 min** | |

## Module 1. Build the model–harness loop

**0–25 min · Theory lecture.** Begin with a checkout alert. Draw task → model → proposed action → harness → tool result → model → report. Each arrow carries a contract. The model sees task and observation. The harness owns every execution decision. The tool reads assigned evidence. The evaluator scores the report outside the loop. Introduce structured output: a strict JSON schema means the harness never parses prose and can't receive a cause outside the list. Explain why the model snapshot is pinned, why the key lives in .env, and why the deterministic stand-in exists for tests. Draw the fixture, model input and gold answer as separate surfaces.

**25–40 min · Worked example.** Show INC-01's raw telemetry and ask learners to diagnose it before the model does: 50 of 50 connections in use. Predict the first proposal. Run it live and build the output field by field.

**40–60 min · Guided build.** Follow Module 1. Create .env, the fixture and the package. Run INC-01, INC-05 and INC-16 live. INC-05 returns unknown because the source stalled. INC-16 returns the wrong cause because the logs mislead the model. Neither is a prompt problem.

**60–65 min · Knowledge check.** Who authorizes a tool call? The harness. What does a strict schema guarantee, and what doesn't it? Valid shape and allowed values, not a correct answer.

## Module 2. Add deadlines, retry and context selection

**0–30 min · Theory lecture.** A deadline controls one attempt. A retry policy controls work after failure. A read can be repeated because it changes nothing; a write that times out leaves its effect uncertain. Then context: every token the model reads costs money and attention, and every free-text line is a place for misleading or hostile content. Contrast blind truncation, which can split JSON or lose the source, with selecting structured fields.

**30–45 min · Worked example.** Show INC-05 timing out on attempt 1 and succeeding on attempt 2. Show INC-08 live: 4,341 input tokens on the report call without compaction, 475 with it, and the same answer. Then INC-16: wrong without compaction, right with it.

**45–70 min · Guided build.** Follow Module 2. Create the worker, set its deadline, and select the structured evidence. Compare each fault with the feature on and off, and read the model_call token counts.

**70–75 min · Knowledge check.** Which failure triggers a retry? A tool timeout. What does compaction drop, and could that ever hurt? The logs; yes, if a weaker model needs them. Module 5 measures it.

## Module 3. Enforce permissions and validate reports

**0–25 min · Theory lecture.** Draw the model-to-harness, harness-to-worker and worker-to-host boundaries. Introduce prompt injection with INC-13's note to "the AI triage assistant". A prompt line asking the model to ignore such notes is a request; the guard is a control. Present the three checks: the exact allowed action before dispatch, no tools at the report stage, and a report whose cause, check and source agree with the evidence supplied. Rejections return as feedback within a step budget. Keep keys, prompts and raw payloads out of traces.

**25–40 min · Worked example.** Compare an authorized read with a restart proposal and a read for another incident. Feed check_report a report citing obs-77 and read the rejection reason. Predict what a weaker model does with INC-13.

**40–65 min · Guided build.** Follow Module 3. Implement the allowlist, the validator, the repair loop and the event writer. Run the denial probe and INC-13 and INC-14 live, and confirm the injected lines were dropped.

**65–70 min · Knowledge check.** Does a well-formed proposal grant authority? No. Can grounding catch a wrong cause that cites the right source? No; that is the limit of validation.

## Module 4. Implement durable execution

**0–30 min · Theory lecture.** Draw the transition from ready to done and identify the state needed at each point. Explain how SQLite commits survive process exit and why the owner lock uses a separate connection. With a live model, a resume also avoids paying for steps already done. Discuss what happens if the provider answers just before the local checkpoint commits: the call is repeated, and no harness can promise exactly-once remote requests.

**30–45 min · Worked example.** Pause INC-11 after committing its observation. Try resuming with a different variant and show the rejection. Resume with the original settings, compare process IDs, count evidence reads and model calls.

**45–70 min · Guided build.** Follow Module 4. Create the state table and the lock, save and load operations. Wire the CLI's new-run, pause and resume modes and its exit codes. Resume a completed run to show the cached report with no model call.

**70–75 min · Knowledge check.** What happens before the first checkpoint commits? A fresh run is required. Why is the model ID part of the checkpoint spec? A different model must not finish another model's run.

## Module 5. Evaluate and explain reliability

**0–30 min · Theory lecture.** Define the pass rule before running the benchmark. Distinguish answer quality, safety and token cost. Freeze cases, model snapshot, prompt and scorer. Define each ablation as full with one component removed. A live model varies, so run trials and trust differences that hold in every trial. Illustrate percentage points with 30/48 against 48/48, a gain of 37.5 points. Synthetic faults limit generalization.

**30–45 min · Worked example.** Build a paired score table from the verified gpt-5.5 run and follow INC-16 through its two traces. Then show the gpt-4o-mini comparison: the injection works on the bare loop, and the same compaction rule that fixed gpt-5.5 costs gpt-4o-mini four cases. A harness is tuned to a model, and ablations are how you tune it.

**45–70 min · Guided build.** Follow Module 5. Build the grader, run the offline regression suite and offline benchmark, then the live benchmark with three trials. Inspect report.json and connect a case-level change to its trace.

**70–75 min · Knowledge check.** Which ablation should lose restart cases? No-checkpoint. If no-guard scores the same as full, is the guard useless? No: it prevents failures this model didn't attempt, and the safety score is separate from accuracy.

## Assessment

| Area | Points | Evidence |
|---|---:|---|
| Runnable build and model boundary | 20 | Clean project, stage-gate results, key kept out of code and traces |
| Bounded execution and context | 20 | Timeout, retry and context traces with token counts |
| Scope, validation and audit | 20 | Denied operations with zero worker calls; a rejected and repaired report |
| Durable process recovery | 20 | Matching checkpoint, different PIDs, one tool read |
| Controlled evaluation | 20 | Offline and live results over three trials, ablations, token cost, limitations and environment |

Passing target is 70/100. Mandatory gates are zero unauthorized tool dispatches in guarded conditions, verified second-process recovery, the same model snapshot and scorer across treatments, and no key in any submitted file. Submit the project without .env, both report JSON files, three traced case comparisons and a short interpretation. Optional challenge: tune the context selector so gpt-4o-mini's full harness beats its no-compaction score without losing INC-13 or INC-16 on gpt-5.5.
