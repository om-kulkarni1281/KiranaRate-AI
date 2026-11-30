# syntax=docker/dockerfile:1
# Multi-stage Dockerfile for KiranaIQ Purchase Intelligence Platform

FROM python:3.12-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Final Runtime Image
FROM python:3.12-slim AS runtime

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN groupadd -g 10001 kirana && \
    useradd -u 10001 -g kirana -s /bin/bash -m kirana

# Copy installed packages from builder
COPY --from=builder /root/.local /home/kirana/.local
ENV PATH=/home/kirana/.local/bin:$PATH

# Copy application code
COPY --chown=kirana:kirana . /app

# Ensure persistent directories exist and have proper ownership
RUN mkdir -p /app/data /app/media && \
    chown -R kirana:kirana /app

USER kirana

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
