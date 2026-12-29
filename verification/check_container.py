"""Static container definition checks.

The authoring sandbox has no Docker daemon, so this checker verifies
the definition that a clean host will build: pinned base image, solve
workspace only, no package installs, no network at runtime. It records
plainly that the image build was not executed locally.
"""

import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
FORBIDDEN_COPIES = ("COPY tests", "COPY solution", "COPY checkpoints",
                    "COPY verification", "COPY milestones")


def check():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    env_dockerfile = (ROOT / "environment/Dockerfile").read_text(encoding="utf-8")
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
    if "network_mode: none" not in compose:
        problems.append("compose service is not network isolated")
    if "dockerfile: Dockerfile" not in compose:
        problems.append("compose does not build the root Dockerfile")
    docker_present = shutil.which("docker") is not None
    return {
        "ok": not problems,
        "problems": problems,
        "base_image": "python:3.12.8-slim-bookworm",
        "solve_isolated_from": ["/tests", "/solution", "/checkpoints",
                                "/verification"],
        "package_installs_at_build": False,
        "network_at_runtime": "none",
        "docker_cli_present_locally": docker_present,
        "docker_build_run_locally": False,
        "note": ("No Docker daemon in the authoring sandbox; definition "
                 "checked statically. Standard library only runtime means "
                 "the build needs no downloads beyond the pinned base."),
    }


if __name__ == "__main__":
    import json
    report = check()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
