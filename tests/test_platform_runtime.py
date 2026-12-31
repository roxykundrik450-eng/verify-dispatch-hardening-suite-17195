"""Platform wiring checks: drivers, HTTP, compose and reachability.

These assertions describe the deployment shape around the desk, so
they hold on the untouched starter and on every hardened variant.
Live values are read from the environment when servers are
configured; offline runs check the memory backend shape instead.
"""

import ast
import collections
import hashlib
import os
import pathlib
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "dispatch_hardening"
LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))


def module_imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 1:
            if node.module:
                names.add(node.module.split(".")[0])
            else:
                names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("dispatch_hardening."):
                    names.add(alias.name.split(".")[1])
    return names


class PlatformRuntimeTest(unittest.TestCase):
    def test_every_module_is_import_reachable(self):
        modules = {path.stem for path in SRC.glob("*.py")}
        seen = set()
        queue = ["__main__", "__init__", "cli"]
        while queue:
            name = queue.pop()
            if name in seen or name not in modules:
                continue
            seen.add(name)
            queue.extend(module_imports(SRC / (name + ".py")))
        self.assertEqual(modules, seen)

    def test_main_entry_executes_every_module(self):
        from dispatch_hardening.cli import demo_summary

        executed = set()

        def tracer(frame, event, arg):
            filename = pathlib.Path(
                frame.f_code.co_filename).resolve()
            if filename.parent == SRC.resolve():
                executed.add(filename.stem)
            return tracer

        import importlib

        import dispatch_hardening

        previous = sys.gettrace()
        sys.settrace(tracer)
        try:
            importlib.reload(dispatch_hardening)
            summary = demo_summary()
        finally:
            sys.settrace(previous)
        modules = {path.stem for path in SRC.glob("*.py")}
        # __main__ runs when the package is launched as a module;
        # importing the CLI covers every other module file.
        self.assertEqual(modules - {"__main__"}, executed)
        self.assertEqual(200, summary["http_status"])
        self.assertEqual("ok", summary["health"]["status"])
        if LIVE:
            self.assertEqual("postgres",
                             summary["persistence"]["postgres"])
            self.assertEqual("redis", summary["persistence"]["redis"])
            self.assertEqual("ok", summary["health"]["postgres"])
            self.assertEqual("ok", summary["health"]["redis"])
        else:
            self.assertEqual("memory",
                             summary["persistence"]["postgres"])
            self.assertEqual("memory", summary["persistence"]["redis"])

    def test_http_health_route_on_real_socket(self):
        from dispatch_hardening.http_service import self_check

        probe = self_check()
        self.assertEqual(200, probe["status"])
        self.assertEqual("ok", probe["health"]["status"])
        if LIVE:
            self.assertEqual("ok", probe["health"]["postgres"])
            self.assertEqual("ok", probe["health"]["redis"])

    def test_health_and_persist_shapes_offline_and_live(self):
        from dispatch_hardening.service import (
            health_probe, persist_board_snapshot, seeded_service,
        )

        offline = health_probe({})
        self.assertEqual("not_configured", offline["postgres"])
        self.assertEqual("not_configured", offline["redis"])
        desk = seeded_service()
        result = persist_board_snapshot(desk, env={})
        self.assertEqual("memory", result["postgres"]["backend"])
        self.assertEqual("memory", result["redis"]["backend"])
        self.assertEqual(4, result["totals"]["count"])
        if LIVE:
            live = health_probe()
            self.assertEqual("ok", live["postgres"])
            self.assertEqual("ok", live["redis"])
            persisted = persist_board_snapshot(desk)
            self.assertEqual("postgres",
                             persisted["postgres"]["backend"])
            self.assertEqual("redis", persisted["redis"]["backend"])
            self.assertTrue(persisted["redis"]["ping"])
            self.assertGreater(persisted["redis"]["ttl_seconds"], 0)

    def test_real_driver_wiring_is_present(self):
        pg_text = (SRC / "pg_repository.py").read_text(
            encoding="utf-8")
        self.assertIn("import pg8000.dbapi", pg_text)
        self.assertIn("pg8000.dbapi.connect", pg_text)
        self.assertIn("SELECT 1", pg_text)
        self.assertIn("finally:", pg_text)
        redis_text = (SRC / "redis_cache.py").read_text(
            encoding="utf-8")
        self.assertIn("import redis", redis_text)
        self.assertIn("redis.Redis", redis_text)
        for command in ("client.ping()", "client.setex(",
                        "client.get(", "client.delete(",
                        "client.sadd("):
            self.assertIn(command, redis_text)
        http_text = (SRC / "http_service.py").read_text(
            encoding="utf-8")
        self.assertIn("ThreadingHTTPServer", http_text)
        self.assertIn('"/health"', http_text)

    def test_lockfile_dockerfile_and_compose_shape(self):
        lock = (ROOT / "requirements.lock").read_text(
            encoding="utf-8")
        self.assertIn("pg8000==1.31.2", lock)
        self.assertIn("redis==5.2.1", lock)
        dockerfile = (ROOT / "Dockerfile").read_text(
            encoding="utf-8")
        self.assertIn(
            "pip install --no-cache-dir -r requirements.lock",
            dockerfile)
        self.assertIn("PYTHONDONTWRITEBYTECODE=1", dockerfile)
        self.assertIn("PYTHONUNBUFFERED=1", dockerfile)
        for copied in ("COPY requirements.lock", "COPY src/",
                       "COPY db/init/", "COPY fixtures/",
                       "COPY instruction.md"):
            self.assertIn(copied, dockerfile)
        for forbidden in ("COPY tests", "COPY verifier",
                          "COPY solution", "COPY checkpoints",
                          "COPY audit", "COPY verification"):
            self.assertNotIn(forbidden, dockerfile)
        compose = (ROOT / "docker-compose.yml").read_text(
            encoding="utf-8")
        for needle in ("postgres:16.4-alpine", "redis:7.2-alpine",
                       "pg_isready", "redis-cli", "ping",
                       "driver: bridge", "internal: true",
                       "PGHOST: db", "REDIS_HOST: cache",
                       "API_BASE_URL: http://api:8080",
                       'REQUIRE_LIVE_INFRA: "1"',
                       "condition: service_healthy"):
            self.assertIn(needle, compose)
        self.assertNotIn("network_mode: none", compose)
        for service in ("db:", "cache:", "api:", "solve:",
                        "verify:"):
            self.assertIn("\n  " + service, compose)

    def test_no_duplicate_files_and_single_sql_home(self):
        groups = collections.defaultdict(list)
        for path in ROOT.rglob("*"):
            if not path.is_file():
                continue
            parts = path.relative_to(ROOT).parts
            if ".git" in parts or "__pycache__" in parts:
                continue
            if path.suffix == ".pyc":
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            groups[digest].append(str(path.relative_to(ROOT)))
        duplicates = [names for names in groups.values()
                      if len(names) > 1]
        self.assertEqual([], duplicates)
        sql_files = [path for path in ROOT.rglob("*.sql")
                     if ".git" not in path.parts]
        self.assertTrue(sql_files)
        for path in sql_files:
            self.assertEqual(
                ("db", "init"),
                path.relative_to(ROOT).parts[:2],
                "sql outside db/init: %s" % path)


if __name__ == "__main__":
    unittest.main()
