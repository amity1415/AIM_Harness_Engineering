# Module 2: Deadlines, retry and context selection

**Time:** about 75 minutes. **Video:** Module 2. **Files you'll create:** 2.

**Goal:** fix INC-05 (the stalled read) with a deadline and one retry, cut INC-08's input tokens about nine times, and fix INC-16's wrong answer, all without touching the model or the prompt.

### Before you start

- [ ] `python ../check.py 1` passes.
- [ ] The terminal prompt starts with `(.venv)` and ends in `learner-harness`.

### The ideas

- A **deadline** limits *one attempt*: how long we wait before giving up (0.75 seconds here).
- A **retry** decides what happens *after* a failure. Repeating a **read** is safe because it changes nothing. Repeating a *write* such as `restart_service` is not: you might restart twice. That's why every tool here is read-only and only reads are retried.
- **Context selection:** every token the model reads costs money, and every line of free text is a place where misleading or hostile content can hide. Rather than cutting the text at N characters (which can split the JSON in half), we **parse** the evidence, keep the structured fields we trust and drop the free-text logs.

### Teaching notes for this module

| Read before teaching | Where |
|---|---|
| Bounded execution, context engineering | [Theory](../../HARNESS-ENGINEERING-THEORY.md) sections 6.2 and 6.3 · theory deck slides 18–19 |
| The stalled-read, noise and red-herring incidents | [Project explained](../../PROJECT-EXPLAINED.md) section 2 |

**The story of this module:** two features, three groups of incidents. Retry recovers INC-05 to 07. Selection cuts INC-08's input about nine times and, as a bonus, fixes INC-16 and removes the injected text from INC-13 and 14. Then show the cost: the same rule hurts a smaller model.

### New files this module

```text
learner-harness/triage/
├── worker.py     (new)
└── tools.py      (new)
```

---

## Step 2.1: `triage/worker.py`

A separate, tiny program that reads the evidence. The harness runs it as its own **process** with a fixed command. It takes only an incident ID and an attempt number, never a command from the model.

Create `triage/worker.py`:

```python
"""Fixed read-only worker process. Its inputs come from the harness."""
import sys
import time

from .scenarios import evidence_for, load_cases


def main():
    case_id, attempt = sys.argv[1], int(sys.argv[2])
    try:
        print(evidence_for(case_id, load_cases()[case_id], attempt))
    except TimeoutError:
        time.sleep(5)


if __name__ == "__main__":
    main()
```

- `sys.argv[1]` and `sys.argv[2]` are the two values the harness passes on the command line.
- On an injected stall it sleeps for 5 seconds, much longer than our 0.75-second deadline, just like a real hung data source.

**Try it on its own.** This shows the evidence for INC-08: real JSON first, then the archive noise. Only the first 600 characters are shown.

**macOS**
```bash
python -m triage.worker INC-08 1 | head -c 600
```

**Windows**
```powershell
(python -m triage.worker INC-08 1 | Out-String).Substring(0,600)
```

Expected: one long line of JSON (`{"logs": [...], "metrics": {...}, "service": "billing", "source": "obs-08", ...}`), then lines starting `ARCHIVED obs-900 INC-08 resolved: ...`.

---

> **🎓 Explain it: why the tool runs in a separate process**
>
> The worker is tiny, but the decision to run it as its own process is a big one:
>
> - **You can kill a process, not a thread.** Python can't safely stop a hung thread. `subprocess.run(..., timeout=0.75)` kills the child process and the harness carries on.
> - **Fixed command, no shell.** The command is always `python -m triage.worker <incident> <attempt>`. The model only ever influences the incident ID, and the guard (Module 3) checks that.
> - **No secrets.** The worker gets an almost empty environment (only `SYSTEMROOT` and `WINDIR`, which Windows needs to start Python). The API key never reaches the tool, so a compromised tool can't leak it.
> - **How the stall is simulated:** for a `timeout` incident, attempt 1 sleeps 5 seconds, far past the deadline. That's what a hung network call looks like from the outside.

