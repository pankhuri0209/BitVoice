# ─── Stage: runtime ───────────────────────────────────────────────────────────
# Use the official Python 3.11 slim image; install Node.js on top for nunchuk-cli.
FROM python:3.11-slim

# Prevent Python from writing .pyc files and enable unbuffered logs.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# ── System dependencies ────────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        gnupg \
        ca-certificates \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# ── Nunchuk CLI ────────────────────────────────────────────────────────────────
RUN npm install -g nunchuk-cli

# ── Python app ────────────────────────────────────────────────────────────────
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# ── Persistent data directory ─────────────────────────────────────────────────
# Mount a volume here in production so the SQLite DB and nunchuk config survive
# container restarts: -v bitvoice-data:/data
# Set DATABASE_URL=sqlite+aiosqlite:////data/bitvoice.db in your env vars.
RUN mkdir -p /data

# ── Default command ───────────────────────────────────────────────────────────
# Single worker is intentional: the in-memory session store is not shared across
# workers. If you switch to Redis sessions you can increase the worker count.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
