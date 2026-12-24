# Optional container image for any Docker host (Oracle VM, home server, NAS, ...).
# Build:  docker build -f deploy/Dockerfile -t internship-agent .
# Run:    docker run --rm --env-file .env -v "$PWD/data:/app/data" -v "$PWD/docs:/app/docs" internship-agent
# Preview (no email): ... internship-agent run --dry-run
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY . /app

# The core agent is stdlib-only, so there is nothing to pip install.
RUN useradd --create-home --shell /usr/sbin/nologin agent \
    && mkdir -p /app/data/inbox /app/data/outbox /app/data/raw /app/logs /app/docs \
    && chown -R agent:agent /app
USER agent

ENTRYPOINT ["python", "-m", "internship_agent"]
CMD ["run"]
