FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends git patch \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN mkdir -p /app && cd /app \
    && git init \
    && git remote add origin https://github.com/pallets/click.git \
    && git fetch --depth 1 origin 874ca2bc1c30d93a4ac6e36a15ed685eafe89097 \
    && git checkout FETCH_HEAD \
    && rm -rf .git \
    && pip install --no-cache-dir --no-build-isolation --no-deps -e . \
    && pip install --no-cache-dir pytest==8.3.5
