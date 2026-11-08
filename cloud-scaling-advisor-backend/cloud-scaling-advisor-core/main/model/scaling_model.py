"""Базовый класс моделей масштабирования.

Модель масштабирования отвечает на один вопрос: сколько подов поставить
на следующий интервал, если известна история наблюдений до текущего момента.

Как она это делает — дело конкретной реализации:
  * OracleModel   — подсматривает фактическую будущую нагрузку (эталон);
  * HPAModel      — реагирует на текущую загрузку, как Kubernetes HPA;
  * Holt-Winters, LightGBM, … — прогнозируют нагрузку и переводят прогноз в поды.

Жизненный цикл в эксперименте:

    model = SomeModel(profile)
    model.fit(train)                    # один раз на обучающих данных (если модели нужно)
    for t in test_period:
        decision = model.decide(history_up_to_t)   # решение на интервал t+1
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar

import pandas as pd


@dataclass(frozen=True)
class ServiceProfile:
    """Параметры сервиса, общие для всех моделей.

    pod_capacity_rps — сколько запросов в секунду выдерживает один под;
    min_replicas, max_replicas — ограничения на число подов.
    """

    pod_capacity_rps: float
    min_replicas: int = 1
    max_replicas: int = 100

    def __post_init__(self) -> None:
        if self.pod_capacity_rps <= 0:
            raise ValueError("pod_capacity_rps должен быть больше 0")
        if not 0 <= self.min_replicas <= self.max_replicas:
            raise ValueError("нужно 0 <= min_replicas <= max_replicas")

    def clip(self, replicas: int) -> int:
        """Ограничить число подов рамками [min_replicas, max_replicas]."""
        return max(self.min_replicas, min(self.max_replicas, int(replicas)))

    def replicas_for(self, load_rps: float, headroom: float = 0.0) -> int:
        """Минимальное число подов под нагрузку load_rps с запасом headroom (0.1 = +10%)."""
        needed = math.ceil(max(load_rps, 0.0) * (1 + headroom) / self.pod_capacity_rps)
        return self.clip(needed)


@dataclass(frozen=True)
class Decision:
    """Решение модели на один интервал.

    replicas          — сколько подов поставить;
    expected_load_rps — нагрузка, под которую выбрано число подов
                        (прогноз, факт или текущая — зависит от модели), если она есть;
    reason            — короткое объяснение для человека (СППР показывает его пользователю);
    forecast_rps      — точечный прогноз нагрузки на следующий интервал
                        (только у прогнозных моделей; нужен для оценки точности прогноза).
    """

    replicas: int
    expected_load_rps: float | None = None
    reason: str = ""
    forecast_rps: float | None = None


class ScalingModel(ABC):
    """Общий интерфейс всех моделей масштабирования.

    Чтобы сделать новую модель, нужно унаследоваться и реализовать decide().
    Если модели нужно обучение — переопределить fit().
    Если модель хранит состояние между решениями — переопределить reset().
    """

    #: короткое имя модели: используется в таблицах результатов и API
    name: ClassVar[str]

    #: колонки, которые модель ожидает в истории
    required_columns: ClassVar[tuple[str, ...]] = ("rps",)

    def __init__(self, profile: ServiceProfile) -> None:
        self.profile = profile

    def fit(self, history: pd.DataFrame) -> ScalingModel:
        """Обучение на исторических данных. По умолчанию модели обучение не нужно."""
        self._check(history)
        return self

    @abstractmethod
    def decide(self, history: pd.DataFrame) -> Decision:
        """Решение на следующий интервал.

        history — все наблюдения до текущего момента включительно: индекс — время
        (DatetimeIndex с постоянным шагом), колонки — как в Parquet из конвертера
        (rps, instances, cpu_usage, function_delay, …). Последняя строка — последний
        завершившийся интервал. Будущее модели не передаётся.
        """

    def reset(self) -> None:
        """Сбросить внутреннее состояние (для моделей, которые помнят прошлые решения)."""
        return None  # намеренно пустой хук: по умолчанию состояния нет

    # --- вспомогательное для наследников -------------------------------------

    def _check(self, history: pd.DataFrame) -> None:
        if history.empty:
            raise ValueError(f"{self.name}: пустая история")
        missing = [c for c in self.required_columns if c not in history.columns]
        if missing:
            raise ValueError(f"{self.name}: в истории нет колонок {missing}")

    def __repr__(self) -> str:
        return f"{type(self).__name__}(name={self.name!r}, profile={self.profile})"
