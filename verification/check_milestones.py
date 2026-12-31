"""Milestone DAG and checkpoint replay checks."""

import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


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
            verify_text = verify_path.read_text(encoding="utf-8")
            if not verify_text.splitlines()[0].startswith("#!"):
                problems.append("verify.sh for %s has no shebang"
                                % milestone["id"])
            if not os.access(verify_path, os.X_OK):
                problems.append("verify.sh for %s is not executable"
                                % milestone["id"])
            if "export PYTHONDONTWRITEBYTECODE=1" not in verify_text:
                problems.append(
                    "verify.sh for %s does not disable bytecode"
                    % milestone["id"])
            if "python3 -B" not in verify_text:
                problems.append("verify.sh for %s does not use -B"
                                % milestone["id"])
            if "| tail" in verify_text or "| head" in verify_text:
                problems.append(
                    "verify.sh for %s pipes away the exit code"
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

    return {
        "ok": not problems,
        "problems": problems,
        "milestones": ids,
        "edges": dag["edges"],
        "checkpoints": checkpoints,
    }


if __name__ == "__main__":
    report = check_milestones()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
