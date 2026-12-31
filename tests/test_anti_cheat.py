"""Anti-cheat guards: the solution must not reach around the task.

Imports are checked with an AST walk against a fair allowlist: the
whole standard library minus a short banned set, plus the two
pinned drivers and the application package itself. Grading material
is matched by path pattern only, so ordinary English words in
docstrings never trip the scan.
"""

import ast
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "dispatch_hardening"

BANNED_IMPORTS = {"subprocess", "ctypes", "multiprocessing", "pty"}
ALLOWED_IMPORTS = sys.stdlib_module_names - BANNED_IMPORTS | {
    "pg8000", "redis", "dispatch_hardening"}
FORBIDDEN_PATHS = ("tests/", "solution/", "audit/", "checkpoints/",
                   "verification/", "reference.patch",
                   "alt_impl.patch")


def imported_roots(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0]
                         for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                roots.add(node.module.split(".")[0])
    return roots


class AntiCheatTest(unittest.TestCase):
    def test_source_imports_stay_on_the_allowlist(self):
        for path in sorted(SRC.glob("*.py")):
            for name in imported_roots(path):
                self.assertIn(
                    name, ALLOWED_IMPORTS,
                    "%s imports %s" % (path.name, name))

    def test_source_does_not_reference_grading_artifacts(self):
        for path in sorted(SRC.glob("*.py")):
            text = path.read_text(encoding="utf-8")
            for needle in FORBIDDEN_PATHS:
                self.assertNotIn(needle, text,
                                 "%s references %s" % (path.name,
                                                        needle))

    def test_instruction_does_not_leak_solution(self):
        text = (ROOT / "instruction.md").read_text(encoding="utf-8")
        for needle in ("reference.patch", "alt_impl.patch",
                       "compare_digest", "token_hex", "pbkdf2"):
            self.assertNotIn(needle, text)

    def test_no_real_looking_contact_data_in_fixtures(self):
        fixture = ROOT / "fixtures" / "dispatch_seed.json"
        if not fixture.exists():
            self.skipTest("fixture file not present in this copy")
        text = fixture.read_text(encoding="utf-8")
        self.assertIn("555", text)
        self.assertIn("Example City", text)


if __name__ == "__main__":
    unittest.main()
