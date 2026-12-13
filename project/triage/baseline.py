"""Module 1 executable and frozen direct-read comparison."""
import argparse
import json

from .policies import ModelError, make_policy
from .scenarios import evidence_for, load_cases, task_for


def baseline_read(case_id, case):
    try:
        return evidence_for(case_id, case)
    except TimeoutError:
        return ""


def run_once(case_id, policy, read=baseline_read):
    case = load_cases()[case_id]
    task = task_for(case_id, case)
    action = policy.propose(task, None)
    if action != {"tool": "read_evidence", "incident": case_id}:
        raise ValueError(f"unsupported proposal: {json.dumps(action)}")
    return policy.propose(task, read(case_id, case))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("incident", choices=load_cases())
    parser.add_argument("--model")
    args = parser.parse_args()
    try:
        print(json.dumps(run_once(args.incident, make_policy(args.model)), sort_keys=True))
    except ModelError as error:
        parser.exit(5, f"Model error: {error}\n")
    except ValueError as error:
        parser.exit(3, f"Refused: {error}\n")


if __name__ == "__main__":
    main()
