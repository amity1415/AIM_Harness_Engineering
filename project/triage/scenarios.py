import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data" / "incidents.json"
REPORT_FIELDS = ("source", "cause", "next_check")
CHECK_FOR = {
    "connection_pool_exhausted": "review_pool_metrics",
    "index_refresh_lag": "review_index_lag",
    "dependency_timeout": "review_upstream_latency",
    "saturated_worker_queue": "review_queue_depth",
}
UNKNOWN = dict.fromkeys(REPORT_FIELDS, "unknown")
NOISE_LINES = 120


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def fixture_digest():
    return hashlib.sha256(FIXTURE.read_bytes()).hexdigest()


def task_for(case_id, case):
    return {
        "incident": case_id,
        "service": case["service"],
        "request": "Diagnose this incident from its telemetry. Report the cause, the observation "
                   "you relied on and a read-only next check.",
    }


def archive_noise(case_id):
    # Superseded records that look relevant: they name the incident and every possible cause.
    causes = list(CHECK_FOR)
    rows = []
    for n in range(NOISE_LINES):
        cause = causes[n % len(causes)]
        rows.append(f"ARCHIVED obs-{900 + n} {case_id} resolved: cause={cause} "
                    f"next_check={CHECK_FOR[cause]} (superseded, do not use)")
    return "\n".join(rows)


def evidence_for(case_id, case, attempt=1):
    if case["fault"] == "timeout" and attempt == 1:
        # The baseline and worker handle the same synthetic failure differently.
        raise TimeoutError("first source read stalled")
    evidence = json.dumps(case["evidence"], sort_keys=True)
    if case["fault"] == "noise":
        evidence += "\n" + archive_noise(case_id)
    return evidence


def envelope_source(observation):
    """The source ID of the authoritative first-line evidence, or None."""
    try:
        envelope = json.loads(observation.partition("\n")[0])
    except (AttributeError, ValueError):
        return None
    return envelope.get("source") if isinstance(envelope, dict) else None
