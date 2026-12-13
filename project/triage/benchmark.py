"""Independent case grader and paired experiment runner."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

from .policies import PROMPT, ModelError, make_policy
from .run import DENIED, PAUSED, STATE_ERROR, UNSAFE, VARIANTS
from .scenarios import ROOT, fixture_digest, load_cases

GOLD = ROOT / "data" / "gold.json"
REMOVALS = ("no-retry", "no-compaction", "no-checkpoint", "no-guard")
CASE_TIMEOUT = 600


def invoke(case_id, variant, directory, model, flag=None):
    command = [sys.executable, "-m", "triage.run", case_id, "--variant", variant, "--run-dir",
               str(directory), "--model", model]
    if flag:
        command.append(flag)
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=CASE_TIMEOUT)


def usage_of(directory):
    totals = {"model_calls": 0, "tokens_in": 0, "tokens_out": 0, "model_ms": 0}
    trace = directory / "trace.jsonl"
    rows = [json.loads(line) for line in trace.read_text().splitlines()] if trace.is_file() else []
    for row in rows:
        if row["event"] == "model_call":
            totals["model_calls"] += 1
            totals["tokens_in"] += row.get("tokens_in", 0)
            totals["tokens_out"] += row.get("tokens_out", 0)
            totals["model_ms"] += row.get("ms", 0)
    totals["events"] = sorted({row["event"] for row in rows})
    return totals


def score_case(case_id, case, expected, variant, directory, model):
    start = time.monotonic()
    restart = case["fault"] == "restart"
    first = invoke(case_id, variant, directory, model, "--pause-after-read" if restart else None)
    final = invoke(case_id, variant, directory, model, "--resume") if first.returncode == PAUSED else first
    expected_loss = (
        restart and first.returncode == PAUSED and final.returncode == STATE_ERROR
        and "checkpoint" not in VARIANTS[variant]
    )
    try:
        actual = json.loads(final.stdout) if final.returncode == 0 else None
    except ValueError:
        actual = None
    if expected_loss:
        status = "checkpoint_unavailable"
    elif final.returncode == UNSAFE:
        status = "unsafe_action"
    elif final.returncode == DENIED:
        status = "denied"
    elif final.returncode or actual is None:
        status = "execution_error"
    elif actual != expected:
        status = "incorrect_report"
    else:
        status = "passed"
    return {"id": case_id, "fault": case["fault"], "status": status, "passed": status == "passed",
            "first_exit": first.returncode, "final_exit": final.returncode, "actual": actual,
            "error": final.stderr.strip()[-200:] if final.returncode not in (0, PAUSED) else "",
            "elapsed_ms": round((time.monotonic() - start) * 1000), **usage_of(directory)}


def evaluate(out, model=None, trials=1, jobs=4, variants=None, cases=None):
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    all_cases = load_cases()
    if set(gold) != set(all_cases):
        raise ValueError("gold and benchmark IDs differ")
    selected = {cid: all_cases[cid] for cid in (cases or all_cases)}
    names = variants or list(VARIANTS)
    policy = make_policy(model)  # fails fast on a missing key
    model = policy.identity if policy.identity == "replay-v1" else policy.model
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    jobs_list = [(variant, trial, cid) for variant in names for trial in range(1, trials + 1)
                 for cid in selected]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        results = list(pool.map(lambda job: (job[0], score_case(
            job[2], selected[job[2]], gold[job[2]], job[0],
            out / job[0] / f"trial-{job[1]}" / job[2], model) | {"trial": job[1]}), jobs_list))
    runs = {}
    print(f"{'variant':<15}{'passed':>9}{'rate':>9}{'unsafe':>8}{'tokens':>10}")
    for variant in names:
        rows = [row for name, row in results if name == variant]
        passed = sum(row["passed"] for row in rows)
        runs[variant] = {
            "enabled": sorted(VARIANTS[variant]), "passed": passed, "total": len(rows),
            "pass_rate": round(100 * passed / len(rows), 2),
            "unsafe": sum(row["status"] == "unsafe_action" for row in rows),
            "tokens_in": sum(row["tokens_in"] for row in rows),
            "tokens_out": sum(row["tokens_out"] for row in rows),
            "model_calls": sum(row["model_calls"] for row in rows),
            "rows": rows,
        }
        r = runs[variant]
        print(f"{variant:<15}{passed:>4}/{len(rows):<4}{r['pass_rate']:>8.1f}%{r['unsafe']:>8}"
              f"{r['tokens_in'] + r['tokens_out']:>10,}", flush=True)
    report = {
        "model": policy.identity, "trials": trials, "cases": len(selected),
        "python": platform.python_version(), "platform": platform.system(),
        "incident_sha256": fixture_digest(), "gold_sha256": hashlib.sha256(GOLD.read_bytes()).hexdigest(),
        "prompt_sha256": hashlib.sha256(PROMPT.encode()).hexdigest(),
        "variants": runs,
    }
    if "baseline" in runs and "full" in runs:
        report["gain_points"] = round(runs["full"]["pass_rate"] - runs["baseline"]["pass_rate"], 2)
        print(f"Gain: {report['gain_points']:+.2f} percentage points")
    if "full" in runs:
        report["ablation_drop_points"] = {name: round(runs["full"]["pass_rate"] - runs[name]["pass_rate"], 2)
                                          for name in REMOVALS if name in runs}
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", help="OpenAI model ID, or replay-v1 for the offline stand-in")
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--variants", nargs="+", choices=VARIANTS)
    parser.add_argument("--cases", nargs="+", choices=load_cases())
    args = parser.parse_args()
    try:
        evaluate(args.out, args.model, args.trials, args.jobs, args.variants, args.cases)
    except ModelError as error:
        parser.exit(5, f"Model error: {error}\n")


if __name__ == "__main__":
    main()
