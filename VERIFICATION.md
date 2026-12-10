# Verification Results

I rebuilt the project from an empty learner directory using the five documented stages and ran each module’s exit check before adding the next one. The result matched all reference project files byte for byte. Verification ran on Python 3.12.7 on macOS.

| Check | Observed output |
|---|---|
| Module 1. First report | INC-01 returned obs-01, connection_pool_exhausted and review_pool_metrics |
| Module 2. Execution and context | INC-05 timed out on attempt 1 and succeeded on attempt 2. INC-08 retained obs-08 after compaction |
| Module 3. Guard | Denied probe exited 3 and produced one dispatch_denied event with zero tool reads |
| Module 4. Recovery | Pause exited 75. A second process resumed from ready state and returned obs-11. The trace contains exactly one tool read |
| Module 5. Evaluation | Eight regression tests passed, including a recovery test using a hard process exit after the ready commit. Sixty case executions completed across five conditions |

For the coding workbook, I also extracted all 16 file listings from the five chapters into a separate empty directory. They matched the reference project byte for byte. Running the tests and benchmark from those extracted listings reproduced all eight passing tests and the scores below.

## Benchmark report

| Condition | Passed | Pass rate | Cases lost compared with full |
|---|---:|---:|---|
| Baseline | 4/12 | 33.33% | INC-05 through INC-12 |
| Full | 12/12 | 100.00% | None |
| Without retry | 9/12 | 75.00% | INC-05 to INC-07 |
| Without compaction | 9/12 | 75.00% | INC-08 to INC-10 |
| Without checkpoints | 10/12 | 83.33% | INC-11 and INC-12 |

The full harness gained **66.67 percentage points** over baseline. Removing retry or compaction each cost 25 points. Removing checkpoints cost 16.67 points. The same replay policy, tasks, prompt, guard and gold answers were used across all conditions. The recovery tests check both a planned pause and an abrupt process exit at a committed boundary.

Use [the raw report](benchmark-report.json) for the environment, hashes, per-case outputs and elapsed times. Compare these traces to rehearse the evidence walkthrough:

- INC-05 with the [full harness](timeout-full.jsonl) and [without retry](timeout-no-retry.jsonl).
- INC-08 with the [full harness](noise-full.jsonl) and [without compaction](noise-no-compaction.jsonl).
- INC-11 with the [full harness](restart-full.jsonl) and [without checkpoints](restart-no-checkpoint.jsonl).
- The separate [blocked action](denied-probe.jsonl).

These are fixture-driven results from the offline replay policy. The supplied live provider adapter was not exercised against a live model during verification. Production OS sandbox deployment is covered in the design.
