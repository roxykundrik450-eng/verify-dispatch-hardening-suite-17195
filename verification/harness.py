"""Shared helpers for oracle contrast runs in isolated copies."""

import importlib.util
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
IGNORE = shutil.ignore_patterns(".git", "__pycache__", "*.pyc")


def fresh_copy():
    tmp = tempfile.mkdtemp(prefix="dispatch-hardening-")
    dst = pathlib.Path(tmp) / "repo"
    shutil.copytree(ROOT, dst, ignore=IGNORE)
    return dst


def apply_patch(repo, patch_rel):
    # Pure standard library patch application: the verification image
    # has no version-control or patching binaries, so load the bundled
    # applier from the copied tree and apply in-process.
    applier_path = repo / "solution" / "apply_patch.py"
    spec = importlib.util.spec_from_file_location("apply_patch", applier_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        return module.apply_patch(repo, patch_rel)
    except Exception as exc:
        raise RuntimeError("patch %s failed: %s" % (patch_rel, exc))


def run_tests(repo):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for name in ("REQUIRE_LIVE_INFRA", "PGHOST", "REDIS_HOST",
                 "API_BASE_URL"):
        env.pop(name, None)
    started = time.monotonic()
    result = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=repo, env=env, capture_output=True, text=True, timeout=300)
    elapsed = round(time.monotonic() - started, 3)
    output = result.stdout + result.stderr
    ran_match = re.search(r"Ran (\d+) tests", output)
    ran = int(ran_match.group(1)) if ran_match else 0

    def _count(label):
        match = re.search(r"FAILED \([^)]*%s=(\d+)" % label, output)
        return int(match.group(1)) if match else 0

    failures = _count("failures")
    errors = _count("errors")
    skipped_match = re.search(r"skipped=(\d+)", output)
    skipped = int(skipped_match.group(1)) if skipped_match else 0
    return {
        "exit_code": result.returncode,
        "output": output,
        "ran": ran,
        "failures": failures,
        "errors": errors,
        "skipped": skipped,
        "elapsed_seconds": elapsed,
    }


def oracle_run(patch_rel=None):
    repo = fresh_copy()
    try:
        if patch_rel:
            apply_patch(repo, patch_rel)
        return run_tests(repo)
    finally:
        shutil.rmtree(repo.parent, ignore_errors=True)


def solve_script_run(alt=False, pass_path=False):
    """Apply a patch through solution/solve.sh in a fresh copy.

    With pass_path the script is invoked from outside the copy with
    the copy path as its argument; without it the script runs from
    inside the copy with no argument. Both forms must apply cleanly
    and the behavior suite must pass afterwards.
    """
    repo = fresh_copy()
    try:
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        if alt:
            env["ALT"] = "1"
        if pass_path:
            command = ["bash", str(repo / "solution" / "solve.sh"),
                       str(repo)]
            cwd = repo.parent
        else:
            command = ["bash", "solution/solve.sh"]
            cwd = repo
        applied = subprocess.run(command, cwd=cwd, env=env,
                                 capture_output=True, text=True,
                                 timeout=120)
        outcome = run_tests(repo)
        outcome["solve_exit_code"] = applied.returncode
        outcome["solve_output"] = applied.stdout + applied.stderr
        outcome["alt"] = alt
        outcome["pass_path"] = pass_path
        return outcome
    finally:
        shutil.rmtree(repo.parent, ignore_errors=True)
