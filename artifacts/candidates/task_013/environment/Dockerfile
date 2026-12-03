FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends git patch \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN git clone https://github.com/pallets/click.git /app \
    && git checkout 874ca2bc1c30d93a4ac6e36a15ed685eafe89097 \
    && pip install --no-cache-dir -e . pytest
