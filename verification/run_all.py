"""Single offline verification entrypoint.

Default mode verifies a clean clone without modifying it. With
--write-logs it refreshes the recorded logs, reports and checksum
manifest after an intentional change.
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from check_container import check as check_container
from check_milestones import check_milestones
from check_package import check_package
from harness import ROOT, oracle_run, solve_script_run
from make_manifest import rebuild as rebuild_manifest
from make_manifest import verify as verify_manifest
from model_trial import write_trial_files
from run_mutations import run_mutations
from run_neg_controls import run_controls
from scan_spdx import scan as scan_spdx

VER = ROOT / "verification"


def write_log(name, title, outcome):
    header = "%s\nran=%d failures=%d errors=%d exit_code=%d elapsed_seconds=%s\n\n" % (
        title, outcome["ran"], outcome["failures"], outcome["errors"],
        outcome["exit_code"], outcome["elapsed_seconds"])
    (VER / name).write_text(header + outcome["output"], encoding="utf-8")


def write_json(name, payload):
    (VER / name).write_text(json.dumps(payload, indent=2) + "\n",
                            encoding="utf-8")


def main(argv):
    write_logs = "--write-logs" in argv
    problems = []

    baseline = oracle_run()
    reference = oracle_run("solution/reference.patch")
    alternative = oracle_run("solution/alt_impl.patch")
    print("baseline: ran=%d failures=%d errors=%d exit=%d" % (
        baseline["ran"], baseline["failures"], baseline["errors"],
        baseline["exit_code"]))
    print("reference: ran=%d failures=%d errors=%d exit=%d" % (
        reference["ran"], reference["failures"], reference["errors"],
        reference["exit_code"]))
    print("alternative: ran=%d failures=%d errors=%d exit=%d" % (
        alternative["ran"], alternative["failures"],
        alternative["errors"], alternative["exit_code"]))
    if baseline["exit_code"] == 0:
        problems.append("baseline unexpectedly passed")
    if reference["exit_code"] != 0:
        problems.append("reference failed")
    if alternative["exit_code"] != 0:
        problems.append("alternative failed")
    if not (baseline["ran"] == reference["ran"]
            == alternative["ran"] > 0):
        problems.append("test counts differ across oracle runs")

    solve_plain = solve_script_run(alt=False, pass_path=False)
    solve_alt_path = solve_script_run(alt=True, pass_path=True)
    print("solve.sh no arg: solve_exit=%d tests_exit=%d ran=%d" % (
        solve_plain["solve_exit_code"], solve_plain["exit_code"],
        solve_plain["ran"]))
    print("solve.sh ALT=1 with path: solve_exit=%d tests_exit=%d ran=%d"
          % (solve_alt_path["solve_exit_code"],
             solve_alt_path["exit_code"], solve_alt_path["ran"]))
    for label, outcome in (("solve.sh no arg", solve_plain),
                           ("solve.sh ALT=1 with path", solve_alt_path)):
        if outcome["solve_exit_code"] != 0 or outcome["exit_code"] != 0:
            problems.append("%s failed" % label)

    controls = run_controls()
    rejected = sum(1 for c in controls if c["rejected"])
    print("negative controls rejected: %d/%d" % (rejected, len(controls)))
    if rejected != len(controls):
        problems.append("a negative control was accepted")

    mutations = run_mutations()
    print("mutants killed: %d/%d rate=%.4f elapsed=%.3fs" % (
        mutations["killed"], mutations["total"],
        mutations["kill_rate"], mutations["elapsed_seconds"]))
    if mutations["kill_rate"] < mutations["floor"]:
        problems.append("mutation kill rate below floor")

    milestones = check_milestones()
    print("milestones ok=%s checkpoints=%d trace=%d" % (
        milestones["ok"], len(milestones["checkpoints"]),
        milestones["trace_entries"]))
    if not milestones["ok"]:
        problems.append("milestone check failed: %s"
                        % milestones["problems"])

    package = check_package()
    print("package ok=%s src_files=%d src_bytes=%d dup=%.4f "
          "test_bytes=%d sql_files=%d" % (
              package["ok"], package["src_files"], package["src_bytes"],
              package["duplicate_line_ratio"], package["test_bytes"],
              package["sql_files"]))
    if not package["ok"]:
        problems.append("package check failed: %s" % package["problems"])

    spdx = scan_spdx()
    print("spdx ok=%s third_party=%s copyleft=%s" % (
        spdx["ok"], spdx["third_party_imports"],
        spdx["copyleft_dependencies"]))
    if not spdx["ok"]:
        problems.append("spdx scan failed")

    container = check_container()
    print("container ok=%s base=%s services=%s "
          "docker_build_run_locally=%s" % (
              container["ok"], container["base_image"],
              container["services"],
              container["docker_build_run_locally"]))
    if not container["ok"]:
        problems.append("container check failed: %s"
                        % container["problems"])

    for name in ("model_trial_log.jsonl", "model_trial_report.md",
                 "anti_cheat_audit.md"):
        if not write_logs and not (VER / name).exists():
            problems.append("missing verification/%s" % name)

    if write_logs:
        write_log("baseline_fail.log",
                  "Untouched starter against behavior suite (must fail)",
                  baseline)
        write_log("reference_pass.log",
                  "Reference patch against behavior suite (must pass)",
                  reference)
        write_log("alternative_pass.log",
                  "Alternate patch against behavior suite (must pass)",
                  alternative)
        lines = ["Negative controls: partial fixes must be rejected", ""]
        for control in controls:
            lines.append("%s %s rejected=%s ran=%d failures=%d errors=%d "
                         "exit_code=%d" % (
                             control["id"], control["name"],
                             control["rejected"], control["ran"],
                             control["failures"], control["errors"],
                             control["exit_code"]))
        (VER / "neg_controls.log").write_text("\n".join(lines) + "\n",
                                              encoding="utf-8")
        write_json("neg_controls.json", {"controls": controls,
                                         "rejected": rejected,
                                         "total": len(controls)})
        write_json("mutation_report.json", mutations)
        write_json("milestones_report.json", milestones)
        write_json("package_report.json", package)
        write_json("spdx_inventory.json", spdx)
        spdx_md = ["# SPDX inventory", "",
                   "| Component | Version | SPDX license |",
                   "| --- | --- | --- |"]
        for component in spdx["components"]:
            spdx_md.append("| %s | %s | %s |" % (
                component["name"], component["version"],
                component["spdx"]))
        spdx_md += ["", "Third party imports: none. Declared "
                    "dependencies: none. Copyleft dependencies: none.",
                    ""]
        (VER / "spdx_inventory.md").write_text("\n".join(spdx_md),
                                               encoding="utf-8")
        write_json("container_check.json", container)
        trial = write_trial_files()
        print("isolated replay: passed=%s tests=%d baseline_failures=%d "
              "wait_ms=%d" % (trial["passed"], trial["tests_ran"],
                              trial["failures"], trial["wait_ms"]))
        if not trial["passed"]:
            problems.append("isolated replay contrast failed")
        milestones = check_milestones()
        print("milestones after write ok=%s" % milestones["ok"])
        if milestones["ok"]:
            problems = [p for p in problems
                        if not p.startswith("milestone check failed")]
            write_json("milestones_report.json", milestones)
        package = check_package()
        print("package after write ok=%s" % package["ok"])
        if package["ok"]:
            problems = [p for p in problems
                        if not p.startswith("package check failed")]
            write_json("package_report.json", package)
        count = rebuild_manifest()
        print("manifest entries: %d" % count)

    sha_ok, sha_problems = verify_manifest()
    print("sha256 manifest: %d files OK" % sha_ok)
    if sha_problems:
        problems.append("sha256 manifest verification failed: %s"
                        % "; ".join(sha_problems[:5]))

    if problems:
        print("FAIL: " + "; ".join(problems))
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
