"""Shared helpers for oracle contrast runs in isolated copies."""

import os
import pathlib
import re
import shutil
import subprocess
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
    patch = repo / patch_rel
    result = subprocess.run(
        ["git", "apply", str(patch)], cwd=repo,
        capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        result = subprocess.run(
            ["patch", "-p1", "-i", str(patch)], cwd=repo,
            capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise RuntimeError("patch %s failed: %s" % (patch_rel, result.stderr[:400]))
    return result


def run_tests(repo):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    started = time.monotonic()
    result = subprocess.run(
        ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=repo, env=env, capture_output=True, text=True, timeout=300)
    elapsed = round(time.monotonic() - started, 3)
    output = result.stdout + result.stderr
    ran_match = re.search(r"Ran (\d+) tests", output)
    fail_match = re.search(r"FAILED \(failures=(\d+)(?:, errors=(\d+))?\)", output)
    ran = int(ran_match.group(1)) if ran_match else 0
    failures = int(fail_match.group(1)) if fail_match else 0
    errors = int(fail_match.group(2) or 0) if fail_match else 0
    return {
        "exit_code": result.returncode,
        "output": output,
        "ran": ran,
        "failures": failures,
        "errors": errors,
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
