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
