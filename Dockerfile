FROM python:3.12.8-slim-bookworm

# Solve image only: starter workspace, database init scripts, seed
# fixtures and instructions. Grading tests, solutions, checkpoints
# and verification artifacts are never copied in. The runtime is pure
# standard library, so the build needs no package downloads beyond
# the pinned base image and the container runs fully offline on the
# internal compose network.
WORKDIR /app
COPY src/ /app/src/
COPY db/ /app/db/
COPY environment/fixtures/ /app/fixtures/
COPY instruction.md /app/instruction.md
COPY task.yaml /app/task.yaml
ENV PYTHONPATH=/app/src
CMD ["python3", "-m", "dispatch_hardening"]
