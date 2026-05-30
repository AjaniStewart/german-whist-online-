# syntax=docker/dockerfile:1

# ---- Stage 1: build the frontend ----
FROM node:20-slim AS frontend
WORKDIR /app
# Install deps first for better layer caching.
COPY frontend/package.json frontend/package-lock.json* ./frontend/
RUN cd frontend && npm install
# Source (frontend imports ../shared via the @shared alias, so both must be present).
COPY frontend ./frontend
COPY shared ./shared
RUN cd frontend && npm run build   # emits frontend/dist

# ---- Stage 2: Python runtime serving API + built frontend ----
FROM python:3.12-slim AS runtime
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app/backend
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# Install dependencies from the lockfile (cached unless lock/pyproject change).
COPY backend/pyproject.toml backend/uv.lock backend/README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

# App source, then install the project itself.
COPY backend/src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# Built frontend served as static files from the same process.
# server.py resolves ./static relative to /app/backend.
COPY --from=frontend /app/frontend/dist ./static

EXPOSE 8000
# Shell form so $PORT (injected by Railway) is honored; defaults to 8000 locally.
CMD uv run uvicorn german_whist.server:app --host 0.0.0.0 --port ${PORT:-8000}
