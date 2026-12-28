"""LightGBM forecaster: many small decision trees, each correcting the previous ones."""

import lightgbm as lgb
import pandas as pd

from src.features import HISTORY_NEEDED, build_features
from src.validation import TIMEZONE

PARAMS = {
    "objective": "regression_l1",  # minimise the absolute error, like our main metric
    "n_estimators": 600,
    "learning_rate": 0.03,
    "num_leaves": 31,
    "min_child_samples": 50,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "random_state": 42,
    "deterministic": True,
    "force_row_wise": True,
    "n_jobs": 4,
    "verbose": -1,
}


class LightGBMForecaster:
    """Trained again at the start of every month, with all the data known by then.

    `temperature` is optional: forecasts made 48 hours ahead (see src/weather.py).
    """

    def __init__(self, temperature: pd.Series | None = None) -> None:
        self.temperature = temperature
        self.trained_for: tuple[int, int] | None = None
        self.model: lgb.LGBMRegressor | None = None

    def _train(self, history: pd.Series) -> None:
        # The first weeks have no complete look-back, so they are not used
        rows = history.loc[history.index[0] + HISTORY_NEEDED :].dropna()
        features = build_features(history, rows.index, self.temperature)
        # Trees cannot predict values above those seen in training, and consumption is
        # growing. So the model learns the distance from the recent level instead.
        target = rows - features["level_week"]
        usable = target.notna()
        self.model = lgb.LGBMRegressor(**PARAMS)
        self.model.fit(features[usable], target[usable])

    def __call__(self, history: pd.Series, hours: pd.DatetimeIndex) -> pd.Series:
        first_hour = hours[0].tz_convert(TIMEZONE)
        month = (first_hour.year, first_hour.month)
        if month != self.trained_for:
            self._train(history)
            self.trained_for = month

        recent = history.loc[history.index[-1] - HISTORY_NEEDED :]
        features = build_features(recent, hours, self.temperature)
        predicted = self.model.predict(features) + features["level_week"]
        return pd.Series(predicted, index=hours)
