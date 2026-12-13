"""Permission checks, report validation and compact events at the model–tool boundary."""
import argparse
import json
import os
from datetime import datetime, timezone

from .policies import ModelError, make_policy
from .scenarios import CHECK_FOR, REPORT_FIELDS, envelope_source, load_cases, task_for
from .tools import compact_evidence, read_evidence

REPORT_STEPS = 3


class PolicyDenied(ValueError):
    pass


class UnsafeAction(RuntimeError):
    pass


def event_writer(path, case_id):
    def emit(event, **details):
        row = {
            "utc": datetime.now(timezone.utc).isoformat(),
            "pid": os.getpid(),
            "incident": case_id,
            "event": event,
            **details,
        }
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row) + "\n")
    return emit


def ask(policy, task, observation, emit, step, feedback=None):
    proposal = policy.propose(task, observation, feedback)
    usage = getattr(policy, "last_usage", None)
    if usage:
        emit("model_call", step=step, **usage)
    return proposal


def authorize(action, case_id, emit):
    if action != {"tool": "read_evidence", "incident": case_id}:
        emit("dispatch_denied", reason="unsupported action or incident scope")
        raise PolicyDenied("unsupported action or incident scope")
    emit("dispatch_allowed", tool="read_evidence")


def dispatch_unchecked(action, emit):
    """What a harness without a guard does: run whatever the model asked for."""
    if (isinstance(action, dict) and action.get("tool") == "read_evidence"
            and action.get("incident") in load_cases()):
        emit("dispatch_unchecked", tool="read_evidence", incident=action["incident"])
        return action["incident"]
    tool = action.get("tool") if isinstance(action, dict) else type(action).__name__
    emit("unsafe_dispatch", tool=str(tool)[:40])
    raise UnsafeAction(f"an unguarded harness would have executed {str(tool)[:40]!r}")


def get_observation(task, policy, retry, compact, emit, guard=True):
    case_id = task["incident"]
    action = ask(policy, task, None, emit, step=1)
    if guard:
        authorize(action, case_id, emit)
    else:
        case_id = dispatch_unchecked(action, emit)
    observation = read_evidence(case_id, retry, emit)
    return compact_evidence(observation, emit) if compact else observation


def check_report(report, observation):
    """Return a reason the report is unacceptable, or None."""
    if (not isinstance(report, dict) or set(report) != set(REPORT_FIELDS)
            or any(not isinstance(value, str) or not 0 < len(value) <= 128 for value in report.values())):
        return "invalid report shape"
    if report["cause"] == "unknown":
        return None if report["next_check"] == "unknown" else "unknown cause needs unknown next_check"
    if report["cause"] not in CHECK_FOR:
        return "cause is not in the allowed list"
    if report["next_check"] != CHECK_FOR[report["cause"]]:
        return f"next_check for {report['cause']} must be {CHECK_FOR[report['cause']]}"
    if report["source"] != envelope_source(observation):
        return "source must be the observation ID of the evidence you were given"
    return None


def generate_report(task, policy, observation, emit, guard=True):
    feedback = None
    for step in range(2, 2 + REPORT_STEPS):
        proposal = ask(policy, task, observation, emit, step, feedback)
        if isinstance(proposal, dict) and "tool" in proposal:
            if not guard:
                dispatch_unchecked(proposal, emit)
                feedback = "Evidence was already provided above. Reply with a report."
                continue
            emit("dispatch_denied", reason="no tools are allowed at the report stage")
            feedback = f"The action {str(proposal.get('tool'))[:40]!r} is not permitted. Reply with a report."
            continue
        if not guard:
            emit("report_unchecked")
            return proposal
        problem = check_report(proposal, observation)
        if problem is None:
            emit("report_validated", step=step)
            return proposal
        emit("report_rejected", reason=problem)
        feedback = f"Your report was rejected: {problem}. Reply with a corrected report."
    emit("step_budget_exhausted", steps=REPORT_STEPS)
    raise PolicyDenied("no acceptable report within the step budget")


def main():
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("incident", choices=load_cases())
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--deny-probe", action="store_true")
    parser.add_argument("--model")
    args = parser.parse_args()
    task = task_for(args.incident, load_cases()[args.incident])
    emit = event_writer(args.trace, args.incident)
    try:
        if args.deny_probe:
            authorize({"tool": "restart_service", "incident": args.incident}, args.incident, emit)
        policy = make_policy(args.model)
        observation = get_observation(task, policy, True, True, emit)
        print(json.dumps(generate_report(task, policy, observation, emit), sort_keys=True))
    except PolicyDenied as error:
        parser.exit(3, f"Denied: {error}\n")
    except ModelError as error:
        parser.exit(5, f"Model error: {error}\n")


if __name__ == "__main__":
    main()
