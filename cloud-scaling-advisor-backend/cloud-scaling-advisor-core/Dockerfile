FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /bin/uv

# libgomp нужен LightGBM
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

# Сначала зависимости — слой кэшируется, пока не меняется pyproject/uv.lock
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra ml --no-install-project

COPY src ./src
RUN uv sync --frozen --no-dev --extra ml

EXPOSE 8000
CMD ["uv", "run", "--no-sync", "uvicorn", "advisor_core.main:app", "--host", "0.0.0.0", "--port", "8000"]
