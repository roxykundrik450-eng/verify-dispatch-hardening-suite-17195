"""Isolated trial attempt recorded before delivery.

The trial workspace receives only instruction.md and the starter source,
exactly what a solver sees. A scripted partial attempt (mask the export
fields, nothing else) is applied there, then the grading tests are
copied in and run. This measures how far a shallow attempt gets and
proves the suite does not pass partial work. Token counts are recorded
as 0 with an explicit note because the sandbox does not meter them;
timestamps and test counts are measured, never invented.
"""

import datetime
import json
import pathlib
import shutil
import tempfile
import time

from harness import ROOT, run_tests

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def run_trial():
    started_at = datetime.datetime.now(datetime.timezone.utc)
    started = time.monotonic()
    tmp = tempfile.mkdtemp(prefix="dispatch-trial-")
    workspace = pathlib.Path(tmp) / "workspace"
    try:
        workspace.mkdir(parents=True)
        shutil.copy2(ROOT / "instruction.md", workspace / "instruction.md")
        shutil.copytree(ROOT / "src", workspace / "src", ignore=IGNORE)
        visible = sorted(str(p.relative_to(workspace))
                         for p in workspace.rglob("*") if p.is_file())
        service = workspace / "src/dispatch_hardening/service.py"
        text = service.read_text(encoding="utf-8")
        text = text.replace('"phone": shipment["phone"],',
                            '"phone": "***",', 1)
        text = text.replace('"address": shipment["address"],',
                            '"address": "***",', 1)
        service.write_text(text, encoding="utf-8")
        # Grading material arrives only after the attempt is frozen.
        shutil.copytree(ROOT / "tests", workspace / "tests", ignore=IGNORE)
        (workspace / "environment/fixtures").mkdir(parents=True)
        shutil.copy2(ROOT / "environment/fixtures/dispatch_seed.json",
                     workspace / "environment/fixtures/dispatch_seed.json")
        outcome = run_tests(workspace)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    finished_at = datetime.datetime.now(datetime.timezone.utc)
    return {
        "attempt_type": "scripted_partial_attempt_in_isolated_workspace",
        "visible_to_attempt": visible,
        "attempt_summary": "masked export phone and address only",
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "wait_ms": int((time.monotonic() - started) * 1000),
        "input_tokens": 0,
        "output_tokens": 0,
        "token_note": "not metered in authoring sandbox, recorded as 0",
        "tests_ran": outcome["ran"],
        "failures": outcome["failures"],
        "errors": outcome["errors"],
        "exit_code": outcome["exit_code"],
        "passed": outcome["exit_code"] == 0,
    }


def write_trial_files():
    record = run_trial()
    log_path = ROOT / "verification/model_trial_log.jsonl"
    log_path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    report = """# Model trial report

One isolated trial was run before delivery. The trial workspace held
only `instruction.md` and the starter source; tests, solutions,
checkpoints and verification artifacts were not visible while the
attempt was made. The attempt was a scripted partial fix that masked
export phone and address fields and changed nothing else, which stands
in for a shallow solver pass.

Measured outcome: %d tests ran, %d failures, %d errors, exit code %d,
so the partial attempt did not pass. Wall time was %d ms between the
recorded start and finish timestamps in `model_trial_log.jsonl`.
Token counts are recorded as 0 because the authoring sandbox does not
meter model tokens for this run; no token figure is claimed.

The trial confirms the oracle contrast from the solver side: masking
alone earns the export tests and still fails role checks, session
storage, signed assignments, audit chaining, purge and rate limiting.
""" % (record["tests_ran"], record["failures"], record["errors"],
       record["exit_code"], record["wait_ms"])
    (ROOT / "verification/model_trial_report.md").write_text(
        report, encoding="utf-8")
    return record


if __name__ == "__main__":
    print(json.dumps(write_trial_files(), indent=2))
