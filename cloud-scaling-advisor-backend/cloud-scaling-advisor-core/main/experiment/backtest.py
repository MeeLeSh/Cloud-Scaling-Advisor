"""Бэктест: прогон моделей по тестовому периоду, интервал за интервалом.

Для каждого интервала теста модель получает историю до предыдущего интервала
включительно и решает, сколько подов поставить на этот интервал. Будущее ей
не передаётся (кроме оракула — ему будущее дают явно при создании).

    обучение                    тест
    |────────────────────|──────────────────|
                          t: history = data[:t] → decide → поды на интервал t
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

import pandas as pd
from model import ScalingModel, ServiceProfile

from .dataset import estimate_pod_capacity, validate_dataset
from .metrics import compute_metrics

# Фабрика модели: (профиль сервиса, весь датасет) -> модель.
# Датасет целиком нужен только оракулу; остальным моделям он не передаётся в decide().
ModelFactory = Callable[[ServiceProfile, pd.DataFrame], ScalingModel]


@dataclass
class BacktestResult:
    """Результат прогона.

    metrics    — таблица: строка = модель, колонки = метрики;
    decisions  — по каждому интервалу теста: нагрузка и решения всех моделей
                 (колонки <модель>.replicas, <модель>.expected, <модель>.forecast);
    reasons    — объяснения решений: строка = интервал, колонка = модель;
    params     — параметры прогона (мощность пода, размеры выборок и т.д.).
    """

    metrics: pd.DataFrame
    decisions: pd.DataFrame
    reasons: pd.DataFrame
    params: dict = field(default_factory=dict)


def run_backtest(
    df: pd.DataFrame,
    models: Mapping[str, ModelFactory],
    train_days: float = 10,
    pod_capacity_rps: float | None = None,
    capacity_quantile: float = 0.95,
    max_replicas: int | None = None,
    reference: str | None = "oracle",
) -> BacktestResult:
    """Прогоняет модели на датасете.

    train_days        — сколько суток в начале ряда отдать на обучение, остальное — тест;
    pod_capacity_rps  — мощность пода; по умолчанию оценивается по обучающей части;
    max_replicas      — максимум подов; по умолчанию — с трёхкратным запасом к пику ряда;
    reference         — модель-эталон для cost_vs_reference (переплата в %); None — не считать.
    """
    validate_dataset(df)
    step = df.index[1] - df.index[0]
    train_size = int(pd.Timedelta(days=train_days) / step)
    if not 0 < train_size < len(df):
        raise ValueError(f"train_days={train_days}: обучение должно быть короче всего ряда")
    train, test = df.iloc[:train_size], df.iloc[train_size:]

    capacity = pod_capacity_rps or estimate_pod_capacity(train, capacity_quantile)
    max_pods = max_replicas or max(10, int(df["rps"].max() / capacity * 3) + 1)
    profile = ServiceProfile(pod_capacity_rps=capacity, max_replicas=max_pods)

    decisions = {"rps": test["rps"]}
    reasons, rows = {}, []
    for name, factory in models.items():
        model = factory(profile, df)
        model.reset()
        started = time.perf_counter()
        model.fit(train)
        made = [model.decide(df.iloc[:i]) for i in range(train_size, len(df))]
        seconds = time.perf_counter() - started

        replicas = pd.Series([d.replicas for d in made], index=test.index)
        expected = pd.Series([d.expected_load_rps for d in made], index=test.index, dtype=float)
        forecast = pd.Series([d.forecast_rps for d in made], index=test.index, dtype=float)
        decisions[f"{name}.replicas"] = replicas
        decisions[f"{name}.expected"] = expected
        decisions[f"{name}.forecast"] = forecast
        reasons[name] = [d.reason for d in made]

        metrics = compute_metrics(test["rps"], replicas, capacity, expected, forecast)
        rows.append({"model": name, **metrics, "seconds": seconds})

    table = pd.DataFrame(rows).set_index("model")
    if reference and reference in table.index:
        base = table.loc[reference, "pod_hours"]
        table.insert(4, "cost_vs_reference", 100 * (table["pod_hours"] / base - 1))

    params = {
        "pod_capacity_rps": capacity,
        "max_replicas": max_pods,
        "train_days": train_days,
        "train_points": train_size,
        "test_points": len(test),
        "step": str(step),
        "train_start": str(train.index[0]),
        "test_start": str(test.index[0]),
        "test_end": str(test.index[-1]),
        "reference": reference,
    }
    return BacktestResult(
        metrics=table,
        decisions=pd.DataFrame(decisions),
        reasons=pd.DataFrame(reasons, index=test.index),
        params=params,
    )