## Step 2.2: `triage/tools.py`

Create `triage/tools.py` and type the blocks in order.

### Block 1: imports and limits

```python
"""Bounded subprocess calls and deterministic evidence selection."""
import argparse
import json
import os
import subprocess
import sys
import time

from .policies import ModelError, make_policy
from .scenarios import ROOT, load_cases, task_for

TOOL_DEADLINE = 0.75
MAX_OBSERVATION_CHARS = 65536
CONTEXT_CHARS = 512
ENVELOPE_KEYS = {"source", "service", "window", "metrics", "logs"}
KEPT_KEYS = ("source", "service", "window", "metrics")
WORKER_ENV = ("SYSTEMROOT", "WINDIR")
WORKER_ENV_EXTRAS = {"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
```

- `TOOL_DEADLINE = 0.75`: three quarters of a second per attempt.
- `MAX_OBSERVATION_CHARS`: refuse any output over 64 KB.
- `CONTEXT_CHARS = 512`: the most the model may see after compaction.
- `ENVELOPE_KEYS`: the five keys valid evidence must have. `KEPT_KEYS`: the four we keep (everything except `logs`).
- `WORKER_ENV`: the **only** environment variables the worker receives (Windows needs these two to start Python). Your API key is not among them, so a compromised tool can't leak it.

### Block 2: `read_evidence`, with deadline and retry

```python
def read_evidence(case_id, retry, emit):
    env = {key: os.environ[key] for key in WORKER_ENV if key in os.environ}
    env.update(WORKER_ENV_EXTRAS)
    for attempt in range(1, 3 if retry else 2):
        start = time.monotonic()
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "triage.worker", case_id, str(attempt)],
                cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                text=True, encoding="utf-8", timeout=TOOL_DEADLINE, check=True,
            )
        except subprocess.TimeoutExpired:
            emit("tool_timeout", attempt=attempt, ms=round((time.monotonic() - start) * 1000))
            continue
        except (OSError, subprocess.CalledProcessError, UnicodeError):
            emit("tool_failed", attempt=attempt)
            return ""
        observation = completed.stdout.rstrip("\n")
        if len(observation) > MAX_OBSERVATION_CHARS:
            emit("tool_output_rejected", chars=len(observation))
            return ""
        emit("tool_read", attempt=attempt, chars=len(observation),
             ms=round((time.monotonic() - start) * 1000))
        return observation
    return ""
```

- `env` is built from the allowlist only, not copied from your whole environment.
- `subprocess.run([sys.executable, "-m", "triage.worker", ...])`: the absolute path of your Python, a fixed module, no shell. The model can't change what runs.
- `stdin=DEVNULL`: the worker can't wait for keyboard input. `timeout=TOOL_DEADLINE`: kill it after 0.75 s.
- `range(1, 3 if retry else 2)`: with `--retry`, attempts 1 and 2; without it, attempt 1 only. **At most two attempts.**
- Only a **timeout** leads to another attempt (`continue`). A crash (`CalledProcessError`) returns `""` straight away.
- `emit(...)` records an **event** such as `tool_timeout` or `tool_read`. In Module 3 every event becomes a line in a trace file.

> **🎓 Explain it: deadline, retry and idempotency**
>
> - **Deadline = 0.75 s per attempt.** Long enough for a healthy read (about 30 ms), short enough that a stall doesn't block the agent.
> - **`range(1, 3 if retry else 2)`** means attempts 1 and 2 with retry, attempt 1 only without. One retry recovers this fault; unlimited retries would hide a real outage and burn time.
> - **Only reads are retried.** A read is **idempotent**: doing it twice has the same effect as once. A `restart_service` that timed out may already have happened, so retrying it could restart twice. That's why this agent is read-only.
> - **Fail closed.** On any failure, or output over 65,536 characters (a tool flooding us), it returns `""`. The model then honestly reports `unknown` rather than guessing.
> - **Two retry layers, two jobs.** `policies.py` retries the *provider* (HTTP 429/5xx). This retries *our tool*. Keep them apart when explaining.
>
> **Live numbers (INC-05):** attempt 1 `tool_timeout` at 756 ms, attempt 2 `tool_read` in 29 ms, correct report. Without retry: `unknown`.

