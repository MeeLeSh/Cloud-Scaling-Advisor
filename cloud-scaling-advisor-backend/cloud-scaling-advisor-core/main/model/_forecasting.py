"""Общее для прогнозных моделей: шаг ряда и перевод прогноза нагрузки в решение."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .scaling_model import Decision, ServiceProfile


def infer_step(history: pd.DataFrame) -> pd.Timedelta:
    """Шаг временного ряда (например, 5 минут)."""
    if len(history) < 2:
        raise ValueError("для определения шага нужно хотя бы 2 строки истории")
    return history.index[1] - history.index[0]


def forecast_decision(
    profile: ServiceProfile,
    model_label: str,
    now: pd.Timestamp,
    step: pd.Timedelta,
    mean: np.ndarray,
    upper: np.ndarray,
    quantile: float,
    headroom: float,
) -> Decision:
    """Прогноз -> решение.

    mean  — точечный прогноз нагрузки на каждый интервал горизонта;
    upper — прогноз «с запасом на ошибку» (квантиль quantile) на те же интервалы.
    Поды выбираются под пик upper за горизонт плюс запас headroom.
    """
    peak = int(np.argmax(upper))
    planned = float(upper[peak])
    replicas = profile.replicas_for(planned, headroom)
    when = now + step * (peak + 1)
    return Decision(
        replicas=replicas,
        expected_load_rps=planned,
        forecast_rps=float(mean[0]),
        reason=(
            f"{model_label}: прогноз на {when:%d.%m %H:%M} — {mean[peak]:.0f} RPS, "
            f"с учётом возможной ошибки ({quantile:.0%}-квантиль) — {planned:.0f} RPS. "
            f"Запас {headroom:.0%}, один под держит {profile.pod_capacity_rps:.0f} RPS "
            f"→ подов: {replicas}"
        ),
    )
