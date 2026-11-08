"""Метрики качества решений о масштабировании и точности прогноза.

Решение модели на интервал t сравнивается с фактической нагрузкой на интервале t.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def compute_metrics(
    load_rps: pd.Series,
    replicas: pd.Series,
    pod_capacity_rps: float,
    expected_load_rps: pd.Series | None = None,
    forecast_rps: pd.Series | None = None,
) -> dict[str, float]:
    """Метрики одной модели на тестовом периоде.

    Решения:
      sla_violation_rate — доля интервалов, где нагрузка > поды × мощность пода;
      unserved_share     — доля нагрузки сверх доступной мощности;
      overprovision_pods — сколько подов в среднем стояло сверх необходимого минимума;
      pod_hours          — суммарные под-часы (прокси стоимости);
      mean_pods, max_pods — среднее и максимальное число подов;
      scaling_events     — сколько раз менялось число подов (стабильность).
    Прогноз (если модель его даёт):
      coverage           — доля интервалов, где факт <= нагрузки, под которую ставили поды
                           (при планировании по 90%-квантилю должна быть около 0.9);
      mae, mape          — ошибка точечного прогноза: в RPS и в процентах.
    """
    load = load_rps.to_numpy(float)
    pods = replicas.to_numpy(float)
    capacity = pods * pod_capacity_rps
    needed = np.ceil(load / pod_capacity_rps)
    step_hours = (load_rps.index[1] - load_rps.index[0]).total_seconds() / 3600

    metrics = {
        "sla_violation_rate": float(np.mean(load > capacity)),
        "unserved_share": float(np.clip(load - capacity, 0, None).sum() / load.sum()),
        "overprovision_pods": float(np.mean(np.clip(pods - needed, 0, None))),
        "pod_hours": float(pods.sum() * step_hours),
        "mean_pods": float(pods.mean()),
        "max_pods": float(pods.max()),
        "scaling_events": int(np.count_nonzero(np.diff(pods))),
    }
    if forecast_rps is not None and forecast_rps.notna().all():
        if expected_load_rps is not None:
            metrics["coverage"] = float(np.mean(load <= expected_load_rps.to_numpy(float)))
        error = np.abs(load - forecast_rps.to_numpy(float))
        metrics["mae"] = float(error.mean())
        nonzero = load > 0
        metrics["mape"] = float(100 * np.mean(error[nonzero] / load[nonzero]))
    return metrics
