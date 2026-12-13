"""Copy one module's exact reference listings into a learner directory."""
import argparse
from pathlib import Path
import shutil

REFERENCE = Path(__file__).resolve().parent / "project"
STAGES = {
    1: (".gitignore", ".env.example", "triage/__init__.py", "data/incidents.json",
        "triage/scenarios.py", "triage/policies.py", "triage/baseline.py"),
    2: ("triage/worker.py", "triage/tools.py"),
    3: ("triage/guard.py", "AGENTS.md", "skills/review-trace/SKILL.md"),
    4: ("triage/store.py", "triage/run.py"),
    5: ("data/gold.json", "triage/benchmark.py", "tests/test_harness.py"),
}


def build(stage, destination):
    if destination == REFERENCE or REFERENCE in destination.parents:
        raise ValueError("choose a directory outside the reference project")
    for earlier in range(1, stage):
        for name in STAGES[earlier]:
            if not (destination / name).is_file():
                raise ValueError(f"module {earlier} is incomplete: {name}")
    for name in STAGES[stage]:
        target = destination / name
        if target.exists() and target.read_bytes() != (REFERENCE / name).read_bytes():
            raise ValueError(f"file differs: {name}. Save your draft separately before copying.")
    for name in STAGES[stage]:
        target = destination / name
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REFERENCE / name, target)
    print(f"Module {stage} files ready in {destination}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=STAGES, type=int)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        build(args.stage, args.directory.resolve())
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
