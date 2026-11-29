FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CLICK_BENCH_ENV=production \
    CLICK_BENCH_DEBUG=false \
    CLICK_BENCH_TRUST_PROXY=1 \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app

# Install git and patch for isolated worktree sandboxing
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    patch \
    && rm -rf /var/lib/apt/lists/*

# Copy packaging configuration and source code
COPY pyproject.toml README.md ./
COPY src/ ./src/

# Install python dependencies and CLI
RUN pip install --no-cache-dir -e .

# Copy repository assets and pre-verified task artifacts
COPY target_repo/ ./target_repo/
COPY artifacts/ ./artifacts/
COPY scripts/ ./scripts/

# Generate static assets for hybrid hosting
RUN python scripts/build_static.py

# Security: Run as non-root user
RUN groupadd --gid 1001 appuser && \
    useradd --uid 1001 --gid 1001 --create-home appuser && \
    chown -R appuser:appuser /app /tmp
USER appuser

EXPOSE 8000

# Start click-bench FastAPI server with dynamic PORT binding
CMD ["sh", "-c", "click-bench serve --host ${HOST:-0.0.0.0} --port ${PORT:-8000}"]
