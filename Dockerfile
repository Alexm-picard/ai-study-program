# ============================================================================
# Stage 1: builder — compiles C extensions and installs all Python deps
# ============================================================================
FROM python:3.11.9-slim AS builder

# Build tools needed to compile psycopg2, rapidocr-onnxruntime, etc.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY requirements.lock .

# Install into a self-contained directory so we can copy only the wheels
RUN pip install --no-cache-dir --prefix=/install -r requirements.lock


# ============================================================================
# Stage 2: runtime — lean image with no build tools
# ============================================================================
FROM python:3.11.9-slim AS runtime

# Runtime libpq only (no gcc or dev headers)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root user for least-privilege operation
RUN groupadd --gid 1001 appgroup && \
    useradd --uid 1001 --gid appgroup --no-create-home --shell /sbin/nologin appuser

# Copy compiled wheels from builder
COPY --from=builder /install /usr/local

WORKDIR /app

# Copy application source — owned by root, readable by appuser
COPY api/ api/
COPY models/ models/
COPY services/ services/
COPY workers/ workers/
COPY alembic/ alembic/
COPY alembic.ini .
COPY scripts/ scripts/

RUN chmod +x scripts/start.sh

# Drop privileges
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["bash", "scripts/start.sh"]
