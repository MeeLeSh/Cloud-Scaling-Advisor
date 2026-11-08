"""OracleModel — эталон: знает фактическую будущую нагрузку.

В реальности такая модель невозможна. Она нужна как точка отсчёта:
дешевле оракула при тех же правилах не может быть никто, поэтому переплату
остальных моделей считают относительно него.

Будущее оракул получает явно, при создании (actual), — так «подглядывание»
видно в коде, а интерфейс decide() остаётся общим для всех моделей.
"""

from __future__ import annotations

import pandas as pd

from .scaling_model import Decision, ScalingModel, ServiceProfile


class OracleModel(ScalingModel):
    """Ставит ровно столько подов, сколько нужно под фактическую нагрузку.

    actual    — фактическая нагрузка: Series с RPS или DataFrame с колонкой rps,
                индекс — время (тот же шаг, что у истории);
    headroom  — запас сверх нужного (0.1 = +10%). Для эталона — 0;
    lookahead — на сколько интервалов вперёд действует решение. Берётся пик нагрузки
                за эти интервалы (1 — решение на каждый интервал отдельно).
    """

    name = "oracle"

    def __init__(
        self,
        profile: ServiceProfile,
        actual: pd.Series | pd.DataFrame,
        headroom: float = 0.0,
        lookahead: int = 1,
    ) -> None:
        super().__init__(profile)
        if isinstance(actual, pd.DataFrame):
            actual = actual["rps"]
        if not actual.index.is_monotonic_increasing:
            actual = actual.sort_index()
        if lookahead < 1:
            raise ValueError("lookahead должен быть >= 1")
        self.actual = actual.astype(float)
        self.headroom = headroom
        self.lookahead = lookahead

    def decide(self, history: pd.DataFrame) -> Decision:
        self._check(history)
        now = history.index[-1]

        # Следующие lookahead интервалов после текущего момента — из фактических данных
        start = self.actual.index.searchsorted(now, side="right")
        future = self.actual.iloc[start : start + self.lookahead]
        if future.empty:
            raise ValueError(f"{self.name}: нет фактических данных после {now}")

        peak = float(future.max())
        replicas = self.profile.replicas_for(peak, self.headroom)
        when = f"{future.index[0]:%d.%m %H:%M}"
        if len(future) > 1:
            when += f"–{future.index[-1]:%H:%M}"
        return Decision(
            replicas=replicas,
            expected_load_rps=peak,
            reason=(
                f"Фактическая нагрузка {when}: {peak:.0f} RPS. "
                f"Один под держит {self.profile.pod_capacity_rps:.0f} RPS → подов: {replicas}"
            ),
        )
