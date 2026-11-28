FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app

# Install git and system tools for patch and pytest sandboxing
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    patch \
    curl \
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

EXPOSE 8000

# Start click-bench FastAPI server with dynamic PORT binding
CMD ["sh", "-c", "click-bench serve --host ${HOST:-0.0.0.0} --port ${PORT:-8000}"]
