# Environment

The solve image is pinned to `python:3.12.8-slim-bookworm` and built
from the repository root context so `Dockerfile` and
`environment/Dockerfile` describe the same image. Only the starter
workspace, the seeded fixtures in `fixtures/dispatch_seed.json`, the
instruction and `task.yaml` are copied in. Tests, solutions, checkpoints
and verification artifacts stay outside the solve container. Nothing is
installed at build time; the standard library is the whole runtime, so
the build works offline once the base image is present.
