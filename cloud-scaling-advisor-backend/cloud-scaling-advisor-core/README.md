# cloud-scaling-advisor-core

Ядро СППР по масштабированию ИТ-инфраструктуры: модели масштабирования,
бэктест на телеметрии и API, которое считает затраты сервиса под каждой моделью.

## Структура

| Папка | Что внутри | Описание |
|---|---|---|
| `main/model/` | Модели: Oracle, HPA, Holt-Winters, LightGBM | `main/model/README.md` |
| `main/experiment/` | Бэктест, метрики, запуск из командной строки | `main/experiment/README.md` |
| `main/api/` | HTTP API (FastAPI) | `main/api/README.md` |
| `main/researchDatasets/` | Датасет Huawei и конвертер в Parquet | `converter/README.md` внутри |
| `main/tests/` | Тесты | |
| `previous/` | Первая версия проекта (архив) | |

## Запуск в Docker

Нужен установленный и запущенный Docker Desktop (значок кита в трее без анимации).

### Самый простой способ (Windows)

Двойной щелчок по `docker-run.bat` в этой папке. Скрипт собирает образ, запускает
контейнер в фоне, проверяет API и пишет весь ход в `docker-run.log`.
Если в конце видно `{"status":"ok"}` — всё работает.

### Вручную

В PowerShell из этой папки:

```
docker compose up --build -d
```

- `--build` — пересобрать образ (нужно после изменений в коде или зависимостях);
- `-d` — запустить в фоне; без него логи идут в окно, остановка по `Ctrl+C`.

Первая сборка занимает несколько минут (скачиваются Python и библиотеки),
следующие — секунды, если не менялись `pyproject.toml` и `uv.lock`.

### Проверка

| Что | Как |
|---|---|
| Контейнер запущен | `docker compose ps` — в колонке STATUS должно быть `Up ... (healthy)` |
| API отвечает | http://localhost:8000/api/health → `{"status":"ok"}` |
| Ручная проверка | http://localhost:8000/docs → `POST /api/evaluate` → Try it out → выбрать файл из `main/researchDatasets/huaweiDataset/processed/` → Execute |

То же из PowerShell (именно `curl.exe`, а не `curl`):

```
curl.exe -X POST http://localhost:8000/api/evaluate `
  -F "file=@main/researchDatasets/huaweiDataset/processed/service28_day28_14d_5min.parquet" `
  -F "models=hpa,holt_winters,lightgbm"
```

### Управление

| Команда | Что делает |
|---|---|
| `docker compose logs -f` | Смотреть логи контейнера |
| `docker compose down` | Остановить и удалить контейнер |
| `docker compose up --build -d` | Пересобрать и запустить после изменений |

### Если не работает

| Симптом | Причина и решение |
|---|---|
| `error during connect` / `cannot find the file specified` | Docker Desktop не запущен — запустить и дождаться готовности |
| `port is already allocated` | Порт 8000 занят (например, uvicorn без Docker). Остановить его или поменять в `compose.yaml` порт на `"8001:8000"` |
| Ошибка на строке `ghcr.io/astral-sh/uv` | Не скачался образ uv — проверить интернет/VPN, повторить |
| Ошибка на `uv sync --frozen` | `uv.lock` не соответствует `pyproject.toml` — выполнить `uv lock` и собрать снова |
| Страница не открывается, контейнер `Up` | Подождать 10–20 секунд после старта; посмотреть `docker compose logs` |

Датасеты в образ не попадают — файл загружается через API при каждом запросе.

## Запуск без Docker

Нужен [uv](https://docs.astral.sh/uv/) (Python 3.12 он поставит сам).

```
uv sync
cd main
uv run uvicorn api.app:app --reload
```

## Настройки

| Переменная | По умолчанию | Смысл |
|---|---|---|
| `ADVISOR_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Адреса фронтенда, которым разрешён доступ к API |

Для Docker их можно записать в файл `.env` (образец — `.env.example`).

## Проверка кода

```
uv run pytest
uv run ruff check main
```

## Зависимости

| Библиотека | Зачем |
|---|---|
| fastapi, uvicorn, python-multipart | API и приём файлов |
| pandas, numpy, pyarrow | Данные и чтение Parquet |
| statsmodels | Holt-Winters |
| lightgbm, scikit-learn | LightGBM |
| tabulate | Таблицы в отчётах экспериментов |
