"""HoltWintersModel — прогноз нагрузки тройным экспоненциальным сглаживанием.

Holt-Winters раскладывает ряд на уровень, тренд и сезонный профиль (по умолчанию
суточный). Прогноз нагрузки переводится в поды: берётся квантиль прогноза
(«с запасом на ошибку»), к нему добавляется запас headroom.

Обучение — statsmodels (подбор коэффициентов сглаживания α, β, γ и начальных
состояний). Между переобучениями модель не перестраивается заново, а досчитывает
только новые точки по тем же формулам, что и statsmodels (аддитивная модель):

    l_t = α(y_t − s_{t−m}) + (1 − α)(l_{t−1} + b_{t−1})          уровень
    b_t = β(l_t − l_{t−1}) + (1 − β)b_{t−1}                      тренд
    s_t = γ(y_t − l_{t−1} − b_{t−1}) + (1 − γ)s_{t−m}            сезонность
    ŷ_{t+h} = l_t + h·b_t + s_{t−m+h}                            прогноз

Квантиль прогноза: прогноз + квантиль ошибок модели на обучающих данных.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from ._forecasting import forecast_decision, infer_step
from .scaling_model import Decision, ScalingModel, ServiceProfile


class HoltWintersModel(ScalingModel):
    """Holt-Winters + перевод прогноза в поды.

    season      — длина сезона (по умолчанию сутки);
    trend       — "add" (аддитивный тренд) или None (без тренда);
    quantile    — по какому квантилю прогноза планировать (0.9 = 90%);
    headroom    — запас сверх квантиля (0.1 = +10%);
    horizon     — на сколько интервалов вперёд прогнозировать; поды — под пик за горизонт;
    refit_every — как часто переобучаться (по умолчанию раз в сутки; None — никогда).
    """

    name = "holt_winters"

    def __init__(
        self,
        profile: ServiceProfile,
        season: str = "1D",
        trend: str | None = "add",
        quantile: float = 0.9,
        headroom: float = 0.1,
        horizon: int = 1,
        refit_every: str | None = "1D",
    ) -> None:
        super().__init__(profile)
        if trend not in ("add", None):
            raise ValueError('trend должен быть "add" или None')
        if not 0 < quantile < 1:
            raise ValueError("quantile должен быть в (0, 1)")
        self.season = pd.Timedelta(season)
        self.trend = trend
        self.quantile = quantile
        self.headroom = headroom
        self.horizon = horizon
        self.refit_every = pd.Timedelta(refit_every) if refit_every else None
        self.reset()

    def reset(self) -> None:
        self._fitted = False

    # --- обучение ------------------------------------------------------------

    def fit(self, history: pd.DataFrame) -> HoltWintersModel:
        from statsmodels.tsa.holtwinters import ExponentialSmoothing

        self._check(history)
        y = history["rps"].astype(float)
        self._step = infer_step(history)
        m = int(self.season / self._step)  # длина сезона в шагах (сутки при 5 мин = 288)
        if len(y) < 2 * m:
            raise ValueError(f"{self.name}: нужно минимум два сезона данных ({2 * m} точек)")

        # Оптимизатор statsmodels часто предупреждает о неполной сходимости —
        # на качество прогноза это не влияет, поэтому не засоряем вывод
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            result = ExponentialSmoothing(
                y.to_numpy(),
                trend=self.trend,
                seasonal="add",
                seasonal_periods=m,
                initialization_method="estimated",
            ).fit()

        p = result.params
        self._alpha = p["smoothing_level"]
        self._beta = p["smoothing_trend"] if self.trend else 0.0
        self._gamma = p["smoothing_seasonal"]
        self._level = float(result.level[-1])
        self._slope = float(result.trend[-1]) if self.trend else 0.0
        self._seasonal = np.asarray(result.season[-m:], dtype=float)  # от старых к новым
        self._m = m

        # Запас на ошибку: квантиль ошибок модели на обучающих данных
        residuals = y.to_numpy() - result.fittedvalues
        self._error_quantile = float(np.quantile(residuals[np.isfinite(residuals)], self.quantile))

        self._last_time = y.index[-1]
        self._fit_time = y.index[-1]
        self._fitted = True
        return self

    def _update(self, values: np.ndarray) -> None:
        """Досчитать состояния модели по новым наблюдениям."""
        a, b, g = self._alpha, self._beta, self._gamma
        level, slope, seasonal = self._level, self._slope, self._seasonal
        for v in values:
            l_prev, b_prev, s_old = level, slope, seasonal[0]
            level = a * (v - s_old) + (1 - a) * (l_prev + b_prev)
            slope = b * (level - l_prev) + (1 - b) * b_prev
            seasonal = np.append(seasonal[1:], g * (v - l_prev - b_prev) + (1 - g) * s_old)
        self._level, self._slope, self._seasonal = level, slope, seasonal

    def _forecast(self) -> np.ndarray:
        h = np.arange(1, self.horizon + 1)
        return self._level + h * self._slope + self._seasonal[(h - 1) % self._m]

    # --- решение -------------------------------------------------------------

    def decide(self, history: pd.DataFrame) -> Decision:
        self._check(history)
        now = history.index[-1]

        refit_due = self.refit_every is not None and now - self._fit_time >= self.refit_every
        if not self._fitted or refit_due:
            self.fit(history)
        else:
            new = history["rps"][history.index > self._last_time].astype(float)
            self._update(new.to_numpy())
            self._last_time = now

        mean = self._forecast()
        upper = np.clip(mean + self._error_quantile, 0, None)
        return forecast_decision(
            self.profile,
            "Holt-Winters",
            now,
            self._step,
            np.clip(mean, 0, None),
            upper,
            self.quantile,
            self.headroom,
        )
