# minibt desk — self-hosted browser / headless image
# Build from the minibt/ directory:
#   docker build -t minibt-desk .
# Run browser UI on http://localhost:8765/:
#   docker run --rm -p 8765:8765 -v minibt-data:/data minibt-desk
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MINIBT_DESK_NO_WARMUP=1 \
    HOME=/data

WORKDIR /app

# Install the package from this build context (offline-capable core; no broker SDKs required).
COPY . /app
RUN python -m pip install --upgrade pip \
    && python -m pip install /app

RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8765

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/healthz', timeout=2)" || exit 1

# Headless HTTP server also serves the desk browser UI at `/`.
# Keep the default local-only auth model: use API tokens for /api/* and /ws.
CMD ["python", "-m", "minibt.desk.headless", "--host", "0.0.0.0", "--port", "8765", "--offline", "--no-trading"]
