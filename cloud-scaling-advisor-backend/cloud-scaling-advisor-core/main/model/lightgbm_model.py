"""LightGBMModel — прогноз нагрузки градиентным бустингом.

Признаки для прогноза нагрузки в момент t:
  * лаги — нагрузка 1..6 интервалов назад, сутки назад и неделя назад
    (если данных на обучении хватает);
  * календарь — время суток (sin и cos, чтобы 23:55 и 00:00 были рядом),
    день недели, выходной ли день.

Обучаются две модели: для среднего прогноза и для квантиля (квантильная регрессия —
прогноз «с запасом на ошибку»). Прогноз на несколько интервалов строится рекурсивно:
прогноз шага t подставляется как лаг для шага t+1.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ._forecasting import forecast_decision, infer_step
from .scaling_model import Decision, ScalingModel, ServiceProfile


class LightGBMModel(ScalingModel):
    """LightGBM на лагах и календарных признаках + перевод прогноза в поды.

    lags          — лаги в интервалах; по умолчанию 1..6 + сутки и неделя (если хватает данных);
    quantile      — по какому квантилю прогноза планировать (0.9 = 90%);
    headroom      — запас сверх квантиля (0.1 = +10%);
    horizon       — на сколько интервалов вперёд прогнозировать; поды — под пик за горизонт;
    refit_every   — как часто переобучаться (по умолчанию раз в сутки; None — никогда);
    n_estimators, learning_rate, num_leaves — гиперпараметры LightGBM.
    """

    name = "lightgbm"

    def __init__(
        self,
        profile: ServiceProfile,
        lags: list[int] | None = None,
        quantile: float = 0.9,
        headroom: float = 0.1,
        horizon: int = 1,
        refit_every: str | None = "1D",
        n_estimators: int = 300,
        learning_rate: float = 0.05,
        num_leaves: int = 31,
    ) -> None:
        super().__init__(profile)
        if not 0 < quantile < 1:
            raise ValueError("quantile должен быть в (0, 1)")
        self.lags = sorted(lags) if lags else None
        self.quantile = quantile
        self.headroom = headroom
        self.horizon = horizon
        self.refit_every = pd.Timedelta(refit_every) if refit_every else None
        self.lgb_params = {
            "n_estimators": n_estimators,
            "learning_rate": learning_rate,
            "num_leaves": num_leaves,
            "verbose": -1,
        }
        self.reset()

    def reset(self) -> None:
        self._fitted = False

    # --- признаки ------------------------------------------------------------

    def _default_lags(self, n: int) -> list[int]:
        lags = list(range(1, 7))
        for period in ("1D", "7D"):
            s = int(pd.Timedelta(period) / self._step)
            if n > 2 * s:  # лаг берём, только если на обучении его хватает с запасом
                lags.append(s)
        return sorted(set(lags))

    @staticmethod
    def _calendar(index: pd.DatetimeIndex) -> np.ndarray:
        minutes = (index.hour * 60 + index.minute).to_numpy()
        day = index.day_of_week.to_numpy()
        return np.column_stack(
            [
                np.sin(2 * np.pi * minutes / 1440),
                np.cos(2 * np.pi * minutes / 1440),
                day,
                (day >= 5).astype(int),
            ]
        )

    # --- обучение ------------------------------------------------------------

    def fit(self, history: pd.DataFrame) -> LightGBMModel:
        import lightgbm as lgb

        self._check(history)
        y = history["rps"].astype(float)
        values = y.to_numpy()
        self._step = infer_step(history)
        self._lags = self.lags or self._default_lags(len(values))
        max_lag = max(self._lags)
        if len(values) <= max_lag + 10:
            raise ValueError(f"{self.name}: мало данных для лагов до {max_lag}")

        # Строка обучающей таблицы i: лаги values[i - lag] и календарь момента i
        rows = np.arange(max_lag, len(values))
        lag_features = np.column_stack([values[rows - lag] for lag in self._lags])
        X = np.column_stack([lag_features, self._calendar(y.index[rows])])
        target = values[rows]

        self._mean_model = lgb.LGBMRegressor(objective="regression", **self.lgb_params)
        self._mean_model.fit(X, target)
        self._quantile_model = lgb.LGBMRegressor(
            objective="quantile", alpha=self.quantile, **self.lgb_params
        )
        self._quantile_model.fit(X, target)

        self._fit_time = y.index[-1]
        self._fitted = True
        return self

    # --- решение -------------------------------------------------------------

    def _forecast(self, history: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """Рекурсивный прогноз на horizon интервалов: (среднее, квантиль)."""
        values = list(history["rps"].astype(float).to_numpy()[-max(self._lags) :])
        now = history.index[-1]
        times = pd.DatetimeIndex([now + self._step * h for h in range(1, self.horizon + 1)])
        calendar = self._calendar(times)
        mean, upper = np.empty(self.horizon), np.empty(self.horizon)
        for h in range(self.horizon):
            x = np.concatenate([[values[-lag] for lag in self._lags], calendar[h]])[None, :]
            mean[h] = self._mean_model.predict(x)[0]
            upper[h] = self._quantile_model.predict(x)[0]
            values.append(mean[h])  # для следующего шага прогноз становится лагом
        return np.clip(mean, 0, None), np.clip(upper, 0, None)

    def decide(self, history: pd.DataFrame) -> Decision:
        self._check(history)
        now = history.index[-1]
        refit_due = self.refit_every is not None and now - self._fit_time >= self.refit_every
        if not self._fitted or refit_due:
            self.fit(history)
        mean, upper = self._forecast(history)
        return forecast_decision(
            self.profile, "LightGBM", now, self._step, mean, upper, self.quantile, self.headroom
        )