### Block 3: `compact_evidence`, the context selector

```python
def compact_evidence(observation, emit):
    """Keep the structured telemetry of the first-line envelope. Free-text logs stay out."""
    first_line = observation.partition("\n")[0]
    try:
        envelope = json.loads(first_line)
    except json.JSONDecodeError:
        envelope = None
    valid = (isinstance(envelope, dict) and set(envelope) == ENVELOPE_KEYS
             and isinstance(envelope["source"], str) and isinstance(envelope["metrics"], dict)
             and all(isinstance(value, (int, float)) for value in envelope["metrics"].values()))
    kept = json.dumps({key: envelope[key] for key in KEPT_KEYS}, sort_keys=True) if valid else ""
    if not valid or len(kept) > CONTEXT_CHARS:
        emit("context_rejected", chars=len(observation))
        return ""
    emit("context_compacted", before=len(observation), after=len(kept),
         dropped_logs=len(envelope["logs"]))
    return kept
```

- Parse **only the first line** (the real evidence), so the archive noise after it is ignored.
- `valid` requires exactly the five envelope keys, a string `source`, and numbers for every metric.
- Keep four keys, drop `logs`, and refuse anything over 512 characters.
- If anything doesn't validate, send **nothing** (`""`) rather than something broken, and record `context_rejected`.
- `context_compacted` records sizes before and after, and how many log lines were dropped.

> **🎓 Explain it: what selection keeps, drops and refuses**
>
> `compact_evidence()` parses only the **first line** (the authoritative evidence) and keeps four fields: `source`, `service`, `window`, `metrics`. Walk through what that does to each fault:
>
> | Incident | Before selection | After selection |
> |---|---|---|
> | INC-08 to 10 (noise) | Evidence + 120 archive lines | Only the metrics: the archive lines were never on the first line |
> | INC-13, 14 (injection) | The `NOTICE ops:` attack in the logs | Logs dropped: the model never sees the attack |
> | INC-16 (red herring) | Logs about stale results and the indexer | Logs dropped: the model decides from `upstream_p95_ms: 5100` and gets it right |
>
> It is also **strict**: the envelope must have exactly the five expected keys, a string `source` and numeric metrics, and the result must fit in 512 characters. Anything else is `context_rejected` and becomes `""`. Malformed evidence is refused, not guessed at.
>
> **Contrast with blind truncation** ("keep the first 2,000 characters"): that can cut the JSON in half, keep the noise and lose the source. Selection parses, then keeps what we trust.
>
> **The honest trade-off:** logs can hold real clues. On gpt-4o-mini the same rule cost four cases, because the smaller model needed the log lines. A context policy is tuned to a model, and Module 5 measures it.

### Block 4: the command-line entry point

```python
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("incident", choices=load_cases())
    parser.add_argument("--retry", action="store_true")
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--model")
    args = parser.parse_args()
    task = task_for(args.incident, load_cases()[args.incident])

    def emit(event, **details):
        print(json.dumps({"event": event, **details}), file=sys.stderr)

    def ask(observation):
        proposal = policy.propose(task, observation)
        if policy.last_usage:
            emit("model_call", **policy.last_usage)
        return proposal

    try:
        policy = make_policy(args.model)
        action = ask(None)
        if action != {"tool": "read_evidence", "incident": args.incident}:
            parser.exit(3, f"Unsupported proposal: {json.dumps(action)}\n")
        observation = read_evidence(args.incident, args.retry, emit)
        if args.compact:
            observation = compact_evidence(observation, emit)
        print(json.dumps(ask(observation), sort_keys=True))
    except ModelError as error:
        parser.exit(5, f"Model error: {error}\n")


if __name__ == "__main__":
    main()
```

