"""Загрузка датасета и проверка строгого формата.

Формат — как у конвертера (researchDatasets/huaweiDataset/converter):
  * индекс timestamp — DatetimeIndex с постоянным шагом, без повторов, по возрастанию;
  * колонки:
      requests        — число запросов за интервал;
      rps             — запросов в секунду (средняя за интервал);
      instances       — среднее число подов (что делал реальный автоскейлер);
      cpu_usage       — средняя загрузка CPU, доля от лимита;
      function_delay  — среднее время выполнения запроса, мс.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ("requests", "rps", "instances", "cpu_usage", "function_delay")
# Без пропусков должны быть колонки, по которым работают модели и метрики
NO_GAPS_COLUMNS = ("rps", "instances")


def validate_dataset(df: pd.DataFrame, name: str = "датасет") -> pd.DataFrame:
    """Проверяет формат. Возвращает тот же DataFrame или выбрасывает ValueError с причиной."""
    problems = []
    if not isinstance(df.index, pd.DatetimeIndex):
        problems.append("индекс должен быть DatetimeIndex (timestamp)")
    else:
        if not df.index.is_monotonic_increasing:
            problems.append("время в индексе идёт не по возрастанию")
        if df.index.has_duplicates:
            problems.append("в индексе есть повторяющиеся моменты времени")
        if len(df) >= 2:
            steps = df.index.to_series().diff().dropna().unique()
            if len(steps) != 1:
                problems.append(f"шаг ряда непостоянный: {sorted(steps)[:3]}…")
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        problems.append(f"нет колонок {missing}")
    for column in NO_GAPS_COLUMNS:
        if column in df.columns and df[column].isna().any():
            problems.append(f"в колонке {column} есть пропуски: {int(df[column].isna().sum())}")
    if "rps" in df.columns and (df["rps"] < 0).any():
        problems.append("в rps есть отрицательные значения")
    if problems:
        raise ValueError(f"{name}: неверный формат — " + "; ".join(problems))
    return df


def load_dataset(path: str | Path) -> pd.DataFrame:
    """Читает Parquet и проверяет формат."""
    path = Path(path)
    return validate_dataset(pd.read_parquet(path), name=path.name)


def estimate_pod_capacity(train: pd.DataFrame, quantile: float = 0.95) -> float:
    """Мощность пода, RPS: квантиль нагрузки на под, которую сервис реально держал.

    Берётся только обучающая часть, чтобы не подсматривать в тест.
    """
    per_pod = train["rps"] / train["instances"].clip(lower=1)
    return float(per_pod.quantile(quantile))
