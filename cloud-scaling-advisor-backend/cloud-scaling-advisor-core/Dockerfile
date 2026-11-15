# Образ API. Сборка и запуск — из папки cloud-scaling-advisor-core:
#   docker build -t cloud-scaling-advisor-core .
#   docker run --rm -p 8000:8000 cloud-scaling-advisor-core
# Документация API: http://localhost:8000/docs

FROM python:3.12-slim

# uv — установщик зависимостей (берём готовый бинарник)
COPY --from=ghcr.io/astral-sh/uv:0.13.4 /uv /bin/uv

# libgomp нужен LightGBM
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

# Сначала зависимости: слой кэшируется, пока не меняются pyproject.toml и uv.lock
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Затем код. Датасеты, результаты экспериментов и тесты в образ не попадают
COPY main/model ./main/model
COPY main/experiment ./main/experiment
COPY main/api ./main/api

# Запуск не от root
RUN useradd --create-home appuser
USER appuser

# Пакеты api, model, experiment импортируются относительно папки main
WORKDIR /app/main
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"

CMD ["uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "8000"]
