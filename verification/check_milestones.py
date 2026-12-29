"""Milestone DAG, checkpoint and trace replay checks."""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def check_milestones():
    dag = json.loads((ROOT / "milestones/DAG.json").read_text(encoding="utf-8"))
    milestones = dag["milestones"]
    ids = [m["id"] for m in milestones]
    problems = []

    if ids != ["M1", "M2", "M3", "M4"]:
        problems.append("milestone ids are %s" % ids)
    known = set()
    for milestone in milestones:
        for dep in milestone["depends_on"]:
            if dep not in known:
                problems.append("%s depends on unseen %s" % (milestone["id"], dep))
        known.add(milestone["id"])

    checkpoints = []
    for milestone in milestones:
        folder = ROOT / milestone["checkpoint"]
        record_path = folder / "checkpoint.json"
        if not record_path.exists() or not (folder / "README.md").exists():
            problems.append("missing checkpoint files for %s" % milestone["id"])
            continue
        record = json.loads(record_path.read_text(encoding="utf-8"))
        missing = [f for f in record["files"] if not (ROOT / f).exists()]
        if missing:
            problems.append("%s evidence missing: %s" % (milestone["id"], missing))
        if record["status"] != "complete":
            problems.append("%s not complete" % milestone["id"])
        checkpoints.append({
            "milestone_id": milestone["id"],
            "checkpoint": milestone["checkpoint"],
            "files": record["files"],
            "behaviors": record["behaviors"],
            "replayed": not missing and record["status"] == "complete",
        })

    trace = []
    for line in (ROOT / "milestones/trace.jsonl").read_text(
            encoding="utf-8").splitlines():
        if line.strip():
            trace.append(json.loads(line))
    for entry in trace:
        for field in ("timestamp", "wait_ms", "input_tokens",
                      "output_tokens", "milestone_id"):
            if field not in entry:
                problems.append("trace entry missing %s" % field)
    if [t["milestone_id"] for t in trace] != ids:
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
