"""Run one milestone checkpoint against an isolated copy.

M1 characterizes the untouched starter. M2 and M3 apply the
reference evolution in a disposable copy and run the identity and
data flow selections. M4 runs the anti-cheat and operations
selections on the evolved copy and confirms the package evidence
files are present in the original tree. Nothing in the original
tree is modified.
"""

import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
IGNORE = shutil.ignore_patterns(".git", "__pycache__", "*.pyc")

SELECTIONS = {
    "M1": (False, [
        "tests.test_dispatch_hardening.HappyPathTest",
        "tests.test_dispatch_operations",
    ]),
    "M2": (True, [
        "tests.test_dispatch_hardening.RoleCheckTest",
        "tests.test_dispatch_hardening.SessionAndLoginTest",
        "tests.test_dispatch_hardening.SignedAssignmentTest",
    ]),
    "M3": (True, [
        "tests.test_dispatch_hardening.ExportMaskingTest",
        "tests.test_dispatch_hardening.AuditChainTest",
        "tests.test_dispatch_hardening.RetentionPurgeTest",
        "tests.test_dispatch_hardening.BoundaryAndLegacyTest",
    ]),
    "M4": (True, [
        "tests.test_anti_cheat",
        "tests.test_dispatch_operations",
        "tests.test_platform_runtime",
    ]),
}

EVIDENCE = (
    "milestones/DAG.json", "docker-compose.yml",
    "db/init/001_schema.sql", "db/init/002_seed.sql",
    "db/init/003_views.sql", "requirements.lock",
    "verification/SHA256SUMS", "verification/mutation_report.json",
    "tests/test_live_integration.py",
)


def apply_reference(repo):
    applier_path = repo / "solution" / "apply_patch.py"
    spec = importlib.util.spec_from_file_location("apply_patch",
                                                  applier_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.apply_patch(repo, "solution/reference.patch")


def main(argv):
    milestone = argv[1] if len(argv) > 1 else ""
    if milestone not in SELECTIONS:
        print("usage: run_checkpoint.py M1|M2|M3|M4", file=sys.stderr)
        return 2
    evolve, selection = SELECTIONS[milestone]
    if milestone == "M4":
        missing = [name for name in EVIDENCE
                   if not (ROOT / name).exists()]
        if missing:
            print("M4 evidence missing: %s" % missing)
            return 1
    tmp = tempfile.mkdtemp(prefix="dispatch-checkpoint-")
    repo = pathlib.Path(tmp) / "repo"
    try:
        shutil.copytree(ROOT, repo, ignore=IGNORE)
        if evolve:
            apply_reference(repo)
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join(
            [str(repo / "src"), str(repo)])
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        for name in ("REQUIRE_LIVE_INFRA", "PGHOST", "REDIS_HOST",
                     "API_BASE_URL"):
            env.pop(name, None)
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest"] + selection,
            cwd=repo, env=env, capture_output=True, text=True,
            timeout=300)
        output = (result.stdout + result.stderr).strip()
        tail = output.splitlines()[-3:] if output else []
        for line in tail:
            print(line)
        print("%s checkpoint exit=%d selection=%s" % (
            milestone, result.returncode, ",".join(selection)))
        return result.returncode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
