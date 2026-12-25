# The throw-away container each submission runs in when SANDBOX=docker. Build from the repo root:
#   docker build -f sandbox/Dockerfile -t interview-sandbox:latest .
FROM node:22-slim AS node
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libseccomp2 && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir pyseccomp==0.1.2
COPY --from=node /usr/local/bin/node /usr/local/bin/node
WORKDIR /sandbox
COPY backend/app/__init__.py app/__init__.py
COPY backend/app/sandbox/ app/sandbox/
# Runs as nobody with no network, a read-only filesystem and no capabilities (set by the worker's docker run).
ENTRYPOINT ["python", "-B", "-m", "app.sandbox.entry"]
