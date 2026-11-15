"""Экономика: перевод решений модели (число подов по интервалам) в деньги.

Тариф задаётся ценой ресурсов: за vCPU-час и за ГБ памяти в час.
Из него получаются две цены:
  * цена пода  = его vCPU × цена vCPU + его память × цена ГБ;
  * цена узла  = vCPU узла × цена vCPU + память узла × цена ГБ.

Два способа оплаты:
  * за узлы  — платим за виртуальные машины, на которых стоят поды (обычный managed Kubernetes).
               Узел вмещает ограниченное число подов;
  * за поды  — платим ровно за заказанные ресурсы подов (GKE Autopilot, Fargate, serverless).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

HOURS_IN_MONTH = 30 * 24


@dataclass(frozen=True)
class EconomicParams:
    """Экономические параметры расчёта.

    По умолчанию — тариф Yandex Cloud (Ice Lake), под 1 vCPU + 2 ГБ, узел 4 vCPU + 8 ГБ.
    """

    cpu_price_per_hour: float = 1.24  # за 1 vCPU в час
    ram_price_per_hour: float = 0.33  # за 1 ГБ памяти в час
    pod_cpu: float = 1  # сколько vCPU заказывает под
    pod_ram_gb: float = 2  # сколько ГБ памяти заказывает под
    node_cpu: float = 4
    node_ram_gb: float = 8
    node_scale_down_delay_minutes: float = 0  # 0 — узел удаляется сразу, задержка не учитывается
    currency: str = "RUB"

    @property
    def pod_price_per_hour(self) -> float:
        return self.pod_cpu * self.cpu_price_per_hour + self.pod_ram_gb * self.ram_price_per_hour

    @property
    def node_price_per_hour(self) -> float:
        return self.node_cpu * self.cpu_price_per_hour + self.node_ram_gb * self.ram_price_per_hour

    @property
    def pods_per_node(self) -> int:
        """Сколько подов помещается на узле: ограничивает то, что кончится раньше — vCPU или память.

        Упрощение: системные нужды узла не вычитаются.
        """
        by_cpu = self.node_cpu / self.pod_cpu
        by_ram = self.node_ram_gb / self.pod_ram_gb
        return math.floor(min(by_cpu, by_ram) + 1e-9)

    def check(self) -> None:
        if self.pods_per_node < 1:
            raise ValueError(
                f"под ({self.pod_cpu:g} vCPU, {self.pod_ram_gb:g} ГБ) не помещается на узел "
                f"({self.node_cpu:g} vCPU, {self.node_ram_gb:g} ГБ)"
            )


def nodes_for(replicas: pd.Series, params: EconomicParams) -> pd.Series:
    """Сколько узлов оплачивается на каждом интервале.

    Нужно ceil(поды / pods_per_node) узлов. Лишний узел удаляется только после
    node_scale_down_delay_minutes простоя, поэтому берём максимум за это окно.
    """
    step = replicas.index[1] - replicas.index[0]
    needed = np.ceil(replicas / params.pods_per_node)
    delay = pd.Timedelta(minutes=params.node_scale_down_delay_minutes)
    window = math.ceil(delay / step) + 1
    return needed.rolling(window, min_periods=1).max()


def compute_costs(replicas: pd.Series, params: EconomicParams) -> dict[str, float]:
    """Затраты за период ряда и в пересчёте на месяц (30 суток)."""
    step_hours = (replicas.index[1] - replicas.index[0]) / pd.Timedelta(hours=1)
    period_hours = len(replicas) * step_hours
    to_month = HOURS_IN_MONTH / period_hours

    pod_hours = float(replicas.sum() * step_hours)
    node_hours = float(nodes_for(replicas, params).sum() * step_hours)
    cost_pods = pod_hours * params.pod_price_per_hour
    cost_nodes = node_hours * params.node_price_per_hour
    return {
        "pod_hours": pod_hours,
        "node_hours": node_hours,
        "cost_pods_period": cost_pods,
        "cost_pods_month": cost_pods * to_month,
        "cost_nodes_period": cost_nodes,
        "cost_nodes_month": cost_nodes * to_month,
    }