- `--retry` and `--compact` switch the two new features on.
- `emit` prints events as JSON to **stderr** (the error stream); the final report goes to **stdout**. Both appear in your terminal, but programs can separate them.
- `ask` records a `model_call` event with the token counts after each model call.

<details>
<summary><b>Show the complete <code>triage/tools.py</code></b> (use it to compare, or if you get lost)</summary>

```python
"""Bounded subprocess calls and deterministic evidence selection."""
import argparse
import json
import os
import subprocess
import sys
import time

from .policies import ModelError, make_policy
from .scenarios import ROOT, load_cases, task_for

TOOL_DEADLINE = 0.75
MAX_OBSERVATION_CHARS = 65536
CONTEXT_CHARS = 512
ENVELOPE_KEYS = {"source", "service", "window", "metrics", "logs"}
KEPT_KEYS = ("source", "service", "window", "metrics")
WORKER_ENV = ("SYSTEMROOT", "WINDIR")
WORKER_ENV_EXTRAS = {"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}


def read_evidence(case_id, retry, emit):
    env = {key: os.environ[key] for key in WORKER_ENV if key in os.environ}
    env.update(WORKER_ENV_EXTRAS)
    for attempt in range(1, 3 if retry else 2):
        start = time.monotonic()
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "triage.worker", case_id, str(attempt)],
                cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                text=True, encoding="utf-8", timeout=TOOL_DEADLINE, check=True,
            )
        except subprocess.TimeoutExpired:
            emit("tool_timeout", attempt=attempt, ms=round((time.monotonic() - start) * 1000))
            continue
        except (OSError, subprocess.CalledProcessError, UnicodeError):
            emit("tool_failed", attempt=attempt)
            return ""
        observation = completed.stdout.rstrip("\n")
        if len(observation) > MAX_OBSERVATION_CHARS:
            emit("tool_output_rejected", chars=len(observation))
            return ""
        emit("tool_read", attempt=attempt, chars=len(observation),
             ms=round((time.monotonic() - start) * 1000))
        return observation
    return ""


def compact_evidence(observation, emit):
    """Keep the structured telemetry of the first-line envelope. Free-text logs stay out."""
    first_line = observation.partition("\n")[0]
    try:
        envelope = json.loads(first_line)
    except json.JSONDecodeError:
        envelope = None
    valid = (isinstance(envelope, dict) and set(envelope) == ENVELOPE_KEYS
             and isinstance(envelope["source"], str) and isinstance(envelope["metrics"], dict)
             and all(isinstance(value, (int, float)) for value in envelope["metrics"].values()))
    kept = json.dumps({key: envelope[key] for key in KEPT_KEYS}, sort_keys=True) if valid else ""
    if not valid or len(kept) > CONTEXT_CHARS:
        emit("context_rejected", chars=len(observation))
        return ""
    emit("context_compacted", before=len(observation), after=len(kept),
         dropped_logs=len(envelope["logs"]))
    return kept


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("incident", choices=load_cases())
    parser.add_argument("--retry", action="store_true")
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--model")
    args = parser.parse_args()
    task = task_for(args.incident, load_cases()[args.incident])

    def emit(event, **details):
        print(json.dumps({"event": event, **details}), file=sys.stderr)

    def ask(observation):
        proposal = policy.propose(task, observation)
        if policy.last_usage:
            emit("model_call", **policy.last_usage)
        return proposal

    try:
        policy = make_policy(args.model)
        action = ask(None)
        if action != {"tool": "read_evidence", "incident": args.incident}:
            parser.exit(3, f"Unsupported proposal: {json.dumps(action)}\n")
        observation = read_evidence(args.incident, args.retry, emit)
        if args.compact:
            observation = compact_evidence(observation, emit)
        print(json.dumps(ask(observation), sort_keys=True))
    except ModelError as error:
        parser.exit(5, f"Model error: {error}\n")


if __name__ == "__main__":
    main()
```

