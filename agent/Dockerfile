FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

# Install locked dependencies first for fast layer caching
COPY pyproject.toml uv.lock README.md .python-version ./
COPY src ./src
RUN uv sync --frozen --no-dev

# Runtime data directory for optional phrase cache (non-secret)
RUN mkdir -p /app/data/tts_cache

CMD ["uv", "run", "--no-dev", "python", "-m", "conversely_agent.main", "start"]
