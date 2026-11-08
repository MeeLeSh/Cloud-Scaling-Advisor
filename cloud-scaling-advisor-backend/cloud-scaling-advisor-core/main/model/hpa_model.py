"""HPAModel — эмуляция Kubernetes Horizontal Pod Autoscaler.

Реактивная модель: ничего не прогнозирует, смотрит на загрузку подов
в последнем интервале и подстраивает их число. Решение, принятое по
интервалу t, действует на интервале t+1 — поэтому HPA всегда отстаёт от нагрузки.

Алгоритм — как в Kubernetes
(https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/):

    desired = ceil(current × current_utilization / target_utilization)

  * загрузка пода = нагрузка (RPS) / (поды × мощность пода из профиля);
  * допуск (tolerance): если |current_utilization / target − 1| <= tolerance,
    число подов не меняется;
  * окно стабилизации для уменьшения: берётся максимум рекомендаций за окно,
    то есть поды убираются, только если меньшее число держится всё окно.

Упрощения относительно Kubernetes: решение принимается раз в интервал данных
(а не каждые 15 с), ограничения скорости масштабирования (scale policies) не моделируются.
"""

from __future__ import annotations

import math
from collections import deque

import pandas as pd

from .scaling_model import Decision, ScalingModel, ServiceProfile


class HPAModel(ScalingModel):
    """Реактивное масштабирование по загрузке подов, как Kubernetes HPA.

    target_utilization — целевая загрузка пода (0.7 = 70%);
    tolerance          — допуск, в пределах которого число подов не меняется;
    scale_down_window  — окно стабилизации для уменьшения (по умолчанию 5 минут);
    initial_replicas   — число подов в начале. По умолчанию — столько, сколько нужно
                         под нагрузку первого интервала при целевой загрузке.
    """

    name = "hpa"

    def __init__(
        self,
        profile: ServiceProfile,
        target_utilization: float = 0.7,
        tolerance: float = 0.1,
        scale_down_window: str | pd.Timedelta = "5min",
        initial_replicas: int | None = None,
    ) -> None:
        super().__init__(profile)
        if not 0 < target_utilization <= 1:
            raise ValueError("target_utilization должен быть в (0, 1]")
        self.target_utilization = target_utilization
        self.tolerance = tolerance
        self.scale_down_window = pd.Timedelta(scale_down_window)
        self.initial_replicas = initial_replicas
        self.reset()

    def reset(self) -> None:
        self.current_replicas: int | None = None
        # (время, рекомендация) за окно стабилизации
        self._recommendations: deque[tuple[pd.Timestamp, int]] = deque()

    def decide(self, history: pd.DataFrame) -> Decision:
        self._check(history)
        now = history.index[-1]
        load = float(history["rps"].iloc[-1])

        if self.current_replicas is None:  # первое решение — стартовое число подов
            start = self.initial_replicas or math.ceil(
                load / (self.profile.pod_capacity_rps * self.target_utilization)
            )
            self.current_replicas = self.profile.clip(start)

        current = self.current_replicas
        utilization = load / (current * self.profile.pod_capacity_rps)
        ratio = utilization / self.target_utilization

        # 1. Формула HPA (с допуском)
        raw = current if abs(ratio - 1) <= self.tolerance else math.ceil(current * ratio)
        raw = self.profile.clip(raw)

        # 2. Окно стабилизации: для уменьшения берём максимум рекомендаций за окно
        self._recommendations.append((now, raw))
        while self._recommendations and self._recommendations[0][0] <= now - self.scale_down_window:
            self._recommendations.popleft()
        replicas = raw if raw >= current else max(r for _, r in self._recommendations)

        self.current_replicas = replicas
        return Decision(
            replicas=replicas,
            expected_load_rps=load,
            reason=self._explain(current, replicas, raw, utilization),
        )

    def _explain(self, current: int, replicas: int, raw: int, utilization: float) -> str:
        state = f"Загрузка подов {utilization:.0%} при цели {self.target_utilization:.0%}"
        if replicas > current:
            return f"{state} → увеличить, подов: {current} → {replicas}"
        if replicas < current:
            return f"{state} → уменьшить, подов: {current} → {replicas}"
        if raw < current:
            return (
                f"{state}: можно уменьшить до {raw}, но окно стабилизации "
                f"({self.scale_down_window}) оставляет подов: {current}"
            )
        return f"{state}: в пределах допуска {self.tolerance:.0%}, подов: {current}"
