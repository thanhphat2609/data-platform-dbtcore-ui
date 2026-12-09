FROM python:3.13-slim

# git clones projects (ssh for deploy keys); the docker CLI (only the CLI, ~40 MB) starts run
# containers on the host daemon through the mounted socket.
RUN apt-get update && apt-get install -y --no-install-recommends git openssh-client \
    && rm -rf /var/lib/apt/lists/*
COPY --from=docker:28-cli /usr/local/bin/docker /usr/local/bin/docker

RUN pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml ./
RUN uv pip install --system --no-cache -r pyproject.toml
COPY app ./app
COPY migrations ./migrations

ENV PYTHONUNBUFFERED=1
EXPOSE 8000
# Migrations run on startup. --proxy-headers: Caddy sits in front.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
