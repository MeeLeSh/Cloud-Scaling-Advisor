"""Конвертер Huawei Cloud Private 2023: данные одного микросервиса -> один Parquet.

Датасет: https://github.com/sir-lab/data-release (лицензия CC BY 4.0).
Исходники лежат в ../raw/ как есть: <метрика>_minute.zip, внутри — по CSV на сутки
(<метрика>_minute/day_XXX.csv). В CSV: строка = минута, колонки day, time
(секунды от начала трейса) и 0..199 — номера микросервисов.

Пример:
    python convert_service.py --service 28 --start-day 28 --days 14 --interval 5min

Результат: ../processed/service28_day28_14d_5min.parquet
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

import pandas as pd

DATASET_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = DATASET_DIR / "raw"
PROCESSED_DIR = DATASET_DIR / "processed"

# Метрика -> как агрегировать минуты в интервал
METRICS = {
    "requests": "sum",  # число запросов за интервал
    "instances": "mean",  # среднее число подов
    "cpu_usage": "mean",  # средняя загрузка CPU, доля от лимита
    "function_delay": "mean",  # среднее время выполнения запроса, мс
}
N_SERVICES = 200
SECONDS_PER_DAY = 86_400
# Реальная дата начала трейса не опубликована — берём условную (понедельник)
DEFAULT_ORIGIN = "2023-01-02"


def day_files(archive: zipfile.ZipFile) -> dict[int, str]:
    """Номер дня -> имя CSV внутри архива."""
    files = {}
    for name in archive.namelist():
        match = re.search(r"day_(\d+)\.csv$", name)
        if match:
            files[int(match.group(1))] = name
    return files


def continuous_runs(days: list[int]) -> list[tuple[int, int]]:
    """Непрерывные отрезки дней [начало, конец], от самых длинных."""
    runs, start = [], days[0]
    for current, following in zip(days, [*days[1:], None], strict=True):
        if following != current + 1:
            runs.append((start, current))
            start = following
    return sorted(runs, key=lambda run: run[0] - run[1])


def read_metric(metric: str, service: int, days: list[int]) -> pd.Series:
    """Поминутный ряд одной метрики для одного сервиса. Индекс — секунды от начала трейса."""
    path = RAW_DIR / f"{metric}_minute.zip"
    column = str(service)
    parts = []
    with zipfile.ZipFile(path) as archive:
        files = day_files(archive)
        missing = [d for d in days if d not in files]
        if missing:
            raise ValueError(f"{path.name}: нет дней {missing}")
        for day in days:
            with archive.open(files[day]) as f:
                df = pd.read_csv(f, usecols=["time", column])
            parts.append(df.set_index("time")[column])
    series = pd.concat(parts).sort_index()
    series.name = metric
    return series.astype("float64")


def convert(
    service: int, start_day: int, days: int, interval: str, origin: str = DEFAULT_ORIGIN
) -> pd.DataFrame:
    requested = list(range(start_day, start_day + days))

    # Проверяем, что все нужные дни есть (в датасете 141 день из 235, с пропусками)
    with zipfile.ZipFile(RAW_DIR / "requests_minute.zip") as archive:
        available = sorted(day_files(archive))
    missing = [d for d in requested if d not in available]
    if missing:
        runs = ", ".join(f"{a}–{b} ({b - a + 1} сут.)" for a, b in continuous_runs(available)[:5])
        raise ValueError(
            f"в датасете нет дней {missing}. Самые длинные непрерывные отрезки: {runs}"
        )

    # Поминутные данные всех метрик
    minutes = pd.concat([read_metric(m, service, requested) for m in METRICS], axis=1)
    if minutes["requests"].isna().all():
        raise ValueError(f"сервис {service} не активен в днях {start_day}–{requested[-1]}")

    # Секунды от начала трейса -> даты
    minutes.index = pd.Timestamp(origin, tz="UTC") + pd.to_timedelta(minutes.index, unit="s")
    minutes.index.name = "timestamp"

    # Пустое значение запросов = сервис в эту минуту не вызывали
    minutes["requests"] = minutes["requests"].fillna(0)

    # Приводим к нужному интервалу
    result = minutes.resample(interval).agg(METRICS)
    result.insert(1, "rps", result["requests"] / pd.Timedelta(interval).total_seconds())
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Данные одного микросервиса Huawei -> один Parquet-файл",
    )
    parser.add_argument(
        "--service", type=int, required=True, help=f"номер микросервиса, 0–{N_SERVICES - 1}"
    )
    parser.add_argument(
        "--start-day", type=int, default=28, help="первый день от начала трейса (по умолчанию 28)"
    )
    parser.add_argument(
        "--days", type=int, default=14, help="длительность в сутках (по умолчанию 14)"
    )
    parser.add_argument(
        "--interval",
        default="5min",
        help="интервал записей: 1min, 5min, 15min, 1h… (по умолчанию 5min)",
    )
    parser.add_argument(
        "--origin",
        default=DEFAULT_ORIGIN,
        help=f"условная дата нулевого дня трейса (по умолчанию {DEFAULT_ORIGIN})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="путь к результату (по умолчанию ../processed/...)",
    )
    args = parser.parse_args()

    if not 0 <= args.service < N_SERVICES:
        sys.exit(f"номер микросервиса должен быть от 0 до {N_SERVICES - 1}")
    if pd.Timedelta(args.interval) < pd.Timedelta("1min"):
        sys.exit("интервал не может быть меньше минуты: исходные данные поминутные")

    try:
        df = convert(args.service, args.start_day, args.days, args.interval, args.origin)
    except ValueError as error:
        sys.exit(f"Ошибка: {error}")

    output = args.output or PROCESSED_DIR / (
        f"service{args.service}_day{args.start_day}_{args.days}d_{args.interval}.parquet"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output)

    gaps = df.drop(columns=["requests", "rps"]).isna().sum()
    print(
        f"Сервис {args.service}, дни {args.start_day}–{args.start_day + args.days - 1}, "
        f"интервал {args.interval}: {len(df)} записей -> {output}"
    )
    if gaps.any():
        print(f"Пустые значения: {gaps[gaps > 0].to_dict()}")
    print()
    print(df.head().round(3).to_string())


if __name__ == "__main__":
    main()
