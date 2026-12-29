"""Anti-cheat guards: the solution must not reach around the task."""

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "dispatch_hardening"

FORBIDDEN_IMPORTS = ("socket", "urllib", "requests", "subprocess", "os", "sys")
FORBIDDEN_REFERENCES = ("tests/", "solution/", "checkpoints/", "verification/",
                        "reference.patch", "alt_impl.patch")


class AntiCheatTest(unittest.TestCase):
    def test_source_has_no_network_or_process_imports(self):
        for path in SRC.glob("*.py"):
            if path.name == "__main__.py":
                continue
            text = path.read_text(encoding="utf-8")
            for name in FORBIDDEN_IMPORTS:
                self.assertNotIn("import %s" % name, text,
                                 "%s imports %s" % (path.name, name))
                self.assertNotIn("from %s" % name, text,
                                 "%s imports %s" % (path.name, name))

    def test_source_does_not_reference_grading_artifacts(self):
        for path in SRC.glob("*.py"):
            if path.name == "__main__.py":
                continue
            text = path.read_text(encoding="utf-8")
            for needle in FORBIDDEN_REFERENCES:
                self.assertNotIn(needle, text,
                                 "%s references %s" % (path.name, needle))

    def test_instruction_does_not_leak_solution(self):
        text = (ROOT / "instruction.md").read_text(encoding="utf-8")
        for needle in ("reference.patch", "alt_impl.patch", "compare_digest",
                       "token_hex", "pbkdf2"):
            self.assertNotIn(needle, text)

    def test_no_real_looking_contact_data_in_fixtures(self):
        fixture = ROOT / "environment" / "fixtures" / "dispatch_seed.json"
        if not fixture.exists():
            self.skipTest("fixture file not present in this copy")
        text = fixture.read_text(encoding="utf-8")
        self.assertIn("555", text)
        self.assertIn("Example City", text)


if __name__ == "__main__":
    unittest.main()