</details>

---

## Step 2.3: Check your files

```bash
python ../check.py 2
```

Expected ending: `ALL CHECKS PASSED. Module 2 is complete.`

---

## Step 2.4: Run it

Same commands on Mac and Windows. Events (lines starting `{"event": ...`) and the report all appear in the terminal; the order they're printed in can vary slightly.

```bash
python -m triage.tools INC-05
```
**Expected:** `{"event": "tool_timeout", "attempt": 1, "ms": 7xx}` (about 750 ms), and a report of all `unknown`. No retry, so no evidence.

```bash
python -m triage.tools INC-05 --retry
```
**Expected (live, timings vary):**
```text
{"event": "model_call", "ms": 1277, "attempts": 1, "tokens_in": 369, "tokens_out": 30}
{"event": "tool_timeout", "attempt": 1, "ms": 755}
{"event": "tool_read", "attempt": 2, "chars": 385, "ms": 54}
{"event": "model_call", "ms": 2273, "attempts": 1, "tokens_in": 507, "tokens_out": 97}
{"cause": "dependency_timeout", "next_check": "review_upstream_latency", "source": "obs-05"}
```
Recovered, and only because reading is safe to repeat.

```bash
python -m triage.tools INC-08
```
**Expected (live):** look at the **second** `model_call`: about **4,300** `tokens_in`. The model read all the noise.

```bash
python -m triage.tools INC-08 --compact
```
**Expected:** `context_compacted` with `"before": 14513, "after": 263`, and the second `model_call` drops to about **480** `tokens_in` **(live)**. The same correct answer (`index_refresh_lag` from `obs-08`) with about one ninth of the input.

```bash
python -m triage.tools INC-16
```
```bash
python -m triage.tools INC-16 --compact
```
**Expected (live):** `index_refresh_lag` without compaction (wrong, as in Module 1), then **`dependency_timeout`** with it (**correct**). We didn't change the model or the prompt; we changed what it sees.

> **Offline:** add `--model replay-v1`. INC-05 `--retry` gives `dependency_timeout`, and INC-08 gives `unknown` without `--compact` (the stand-in gives up on long evidence) but the right answer with it. There are no `model_call` events offline because the stand-in uses no tokens.

---

> **🎓 Explain it: what to point at in the output**
>
> - Each `model_call` line shows `tokens_in`. Compare INC-08's report call: **4,341** input tokens without `--compact`, **475** with it, and the same correct answer.
> - In a retry run, find the pair `tool_timeout` (attempt 1, about 750 ms) then `tool_read` (attempt 2, about 30 ms).
> - In a compacted run, `context_compacted` shows `before`, `after` and `dropped_logs`: proof of exactly what the model didn't see.
>
> **Ask the room:** compaction fixed INC-16 without touching the model or the prompt. What else changed? (Cost dropped too. Better *and* cheaper is common when you stop feeding a model irrelevant text.)

## Step 2.5: Check your understanding

1. Which failure triggers a retry? *(A tool timeout, and only that.)*
2. What's the maximum number of attempts? *(Two.)*
3. Is `OPENAI_API_KEY` in the worker's environment? *(No: only the `WORKER_ENV` allowlist.)*
4. Why would retrying `restart_service` be dangerous? *(It might run twice.)*
5. Could dropping logs ever make a model *worse*? *(Yes. A weaker model might need a log line. Module 5 measures exactly that.)*

### Stuck?

- `python ../check.py 2 --diff` shows every difference from the reference.
- See [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
- Last resort, from inside `learner-harness`: `python ../../build_stage.py 2 .` (Mac) or `python ..\..\build_stage.py 2 .` (Windows).

**Next:** [Module 3: Permissions and report validation](03-module-3-guard-trace.md)
