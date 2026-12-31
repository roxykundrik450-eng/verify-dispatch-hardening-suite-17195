"""SPDX and dependency scan: pinned permissive drivers, zero copyleft.

Read only by default: the report prints to stdout and nothing in
the tree changes. Pass --out-dir DIR to write spdx_inventory.json
into DIR instead, which is how a checkpoint or an external audit
collects the inventory without dirtying the workspace.
"""

import ast
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
BANNED_PACKAGES = ("psycopg2", "certifi", "mysqlclient", "httpx")
COPYLEFT_MARKERS = ("GPL", "AGPL", "LGPL")
ALLOWED_EXTERNAL = {"pg8000", "redis"}

COMPONENTS = [
    {"name": "verify-dispatch-hardening-suite original material",
     "version": "3.0.0", "spdx": "MIT",
     "role": "task, starter, solutions, verifier"},
    {"name": "Python", "version": "3.12.8", "spdx": "PSF-2.0",
     "role": "runtime and standard library"},
    {"name": "python base image slim-bookworm", "version": "3.12.8",
     "spdx": "PSF-2.0",
     "role": "pinned solve image, python:3.12.8-slim-bookworm"},
    {"name": "postgres alpine image", "version": "16.4",
     "spdx": "PostgreSQL",
     "role": "compose db service, postgres:16.4-alpine"},
    {"name": "redis alpine image", "version": "7.2",
     "spdx": "BSD-3-Clause",
     "role": "compose cache service, redis:7.2-alpine"},
    {"name": "asn1crypto", "version": "1.5.1", "spdx": "MIT",
     "role": "transitive dependency of scramp"},
    {"name": "pg8000", "version": "1.31.2", "spdx": "BSD-3-Clause",
     "role": "direct Postgres DB-API driver"},
    {"name": "python-dateutil", "version": "4.0.0",
     "spdx": "Apache-2.0 OR BSD-3-Clause",
     "role": "transitive dependency of pg8000"},
    {"name": "redis", "version": "5.2.1", "spdx": "MIT",
     "role": "direct Redis client"},
    {"name": "scramp", "version": "1.5.0", "spdx": "BSD-3-Clause",
     "role": "transitive dependency of pg8000"},
    {"name": "tzdata", "version": "2026.6", "spdx": "Apache-2.0",
     "role": "transitive dependency of python-dateutil"},
]


def _imports():
    imports = set()
    for base in (ROOT / "src", ROOT / "tests", ROOT / "verification",
                 ROOT / "checkpoints"):
        for path in base.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.update(alias.name.split(".")[0]
                                   for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    if node.level == 0:
                        imports.add(node.module.split(".")[0])
    return imports


def scan():
    imports = _imports()
    stdlib = set(sys.stdlib_module_names)
    local = {"dispatch_hardening", "harness", "run_mutations",
             "run_neg_controls", "check_milestones", "scan_spdx",
             "check_container", "check_package", "make_manifest",
             "run_all", "tests"}
    third_party = sorted(name for name in imports
                         if name not in stdlib and name not in local)
    lock_text = (ROOT / "requirements.lock").read_text(
        encoding="utf-8")
    declared = [line.strip() for line in lock_text.splitlines()
                if line.strip() and not line.strip().startswith("#")]
    declared_names = {line.split("==")[0] for line in declared}
    component_names = {component["name"] for component in COMPONENTS}
    missing = sorted(declared_names - component_names)
    banned = [name for name in BANNED_PACKAGES
              if name in imports or name in declared_names]
    unexpected = sorted(set(third_party) - ALLOWED_EXTERNAL)
    provenance = (ROOT / "LICENSE_AND_PROVENANCE.md").read_text(
        encoding="utf-8")
    undocumented = sorted(name for name in declared_names
                          if name not in provenance)
    copyleft = [component["name"] for component in COMPONENTS
                if any(marker in component["spdx"]
                       for marker in COPYLEFT_MARKERS)]
    problems = []
    if missing:
        problems.append("lockfile entries missing from inventory: %s"
                        % missing)
    if banned:
        problems.append("banned packages present: %s" % banned)
    if unexpected:
        problems.append("unexpected third party imports: %s"
                        % unexpected)
    if undocumented:
        problems.append("dependencies missing from provenance: %s"
                        % undocumented)
    if copyleft:
        problems.append("copyleft components: %s" % copyleft)
    return {
        "ok": not problems,
        "passed": not problems,
        "problems": problems,
        "components": COMPONENTS,
        "runtime_imports": sorted(
            name for name in imports if name in stdlib
            or name in ALLOWED_EXTERNAL),
        "external_runtime_imports": sorted(
            set(third_party) & ALLOWED_EXTERNAL),
        "third_party_imports": third_party,
        "declared_dependencies": declared,
        "banned_found": banned,
        "copyleft_dependencies": copyleft,
    }


def main(argv):
    report = scan()
    out_dir = None
    args = list(argv)
    if "--out-dir" in args:
        index = args.index("--out-dir")
        if index + 1 >= len(args):
            print("usage: scan_spdx.py [--out-dir DIR]",
                  file=sys.stderr)
            return 2
        out_dir = pathlib.Path(args[index + 1])
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / "spdx_inventory.json"
        target.write_text(json.dumps(report, indent=2) + "\n",
                          encoding="utf-8")
        print("spdx inventory written to %s" % target)
    else:
        print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
