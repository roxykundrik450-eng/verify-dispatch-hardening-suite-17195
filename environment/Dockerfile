FROM python:3.12.8-slim-bookworm

# Same pinned solve image as the repository root Dockerfile, kept here
# for Harbor layouts that look under environment/. Standard library
# only, no package downloads, no tests or solutions copied in.
WORKDIR /app
COPY src/ /app/src/
COPY db/ /app/db/
COPY environment/fixtures/ /app/fixtures/
COPY instruction.md /app/instruction.md
COPY task.yaml /app/task.yaml
ENV PYTHONPATH=/app/src
CMD ["python3", "-m", "dispatch_hardening"]
