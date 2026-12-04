FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock backend/.python-version backend/
RUN cd backend && UV_PYTHON_DOWNLOADS=never uv sync --frozen --no-dev --no-install-project
COPY backend/ backend/
COPY frontend/ frontend/
# Runs as an unprivileged user; everything it writes (database, AI model cache) lives in /data.
RUN useradd --system --uid 10001 --no-create-home breakpad && mkdir /data && chown breakpad /data
USER breakpad
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8000
WORKDIR /app/backend
# One worker only: the collectors, the Bluesky stream and SQLite live in this one process.
# Behind your own reverse proxy, set FORWARDED_ALLOW_IPS to the proxy's address so visitor IPs are read correctly.
CMD ["/app/backend/.venv/bin/uvicorn", "breakpad.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
