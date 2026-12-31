"""Static container definition checks.

The authoring sandbox has no Docker daemon, so this checker verifies
the definition that a clean host will build: pinned image with the
locked drivers installed, five compose services with healthchecks
on an internal bridge network, SQL init scripts mounted into
Postgres, and an image that copies no grading material. It records
plainly that the image build and the live compose run were not
executed locally.
"""

import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
FORBIDDEN_COPIES = ("COPY tests", "COPY verifier", "COPY solution",
                    "COPY checkpoints", "COPY audit",
                    "COPY verification", "COPY milestones")
REQUIRED_COPIES = ("COPY requirements.lock", "COPY src/",
                   "COPY db/init/", "COPY fixtures/",
                   "COPY instruction.md")


def check():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    problems = []
    if "FROM python:3.12.8-slim-bookworm" not in dockerfile:
        problems.append("Dockerfile base image not pinned")
    if "pip install --no-cache-dir -r requirements.lock" \
            not in dockerfile:
        problems.append("Dockerfile does not install the lockfile")
    if "PYTHONDONTWRITEBYTECODE=1" not in dockerfile:
        problems.append("Dockerfile does not disable bytecode")
    if "PYTHONUNBUFFERED=1" not in dockerfile:
        problems.append("Dockerfile is not unbuffered")
    for needle in FORBIDDEN_COPIES:
        if needle in dockerfile:
            problems.append("Dockerfile copies %s" % needle)
    for needle in REQUIRED_COPIES:
        if needle not in dockerfile:
            problems.append("Dockerfile missing %s" % needle)
    compose_needs = (
        ("postgres:16.4-alpine", "db service image"),
        ("redis:7.2-alpine", "cache service image"),
        ("pg_isready", "postgres healthcheck"),
        ("redis-cli", "redis healthcheck"),
        ("healthcheck:", "healthchecks"),
        ("driver: bridge", "bridge network driver"),
        ("internal: true", "internal network"),
        ("./db/init:/docker-entrypoint-initdb.d:ro", "sql init mount"),
        ("condition: service_healthy", "healthy depends_on"),
        ("dockerfile: Dockerfile", "service build"),
        ("PGHOST: db", "verify postgres host"),
        ("REDIS_HOST: cache", "verify redis host"),
        ("API_BASE_URL: http://api:8080", "verify api base"),
        ('REQUIRE_LIVE_INFRA: "1"', "verify live flag"),
        ("/health", "api health route"),
    )
    for needle, label in compose_needs:
        if needle not in compose:
            problems.append("compose missing %s" % label)
    for service in ("db:", "cache:", "api:", "solve:", "verify:"):
        if "\n  " + service not in compose:
            problems.append("compose missing service %s" % service)
    if compose.count("healthcheck:") < 3:
        problems.append("compose needs healthchecks on db, cache, api")
    if "network_mode: none" in compose:
        problems.append("compose isolates a service from the network")
    if "ports:" in compose:
        problems.append("compose publishes ports off the internal network")
    sql_files = sorted((ROOT / "db" / "init").glob("*.sql"))
    if len(sql_files) < 3:
        problems.append("db/init needs schema, seed and view scripts")
    docker_present = shutil.which("docker") is not None
    return {
        "ok": not problems,
        "problems": problems,
        "base_image": "python:3.12.8-slim-bookworm",
        "services": ["db", "cache", "api", "solve", "verify"],
        "service_images": ["postgres:16.4-alpine", "redis:7.2-alpine"],
        "sql_init_files": [path.name for path in sql_files],
        "solve_isolated_from": ["/tests", "/solution", "/checkpoints",
                                "/audit", "/verification"],
        "package_installs_at_build": True,
        "lockfile": "requirements.lock",
        "network": "internal bridge network, no published ports",
        "docker_cli_present_locally": docker_present,
        "docker_build_run_locally": False,
        "live_compose_run_locally": False,
        "note": ("No Docker daemon in the authoring sandbox; the "
                 "definition is checked statically here and the "
                 "live compose verify run belongs to the "
                 "acceptance host."),
    }


if __name__ == "__main__":
    import json
    report = check()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
