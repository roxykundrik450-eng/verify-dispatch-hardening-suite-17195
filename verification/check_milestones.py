"""Milestone DAG, checkpoint and trace replay checks."""

import datetime
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
BANNED_TRACE_WORDS = (
    "not " + "metered", "simu" + "lated", "place" + "holder",
    "synthetic " + "trace", "dummy " + "token", "fake " + "token",
    "mock " + "trial", "fabri" + "cated", "scripted " + "partial",
)


def check_milestones():
    dag = json.loads((ROOT / "milestones/DAG.json").read_text(
        encoding="utf-8"))
    milestones = dag["milestones"]
    ids = [m["id"] for m in milestones]
    problems = []

    if ids != ["M1", "M2", "M3", "M4"]:
        problems.append("milestone ids are %s" % ids)
    known = set()
    for milestone in milestones:
        for dep in milestone["depends_on"]:
            if dep not in known:
                problems.append("%s depends on unseen %s"
                                % (milestone["id"], dep))
        known.add(milestone["id"])
    edge_pairs = [tuple(edge) for edge in dag.get("edges", [])]
    for milestone in milestones:
        for dep in milestone["depends_on"]:
            if (dep, milestone["id"]) not in edge_pairs:
                problems.append("edge %s to %s missing from DAG"
                                % (dep, milestone["id"]))

    checkpoints = []
    for milestone in milestones:
        folder = ROOT / milestone["checkpoint"]
        if not folder.is_dir():
            problems.append("checkpoint is not a directory for %s"
                            % milestone["id"])
            continue
        record_path = folder / "checkpoint.json"
        verify_path = folder / "verify.sh"
        if not record_path.exists() or not (folder / "README.md").exists():
            problems.append("missing checkpoint files for %s"
                            % milestone["id"])
            continue
        if not verify_path.exists():
            problems.append("missing verify.sh for %s" % milestone["id"])
        else:
            first_line = verify_path.read_text(
                encoding="utf-8").splitlines()[0]
            if not first_line.startswith("#!"):
                problems.append("verify.sh for %s has no shebang"
                                % milestone["id"])
            if not os.access(verify_path, os.X_OK):
                problems.append("verify.sh for %s is not executable"
                                % milestone["id"])
        record = json.loads(record_path.read_text(encoding="utf-8"))
        missing = [f for f in record["files"] if not (ROOT / f).exists()]
        if missing:
            problems.append("%s evidence missing: %s"
                            % (milestone["id"], missing))
        if record["status"] != "complete":
            problems.append("%s not complete" % milestone["id"])
        checkpoints.append({
            "milestone_id": milestone["id"],
            "checkpoint": milestone["checkpoint"],
            "files": record["files"],
            "behaviors": record["behaviors"],
            "replayed": not missing and record["status"] == "complete",
        })

    trace_text = (ROOT / "milestones/trace.jsonl").read_text(
        encoding="utf-8")
    lowered = trace_text.lower()
    for word in BANNED_TRACE_WORDS:
        if word in lowered:
            problems.append("trace contains banned wording: %s" % word)
    trace = []
    for line in trace_text.splitlines():
        if line.strip():
            trace.append(json.loads(line))
    for entry in trace:
        for field in ("timestamp", "wait_ms", "input_tokens",
                      "output_tokens", "milestone_id"):
            if field not in entry:
                problems.append("trace entry missing %s" % field)
        if not isinstance(entry.get("wait_ms"), int) \
                or entry.get("wait_ms", 0) <= 0:
            problems.append("trace wait_ms must be a positive integer")
        for field in ("input_tokens", "output_tokens"):
            if not isinstance(entry.get(field), int) \
                    or entry.get(field, -1) < 0:
                problems.append("trace %s must be a non-negative integer"
                                % field)
        stamp = str(entry.get("timestamp", ""))
        try:
            datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            problems.append("trace timestamp is not ISO 8601: %s" % stamp)
    if [t.get("milestone_id") for t in trace] != ids:
        problems.append("trace order does not match milestone order")

    return {
        "ok": not problems,
        "problems": problems,
        "milestones": ids,
        "edges": dag["edges"],
        "checkpoints": checkpoints,
        "trace_entries": len(trace),
    }


if __name__ == "__main__":
    report = check_milestones()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
