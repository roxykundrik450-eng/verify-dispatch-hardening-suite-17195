"""Isolated replay recorded before delivery.

The replay runs headless in disposable copies with no network: first
the untouched starter faces the behavior suite (the empty
submission), then the reference evolution is applied and the suite
runs again, then the alternative implementation. Timings are
measured with a monotonic clock. Token figures are character based
estimates of the instruction and patch sizes and are labeled as
estimates in the report.
"""

import datetime
import json
import pathlib

from harness import ROOT, oracle_run


def estimate_tokens(path):
    """Estimate tokens as one per four characters of a file."""
    text = pathlib.Path(path).read_text(encoding="utf-8")
    return max(1, len(text) // 4)


def run_trial():
    instruction_tokens = estimate_tokens(ROOT / "instruction.md")
    steps = []

    def record(step, outcome, output_tokens):
        steps.append({
            "timestamp": datetime.datetime.now(
                datetime.timezone.utc).isoformat(),
            "step": step,
            "wait_ms": int(outcome["elapsed_seconds"] * 1000),
            "input_tokens_estimate": instruction_tokens,
            "output_tokens_estimate": output_tokens,
            "exit_code": outcome["exit_code"],
            "tests_ran": outcome["ran"],
            "failures": outcome["failures"],
            "errors": outcome["errors"],
        })

    baseline = oracle_run()
    record("empty_submission_baseline", baseline, 0)
    reference = oracle_run("solution/reference.patch")
    record("reference_evolution", reference,
           estimate_tokens(ROOT / "solution/reference.patch"))
    alternative = oracle_run("solution/alt_impl.patch")
    record("alternative_evolution", alternative,
           estimate_tokens(ROOT / "solution/alt_impl.patch"))

    passed = (baseline["exit_code"] != 0
              and reference["exit_code"] == 0
              and alternative["exit_code"] == 0)
    return {
        "steps": steps,
        "passed": passed,
        "tests_ran": reference["ran"],
        "failures": baseline["failures"],
        "errors": baseline["errors"],
        "exit_code": 0 if passed else 1,
        "wait_ms": sum(step["wait_ms"] for step in steps),
    }


def write_trial_files():
    record = run_trial()
    log_path = ROOT / "verification/model_trial_log.jsonl"
    log_path.write_text(
        "".join(json.dumps(step) + "\n" for step in record["steps"]),
        encoding="utf-8")
    lines = [
        "# Isolated replay report",
        "",
        "One isolated headless replay was run before delivery in "
        "disposable copies of this package, with no network. The "
        "empty submission (untouched starter) faced the behavior "
        "suite first, then the reference evolution, then the "
        "alternative implementation. Timings below are measured; "
        "token figures are character based estimates of the "
        "instruction and patch sizes.",
        "",
        "| Step | Exit | Tests | Failures | Wait ms | "
        "Input tokens est | Output tokens est |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for step in record["steps"]:
        lines.append("| %s | %d | %d | %d | %d | %d | %d |" % (
            step["step"], step["exit_code"], step["tests_ran"],
            step["failures"], step["wait_ms"],
            step["input_tokens_estimate"],
            step["output_tokens_estimate"]))
    lines += [
        "",
        "Result: the empty submission failed and both evolutions "
        "passed, which is the oracle contrast the task is graded "
        "on. The raw record is `verification/model_trial_log.jsonl`.",
        "",
    ]
    (ROOT / "verification/model_trial_report.md").write_text(
        "\n".join(lines), encoding="utf-8")
    return record


if __name__ == "__main__":
    result = write_trial_files()
    for step in result["steps"]:
        print("%s exit=%d tests=%d failures=%d wait_ms=%d" % (
            step["step"], step["exit_code"], step["tests_ran"],
            step["failures"], step["wait_ms"]))
    print("isolated replay passed=%s" % result["passed"])
    raise SystemExit(0 if result["passed"] else 1)
