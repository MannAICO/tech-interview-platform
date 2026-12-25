# Stage 1: build the React frontend
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build -- --outDir /web/dist

# Stage 2: the API, the workers, and the runtimes candidates' code runs on (Python 3 and Node.js)
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libseccomp2 && rm -rf /var/lib/apt/lists/*
COPY --from=web /usr/local/bin/node /usr/local/bin/node
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist ./app/static
# The worker needs root to switch each run to a throw-away user id. /app is closed to everyone else, so candidates'
# code can't read the source, the reference solutions or the server's environment.
RUN chmod -R go-rwx /app
EXPOSE 8000
# migrate + seed (idempotent), then serve; PORT is set by hosts like Render
CMD ["sh", "-c", "python -m scripts.bootstrap && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
