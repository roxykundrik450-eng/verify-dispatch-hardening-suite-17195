"""Static container definition checks.

The authoring sandbox has no Docker daemon, so this checker verifies
the definition that a clean host will build: pinned solve image,
Postgres and Redis services with healthchecks on an internal
network, SQL init scripts mounted into Postgres, and a solve image
that copies no grading material. It records plainly that the image
build was not executed locally.
"""

import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
FORBIDDEN_COPIES = ("COPY tests", "COPY solution", "COPY checkpoints",
                    "COPY verification", "COPY milestones")


def check():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    env_dockerfile = (ROOT / "environment/Dockerfile").read_text(
        encoding="utf-8")
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    problems = []
    for label, text in (("Dockerfile", dockerfile),
                        ("environment/Dockerfile", env_dockerfile)):
        if "FROM python:3.12.8-slim-bookworm" not in text:
            problems.append("%s base image not pinned" % label)
        if "pip install" in text or "apt-get" in text:
            problems.append("%s installs packages at build time" % label)
        for needle in FORBIDDEN_COPIES:
            if needle in text:
                problems.append("%s copies %s" % (label, needle))
        if "COPY src/" not in text:
            problems.append("%s does not copy starter workspace" % label)
        if "COPY db/" not in text:
            problems.append("%s does not copy db init scripts" % label)
    compose_needs = (
        ("postgres:16-alpine", "postgres service image"),
        ("redis:7.2-alpine", "redis service image"),
        ("pg_isready", "postgres healthcheck"),
        ("redis-cli", "redis healthcheck"),
        ("healthcheck:", "healthchecks"),
        ("internal: true", "internal network"),
        ("./db/init:/docker-entrypoint-initdb.d:ro", "sql init mount"),
        ("condition: service_healthy", "healthy depends_on"),
        ("dockerfile: Dockerfile", "solve build"),
    )
    for needle, label in compose_needs:
        if needle not in compose:
            problems.append("compose missing %s" % label)
    if compose.count("healthcheck:") < 2:
        problems.append("compose needs healthchecks on both data services")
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
        "services": ["postgres:16-alpine", "redis:7.2-alpine", "solve"],
        "sql_init_files": [path.name for path in sql_files],
        "solve_isolated_from": ["/tests", "/solution", "/checkpoints",
                                "/verification"],
        "package_installs_at_build": False,
        "network": "internal compose network, no published ports",
        "docker_cli_present_locally": docker_present,
        "docker_build_run_locally": False,
        "note": ("No Docker daemon in the authoring sandbox; definition "
                 "checked statically. Standard library only runtime "
                 "means the solve build needs no downloads beyond the "
                 "pinned base image."),
    }


if __name__ == "__main__":
    import json
    report = check()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
