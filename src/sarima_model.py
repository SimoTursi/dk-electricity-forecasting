"""SARIMA forecaster: the classic statistical method for series with a rhythm."""

import warnings

import holidays
import numpy as np
import pandas as pd
from statsmodels.tools.sm_exceptions import ConvergenceWarning, EstimationWarning
from statsmodels.tsa.statespace.sarimax import SARIMAX, SARIMAXResults

from src.validation import TIMEZONE

# (2,0,1): uses the last 2 values and the last error.
# (0,1,1,24): works on the change from the same hour of the day before.
ORDER = (2, 0, 1)
SEASONAL_ORDER = (0, 1, 1, 24)
TRAINING_HOURS = 5 * 7 * 24  # recent weeks only: SARIMA is slow on long series
MAX_ITERATIONS = 50
SUNDAY = 6


def calendar_inputs(hours: pd.DatetimeIndex) -> np.ndarray:
    """Describe the weekly rhythm, because SARIMA here only knows the daily one.

    A weekly rhythm inside SARIMA would last 168 hours and need too much memory.
    Danish holidays are treated as Sundays.
    """
    clock = hours.tz_convert(TIMEZONE)
    dates = clock.tz_localize(None).normalize()
    years = range(dates.min().year, dates.max().year + 1)
    holiday_dates = pd.DatetimeIndex(list(holidays.Denmark(years=years)))
    weekday = np.where(dates.isin(holiday_dates), SUNDAY, clock.dayofweek)

    # One level for each weekday (Monday is the reference)
    columns = [weekday == number for number in range(1, 7)]
    # Days off also have a different shape: smooth waves of 24 and 12 hours
    day_off = weekday >= 5
    for waves_per_day in (1, 2):
        angle = 2 * np.pi * waves_per_day * clock.hour.to_numpy() / 24
        columns += [day_off * np.sin(angle), day_off * np.cos(angle)]
    return np.column_stack(columns).astype(float)


class SarimaForecaster:
    """Trained again at the start of every month, and updated daily with new values."""

    def __init__(self) -> None:
        self.trained_for: tuple[int, int] | None = None
        self.fitted: SARIMAXResults | None = None
        self.last_seen: pd.Timestamp | None = None

    def _train(self, history: pd.Series) -> None:
        recent = history.iloc[-TRAINING_HOURS:]
        model = SARIMAX(
            recent.to_numpy(),
            exog=calendar_inputs(recent.index),
            order=ORDER,
            seasonal_order=SEASONAL_ORDER,
        )
        with warnings.catch_warnings():
            # The search is stopped early on purpose, to limit the training time
            warnings.simplefilter("ignore", ConvergenceWarning)
            # A poor automatic first guess is replaced by zeros: no effect on validity
            warnings.simplefilter("ignore", EstimationWarning)
            self.fitted = model.fit(disp=False, maxiter=MAX_ITERATIONS)
        self.last_seen = history.index[-1]

    def _update(self, history: pd.Series) -> None:
        """Read the hours published since the last forecast, without retraining."""
        new = history.loc[history.index > self.last_seen]
        if len(new):
            self.fitted = self.fitted.extend(
                new.to_numpy(), exog=calendar_inputs(new.index)
            )
            self.last_seen = history.index[-1]

    def __call__(self, history: pd.Series, hours: pd.DatetimeIndex) -> pd.Series:
        first_hour = hours[0].tz_convert(TIMEZONE)
        month = (first_hour.year, first_hour.month)
        if month != self.trained_for:
            self._train(history)
            self.trained_for = month
        else:
            self._update(history)

        # Forecast from the first unknown hour, then keep only the target day
        one_hour = pd.Timedelta(hours=1)
        ahead = pd.date_range(self.last_seen + one_hour, hours[-1], freq="h")
        forecast = self.fitted.forecast(len(ahead), exog=calendar_inputs(ahead))
        return pd.Series(np.asarray(forecast), index=ahead)[hours]
