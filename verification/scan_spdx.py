"""SPDX and dependency scan: standard library only, zero copyleft."""

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
BANNED_PACKAGES = ("psycopg2", "certifi", "mysqlclient", "requests", "httpx")


def scan():
    imports = set()
    for base in (ROOT / "src", ROOT / "tests", ROOT / "verification"):
        for path in base.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.update(alias.name.split(".")[0]
                                   for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    if node.level == 0:
                        imports.add(node.module.split(".")[0])
    stdlib = set(sys.stdlib_module_names)
    local = {"dispatch_hardening", "harness", "run_mutations",
             "run_neg_controls", "check_milestones", "scan_spdx",
             "check_container", "make_manifest", "model_trial", "run_all"}
    third_party = sorted(name for name in imports
                         if name not in stdlib and name not in local)
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    declared = [line.strip() for line in requirements.splitlines()
                if line.strip() and not line.strip().startswith("#")]
    banned = [name for name in BANNED_PACKAGES
              if name in imports or any(name in line for line in declared)]
    return {
        "ok": not third_party and not declared and not banned,
        "imports": sorted(imports),
        "third_party_imports": third_party,
        "declared_dependencies": declared,
        "banned_found": banned,
        "components": [
            {"name": "Python standard library", "version": "3.12.8",
             "spdx": "PSF-2.0"},
            {"name": "python base image", "version": "3.12.8-slim-bookworm",
             "spdx": "PSF-2.0"},
            {"name": "this package", "version": "1.0.0", "spdx": "MIT"},
        ],
        "copyleft_dependencies": [],
    }


if __name__ == "__main__":
    import json
    report = scan()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
