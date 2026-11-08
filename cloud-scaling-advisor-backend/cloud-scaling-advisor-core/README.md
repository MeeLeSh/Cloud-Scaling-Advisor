# advisor-core

Ядро СППР по масштабированию ИТ-инфраструктуры: прогноз нагрузки микросервиса
по телеметрии и рекомендация числа подов с обоснованием.

## Архитектура

```
телеметрия ──► data ──► forecasting ──► decision ──► services ──► api (FastAPI)
                         (прогноз RPS)   (RPS → поды)                   │
                                │              │                       ▼
                                └──► evaluation (бэктест, метрики) advisor-web
```

| Модуль | Что внутри |
|---|---|
| `data/` | загрузка CSV/Parquet, приведение к регулярному шагу, синтетическая нагрузка |
| `forecasting/` | единый интерфейс `Forecaster` и модели: `seasonal_naive`, `holt_winters`, `lightgbm`, `lstm` (заготовка) |
| `decision/` | перевод прогноза в число подов: `capacity` (запас %), `queueing` (M/M/c, Эрланг C), эмуляция `HPA` |
| `evaluation/` | метрики прогноза (MAE, RMSE, sMAPE, pinball) и решений (нарушения SLA, переплата, под-часы, число изменений), бэктест |
| `services/` | бизнес-логика, которую вызывает API |
| `api/` | HTTP-эндпоинты |

## Запуск

Нужен [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra ml          # зависимости + Holt-Winters и LightGBM
uv run uvicorn advisor_core.main:app --reload
```

Документация API: http://localhost:8000/docs

Тесты и линтер:

```bash
uv run pytest
uv run ruff check .
```

Нейросети (PyTorch) ставятся отдельно: `uv sync --extra ml --extra dl`.

## Данные: Huawei Cloud Private 2023 (основной датасет)

200 сервисов, 141 сутки, поминутно: запросы (абсолютные), число подов, CPU, время выполнения.
Лицензия CC BY 4.0, источник — [sir-lab/data-release](https://github.com/sir-lab/data-release).
Архивы `*_minute.zip` кладутся в `data/raw/huawei_private/`:

```bash
uv run python scripts/prepare_huawei.py prepare                       # zip -> parquet
uv run python scripts/prepare_huawei.py rank --days 14                # рейтинг сервисов
uv run python scripts/prepare_huawei.py export --function 28 --days 14  # ряд с шагом 5 мин
```

## Данные: Alibaba Microservices Trace v2022

13 суток телеметрии микросервисов Alibaba (шаг 1 мин), около 2 ТБ в сжатом виде.
Скрипт читает архивы потоком и сохраняет только агрегаты выбранных сервисов
в `data/processed/alibaba_v2022/`:

```bash
uv run python scripts/fetch_alibaba_v2022.py select --n 20                    # выбрать сервисы
uv run python scripts/fetch_alibaba_v2022.py fetch --end-hour 24 --every 5    # пробно: 1 сутки
uv run python scripts/fetch_alibaba_v2022.py fetch --every 5 --workers 4      # 13 суток
uv run python scripts/fetch_alibaba_v2022.py merge                            # склеить
```

Загрузку можно прерывать — обработанные файлы пропускаются. Ряд сервиса:
`advisor_core.data.alibaba.load_service(path, "MS_123", step="15min")`.

Важно: частота вызовов в трейсе нормирована в [0, 1], абсолютных RPS нет.

## Эндпоинты

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/health` | проверка работоспособности |
| GET | `/api/v1/models` | список моделей и доступность зависимостей |
| POST | `/api/v1/forecast` | прогноз нагрузки со средним и квантилями |
| POST | `/api/v1/recommendations` | рекомендация числа подов и обоснование |
| GET | `/api/v1/demo/series` | синтетическая телеметрия для отладки фронтенда |

## Как добавить модель

1. Создать класс-наследник `Forecaster` в `forecasting/` и реализовать `_fit` и `_predict`.
2. Задать `name`, `description` и `requires` (нужные пакеты).
3. Добавить класс в `_MODELS` в `forecasting/registry.py`.

После этого модель сразу доступна в API, в рекомендациях и в бэктесте.
