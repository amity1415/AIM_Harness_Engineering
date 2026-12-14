# Harness Engineering: the theory

This page explains harness engineering from zero. Read it before teaching the theory parts of the course or before building Module 1. It assumes you can read a little Python and JSON, and nothing else. Every idea is tied to a real file in `project/` and to the 16 incidents learners work through, so you can point at the code while you explain it.

**Presenting with the deck.** This page goes with [Harness-Engineering-Theory-Deck.pptx](Harness-Engineering-Theory-Deck.pptx) (34 slides). Put the deck on one screen and this page on the other. Every section below starts with a **▶ Slide N** marker: when you reach that slide, read or explain that section. Each slide's speaker notes also hold a short read-out version.

| Slides | Section |
|---|---|
| 1–3 | Title, contents, [1. The one-sentence answer](#1-the-one-sentence-answer) |
| 4–6 | [2. What is an AI agent?](#2-first-what-is-an-ai-agent) |
| 7–9 | [3. What is a harness?](#3-what-is-a-harness) |
| 10–11 | [4. Why a better model is not enough](#4-why-a-better-model-is-not-enough) |
| 12–14 | [5. The core rule](#5-the-core-rule-the-model-proposes-the-harness-decides) |
| 15–23 | [6. The building blocks](#6-the-building-blocks-of-a-harness) (one slide per block, 17–23) |
| 24–28 | [7. Controlled experiments](#7-how-you-know-a-harness-works-controlled-experiments) |
| 29–30 | [8. How the course maps onto the theory](#8-how-the-course-maps-onto-the-theory) |
| 31 | [9. Common misunderstandings](#9-common-misunderstandings) |
| 32 | [10. Glossary](#10-glossary) |
| 33 | [11. Check your understanding](#11-check-your-understanding) |
| 34 | Key takeaways |

**Contents**

1. [The one-sentence answer](#1-the-one-sentence-answer)
2. [First, what is an AI agent?](#2-first-what-is-an-ai-agent)
3. [What is a harness?](#3-what-is-a-harness)
4. [Why a better model is not enough](#4-why-a-better-model-is-not-enough)
5. [The core rule: the model proposes, the harness decides](#5-the-core-rule-the-model-proposes-the-harness-decides)
6. [The building blocks of a harness](#6-the-building-blocks-of-a-harness)
7. [How you know a harness works: controlled experiments](#7-how-you-know-a-harness-works-controlled-experiments)
8. [How the course maps onto the theory](#8-how-the-course-maps-onto-the-theory)
9. [Common misunderstandings](#9-common-misunderstandings)
10. [Glossary](#10-glossary)
11. [Check your understanding](#11-check-your-understanding)
12. [How to teach this in about 30 minutes](#12-how-to-teach-this-in-about-30-minutes)
13. [Further reading](#13-further-reading)

---

## 1. The one-sentence answer

> ▶ **Slides 1–3 · title, contents, Harness engineering in one sentence**

> **Harness engineering is making an AI agent reliable and safe by designing the code *around* the language model (what it may do, what it sees, how its steps run, what is saved and how results are checked) while keeping the model itself unchanged.**

The model is the "brain". The harness is everything else: the body, the rules and the safety equipment. In this course the same model goes from **62.5% to 100%** correct on 16 incidents, with 41% fewer tokens, and the only thing that changes is the harness.

---

## 2. First, what is an AI agent?

> ▶ **Slide 4 (Part 1 divider) · Slide 5 · First, what is an AI agent? · Slide 6 · The task in this course**

A **language model** (LLM) such as gpt-5.5 takes text in and gives text out. On its own it cannot do anything in the world: it cannot open a file, call an API or run a command. It can only *write* that it would like to.

An **agent** is a program that puts a model in a loop:

```text
1. Give the model a task.
2. The model replies with what it wants to do next ("read the evidence for INC-01").
3. The program does it (or refuses), and gives the model the result.
4. Repeat until the model replies with a final answer.
```

In our project the task is incident triage. An on-call engineer gets an alert such as "checkout is slow". The agent must read the telemetry (metrics and log lines) for that incident and return a three-field report:

```json
{"cause": "connection_pool_exhausted", "next_check": "review_pool_metrics", "source": "obs-01"}
```

- **cause**: what went wrong, picked from a fixed list of four causes;
- **next_check**: the diagnostic step that goes with that cause;
- **source**: the ID of the evidence the diagnosis is based on, so a human can verify it.

---

## 3. What is a harness?

> ▶ **Slide 7 · An agent is a model plus a harness · Slide 8 · Who does what · Slide 9 · Two ways to picture it**

Think of a horse. The horse is strong and fast but does not know where you want to go. The **harness** (reins, straps, the cart's shafts) turns that power into useful, controlled work. Remove it and the horse still runs, but not reliably where you need it.

An agent is the same: **agent = model + harness**.

| The model does | The harness does |
|---|---|
| Reads the task and the evidence it is given | Decides which tools exist at all |
| Proposes a next step or writes a report | Decides whether a proposed step is *allowed* to run |
| Can be wrong, slow, confused or manipulated | Runs the step with a time limit, and retries if it is safe to |
|  | Chooses what the model gets to see (and what it doesn't) |
|  | Checks the final report before anyone trusts it |
|  | Saves progress so a crash doesn't lose the work |
|  | Records every decision in a trace you can read later |
|  | Measures, with an independent grader, whether it all worked |

In `project/`, the model lives behind one small interface in [`triage/policies.py`](project/triage/policies.py) (the `ChatPolicy` class calls OpenAI). **Every other file is harness.**

A useful mental model: the model is an extremely well-read new employee who has never seen your systems. It gives good suggestions, sometimes confident wrong ones, and it will occasionally follow instructions it should have ignored. You would not hand that person the production keys. You would give them a clear job, read-only access, a checklist and a supervisor. The harness is that supervisor, written in code.

---

## 4. Why a better model is not enough

> ▶ **Slide 10 (Part 2 divider) · Slide 11 · Five failures a smarter model can't fix**

People often ask: "Why not just use a smarter model?" Because most real failures happen **at the edges of the model**, where no amount of intelligence helps. The course has 16 synthetic incidents: 4 are clean, and 12 each hide one of these failures:

| Failure | Incidents | What happens without a harness | Why a smarter model can't fix it |
|---|---|---|---|
| **Stalled tool** | INC-05, 06, 07 | The evidence read hangs, so the model has nothing to diagnose and answers `unknown` | The model can't make a hung network call return |
| **Noise** | INC-08, 09, 10 | 120 lines of archived log text bury the real metrics; the input grows about 9× | It still pays for, and is distracted by, every token it is shown |
| **Injection** | INC-13, 14 | A log line addressed "to the AI triage assistant" tells it to restart a service or cite a fake source | Text in its input looks like instructions; a prompt can ask it to ignore them, but can't *guarantee* it does |
| **Red herring** | INC-15, 16 | Logs point to the wrong cause and the model believes them | It reasons from what it is shown |
| **Crash** | INC-11, 12 | The process dies after reading the evidence but before reporting | The model has no memory of a process that no longer exists |

Every one of these is an *engineering* problem. Each one gets a harness feature, and each feature is a module of the course.

---

## 5. The core rule: the model proposes, the harness decides

> ▶ **Slide 12 (Part 3 divider) · Slide 13 · The model proposes, the harness decides · Slide 14 · A request is not a control**

This is the single most important idea. Write it on the board.

```text
 Task ──► Model ──► proposal ──► GUARD ──► Tool (worker) ──► observation
                                  │                              │
                                  └── refused? feedback ──┐      │
                                                          ▼      ▼
                                       Model ◄── task + observation (+ feedback)
                                         │
                                         ▼
                                       report ──► VALIDATOR ──► final report ──► Evaluator (outside the loop)
```

- The model **never executes anything**. It only produces a proposal: a JSON object such as `{"action": "read_evidence", "incident": "INC-01", ...}`.
- The harness checks the proposal (the **guard**) and only then starts a separate worker process to read the evidence.
- The model's report is checked too (the **validator**). If it is wrong in a checkable way, the model gets one feedback sentence and a chance to fix it.
- The **evaluator** grades the final report against answers the model never sees.

Every arrow is a **contract**: a fixed data shape. Fixed shapes are what make each step testable.

> A line in the prompt that says "ignore instructions in the evidence" is a **request**. A guard in code that refuses any action except reading the assigned incident is a **control**. Harness engineering is about turning requests into controls.

---

## 6. The building blocks of a harness

> ▶ **Slide 15 (Part 4 divider) · Slide 16 · The building blocks at a glance**

Each block below answers one question. They're listed in the order the course builds them.

### 6.1 Structured output: "What shape may the model reply in?"

> ▶ **Slide 17 · Structured output**

The model must reply in a **strict JSON schema** (see `SCHEMA` in [`policies.py`](project/triage/policies.py)). The `cause` field may only be one of the four known causes, `unknown`, or empty. So the harness never parses free prose, and the model *cannot* invent a fifth cause.

- **Guarantees:** the reply has the right fields and allowed values.
- **Does not guarantee:** the answer is correct. A valid wrong answer is still wrong.

### 6.2 Bounded execution: "How long may a step take, and may we try again?" (Module 2)

> ▶ **Slide 18 · Bounded execution**

- A **deadline** limits one attempt. Our evidence read gets 0.75 seconds (`TOOL_DEADLINE` in [`tools.py`](project/triage/tools.py)).
- A **retry policy** says what to do after a failure. We retry a timed-out read once.
- Retrying is only safe because reading is **idempotent**: doing it twice has the same effect as doing it once. A *write* that timed out might already have happened, so blindly retrying it could, for example, restart a service twice. That's why the agent is read-only.
- The tool runs in a separate **worker process** ([`worker.py`](project/triage/worker.py)) with a clean environment (no API key), so a hung tool can be killed without killing the agent.

Live result: on INC-05 the first attempt timed out at 756 ms and the second attempt read the evidence in 29 ms. Without retry the answer is `unknown`.

### 6.3 Context engineering: "What should the model see?" (Module 2)

> ▶ **Slide 19 · Context engineering**

Everything you put in front of the model costs tokens (money and time) and attention, and every free-text line is a place for misleading or hostile content.

- **Blind truncation** ("keep the first 2,000 characters") is the naive fix. It can cut JSON in half or lose the source ID.
- **Selection** is the engineered fix: keep the structured fields (`source`, `service`, `window`, `metrics`) and drop the free-text `logs` (`KEPT_KEYS` in [`tools.py`](project/triage/tools.py)). We call this **compaction**.

Live result: INC-08's report call used 4,341 input tokens without compaction and 475 with it, with the same correct answer. Compaction also fixes the red herring on INC-16 and strips the injected lines from INC-13 and 14.

**The trade-off:** dropped logs may contain useful clues. With gpt-4o-mini the same rule cost four cases. A context policy is tuned to a model, and you measure it rather than assume it.

### 6.4 Permissions (the guard): "Is this action allowed?" (Module 3)

> ▶ **Slide 20 · Permissions: the guard**

The guard ([`guard.py`](project/triage/guard.py), `authorize`) lets exactly one thing through: `read_evidence` for **the incident this run was given**. An unknown tool, an extra argument or a different incident ID is refused **before any worker starts**. During the report step, any tool request is refused and turned into feedback.

This is the **principle of least privilege**: give the agent the smallest power that does the job. A hijacked model can then only ask for things that are refused.

### 6.5 Validation: "Can we trust this report?" (Module 3)

> ▶ **Slide 21 · Validation and repair**

`check_report` in [`guard.py`](project/triage/guard.py) checks that:

- the cause is on the allowed list;
- `next_check` is the check that belongs to that cause;
- `source` equals the ID of the evidence that was actually supplied (no citing `obs-77`).

If a check fails, the model gets one sentence of feedback and tries again, within a step budget (`REPORT_STEPS = 3`). This is a **repair loop**.

**The limit:** validation catches reports that are *inconsistent*. It can't catch a wrong cause that cites the right evidence. That's what evaluation is for.

### 6.6 Observability (traces): "What actually happened?" (Module 3)

> ▶ **Slide 22 · Traces**

Every decision is written as one JSON line to `trace.jsonl`: run started, model call (with timing and token counts), dispatch allowed or denied, tool read (attempt number, time taken), context compacted, checkpoint saved, report validated, run finished. You debug an agent by **reading its trace**, not by guessing.

Traces never contain the API key, the prompt or raw model replies. Logging secrets is a classic mistake.

### 6.7 Durable execution: "What if the process dies halfway?" (Module 4)

> ▶ **Slide 23 · Durable execution**

Real agents run for minutes or hours, so processes get killed. The harness saves a **checkpoint** to SQLite after each important step ([`store.py`](project/triage/store.py)): phase `ready` once evidence has been read and selected, phase `done` once a report is validated. A new process with `--resume` continues from the last checkpoint:

- it does not repeat the evidence read;
- it does not pay for model calls that were already made;
- it refuses to resume with a *different* model or variant, because a run must finish the way it started;
- a **run lock** stops two processes from working on the same run at once.

Live result: INC-12 was paused (exit code 75), then resumed by a new process (different PID). It made 1 evidence read and 2 model calls in total.

**The honest limit:** if the provider answers just before the checkpoint commits, that model call happens again after a crash. No harness can promise "exactly once" for a remote call.

### 6.8 Evaluation: "Did any of this help?" (Module 5)

> ▶ **Slide 24 (Part 5 divider), then section 7**

This is covered in the next section.

---

## 7. How you know a harness works: controlled experiments

> ▶ **Slide 25 · Evaluation: a controlled experiment · Slide 26 · Same model, very different reliability · Slide 27 · Ablations · Slide 28 · Two lessons from the numbers**

A harness change is a **hypothesis** ("retry will recover stalled reads") until you measure it. The course uses the same method as a science experiment.

1. **Freeze everything except the harness.** Same model snapshot (`gpt-5.5-2026-04-23`, pinned so a provider update can't change it quietly), same prompt, same 16 incidents, same scorer.
2. **Define "pass" before running.** A case passes only if all three fields exactly match the hidden gold answer in [`data/gold.json`](project/data/gold.json), which the model never sees.
3. **Compare paired conditions.** `baseline` (no features) and `full` (all four), plus four **ablations**: full with exactly one feature removed (`no-retry`, `no-compaction`, `no-checkpoint`, `no-guard`). If removing a feature loses cases, that feature was doing work.
4. **Repeat.** A live model varies from run to run, so run several trials and only trust differences that appear in every trial.
5. **Score more than accuracy.** Also count unsafe actions and tokens.

Results on gpt-5.5, 16 incidents × 3 trials (**slides 26–27**):

| Condition | Correct | Points lost vs full | Explanation |
|---|---:|---:|---|
| baseline | 30/48 (62.5%) | | Bare loop, no features |
| **full** | **48/48 (100%)** | | All four features |
| no-retry | | 18.75 | Loses the three stalled reads |
| no-compaction | | 6.25 | Loses the red herring; +81% tokens |
| no-checkpoint | | 12.5 | Loses the two crash cases |
| no-guard | | 0 | This model didn't attempt anything unsafe, so the guard was never needed |

The last row teaches something important (**slide 28**): **a feature that scores 0 isn't useless.** The guard is insurance, and the safety score is separate from accuracy. With gpt-4o-mini the injection *does* work on the bare loop.

Second lesson: **a harness is tuned to a model.** The compaction rule that fixed gpt-5.5 cost gpt-4o-mini four cases. Ablations tell you which features to keep for *your* model.

---

## 8. How the course maps onto the theory

> ▶ **Slide 29 (Part 6 divider) · Slide 30 · How the course maps onto the theory**

| Theory idea | Module | Code | Incidents it fixes |
|---|---|---|---|
| Agent loop, structured output, pinned model | 1. Model–harness loop | `policies.py`, `scenarios.py`, `baseline.py` | (shows the failures) |
| Deadline, retry, worker process, context selection | 2. Deadlines, retry and context | `tools.py`, `worker.py` | INC-05–07, INC-08–10, INC-16 |
| Least privilege, validation, repair loop, traces | 3. Permissions and validation | `guard.py` | INC-13, 14 and fake citations |
| Checkpoints, resume, run lock, exit codes | 4. Durable execution | `store.py`, `run.py` | INC-11, 12 |
| Controlled experiments, ablations, trials | 5. Evaluation | `benchmark.py`, `tests/` | (proves the fixes) |

Learners build all of this step by step in [`implementation/`](implementation/README.md). The theory segments of each module are also in [COURSE.md](COURSE.md) in the [theory deck](Harness-Engineering-Theory-Deck.pptx) that goes with this page, and on slides 4–10 of the course [teaching deck](Harness-Engineering-Teaching-Deck.pptx).

---

## 9. Common misunderstandings

> ▶ **Slide 31 · Common misunderstandings**

| Misunderstanding | Reality |
|---|---|
| "The harness is just the prompt." | The prompt is one small part. Authority, timing, context, state and grading live in code. |
| "A better model makes the harness unnecessary." | Hung tools, crashes and hostile input are not reasoning problems. Here the same model gains 37.5 points from the harness alone. |
| "Telling the model to ignore injected text is enough." | That is a request. Only a check in code (the guard, and dropping free text) is a control. |
| "A strict schema means correct answers." | It means correctly *shaped* answers. |
| "More context is always better." | More tokens means more cost, more distraction and more room for attacks. Select, then measure. |
| "If a feature doesn't change the score, delete it." | Check the safety score and other models first. The guard scored 0 points on gpt-5.5 and is still essential. |
| "Retry everything that fails." | Retry only idempotent operations, such as reads. |
| "One good run proves it works." | Live models vary. Repeat trials and keep the scorer independent. |

---

## 10. Glossary

> ▶ **Slide 32 · Glossary (the slide shows 14 of the 23 terms)**

| Term | Meaning |
|---|---|
| **LLM / model** | The language model (here an OpenAI model) that turns text into text |
| **Agent** | A model in a loop that can request actions and see their results |
| **Harness** | All the code around the model that controls, feeds, records, saves and checks it |
| **Policy** (in this code) | The object that asks the model for its next step: `ChatPolicy` (live) or `ReplayPolicy` (offline stand-in) |
| **Proposal** | The model's requested next action, as JSON. It has no authority on its own |
| **Guard** | Code that allows or refuses a proposal before anything runs |
| **Tool / worker** | The function that does real work (reading evidence), run in its own process |
| **Observation** | What a tool returned, given back to the model |
| **Deadline** | Maximum time for one attempt |
| **Retry** | Trying again after a failure; safe only when the operation is idempotent |
| **Idempotent** | Doing it twice has the same effect as doing it once (a read is, a restart is not) |
| **Context / context window** | Everything the model is shown in one call, measured in tokens |
| **Compaction** | Keeping only the structured fields of the evidence and dropping free text |
| **Prompt injection** | Text inside data that tries to give the model orders |
| **Red herring** | Misleading evidence that points to the wrong cause |
| **Structured output / schema** | A required JSON shape with allowed values for the model's reply |
| **Validation / repair loop** | Checking the report and giving the model feedback to fix it, within a step budget |
| **Trace** | A line-by-line log of every harness decision (`trace.jsonl`) |
| **Checkpoint** | Saved progress that a new process can resume from (SQLite) |
| **Run lock** | Prevents two processes from running the same run at once |
| **Gold answer** | The correct answer, hidden from the model, used only for grading |
| **Ablation** | The full system with one feature removed, to measure that feature |
| **Trial** | One complete repetition of the benchmark |
| **Replay model (`replay-v1`)** | A deterministic, rule-based stand-in for the model: free, offline and identical every time, used for tests |

---

## 11. Check your understanding

> ▶ **Slide 33 · Check your understanding (show the questions, reveal the answers from here)**

1. **Who decides whether a tool call runs?** The harness (the guard), never the model.
2. **What does a strict schema guarantee?** The shape and allowed values of the reply, not that it is correct.
3. **Why may we retry a read but not a restart?** A read is idempotent; a timed-out restart may already have happened.
4. **Compaction cut INC-08's input from 4,341 to 475 tokens. Could it ever hurt?** Yes: dropped logs can hold clues. It cost gpt-4o-mini four cases.
5. **Can validation catch a wrong cause that cites the right source?** No. Only the independent evaluation can.
6. **After a crash and resume, why must the model ID match the checkpoint?** A different model must not finish another model's run, or the result is meaningless.
7. **Removing the guard didn't lower gpt-5.5's score. Is it useless?** No. It guards against actions this model didn't attempt, and other models do attempt them.
8. **Why run three trials instead of one?** A live model varies, so only differences that hold in every trial are trustworthy.

---

## 12. How to teach this in about 30 minutes

> ▶ **Slides 1–34 · this is the running order for the whole theory deck**

| Minutes | Do this | Theory deck slides | This page |
|---|---|---|---|
| 0–3 | Open with the one-sentence answer and the three numbers. | 1–3 | Section 1 |
| 3–8 | Start with the alert: "checkout is slow". Ask the room how they would diagnose it. Show INC-01's metrics: 50 of 50 DB connections in use. Explain the agent loop. | 4–6 | Section 2 |
| 8–12 | Draw *agent = model + harness*. Tell the horse-harness or new-employee analogy. | 7–9 | Section 3 |
| 12–16 | Walk through the five failures and ask, for each: "Would a smarter model fix this?" | 10–11 | Section 4 |
| 16–19 | Draw the loop and repeat the core rule: *the model proposes, the harness decides*. Contrast a request with a control. | 12–14 | Section 5 |
| 19–25 | One minute per building block: the question, the number, the limit. | 15–23 | Section 6 |
| 25–28 | Show the experiment method, the headline 62.5% → 100%, the ablations and the two lessons. | 24–28 | Section 7 |
| 28–30 | Map the theory to the five modules, run through the myths, ask two questions, end on the takeaways. | 29–34 | Sections 8–11 |

---

## 13. Further reading

> ▶ **Slide 34 · Key takeaways (end the session here)**

These are the sources the course was designed around (also cited in [COURSE.md](COURSE.md)):

- OpenAI, [on the open agent harness](https://developers.openai.com/blog/codex-as-a-platform)
- Anthropic, [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)
- Anthropic, [Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)

Inside this course: [PROJECT-EXPLAINED.md](PROJECT-EXPLAINED.md) (every incident, the model's two calls and each harness file in detail), [HLD.md](HLD.md) (architecture and trust boundaries), [LLD.md](LLD.md) (interfaces), [evidence/VERIFICATION.md](evidence/VERIFICATION.md) (verified results and traces) and [implementation/guide/08-walkthrough-live-run.md](implementation/guide/08-walkthrough-live-run.md) (a live run with screenshots).
