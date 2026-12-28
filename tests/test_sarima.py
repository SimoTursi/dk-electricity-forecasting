"""Tests for the SARIMA model, on a short invented series to stay fast."""

import numpy as np
import pandas as pd
import pytest

from src import sarima_model
from src.sarima_model import SarimaForecaster, calendar_inputs
from src.validation import hours_of_day, last_known_hour


@pytest.fixture
def consumption(monkeypatch):
    """Daily rhythm plus noise. Training is cut to 2 weeks and a few iterations."""
    monkeypatch.setattr(sarima_model, "TRAINING_HOURS", 14 * 24)
    monkeypatch.setattr(sarima_model, "MAX_ITERATIONS", 5)
    index = pd.date_range("2024-05-01", "2024-06-30 23:00", freq="h", tz="UTC")
    noise = np.random.default_rng(42).normal(0, 10, len(index))
    rhythm = 200 * np.sin(index.hour / 24 * 2 * np.pi)
    return pd.Series(1500 + rhythm + noise, index=index)


def test_holiday_looks_like_a_sunday():
    good_friday = calendar_inputs(hours_of_day(pd.Timestamp("2024-03-29")))
    sunday = calendar_inputs(hours_of_day(pd.Timestamp("2024-03-24")))
    normal_friday = calendar_inputs(hours_of_day(pd.Timestamp("2024-03-22")))
    assert np.array_equal(good_friday, sunday)
    assert not np.array_equal(good_friday, normal_friday)


def test_daily_update_equals_reading_all_the_data_again(consumption):
    first, second = pd.Timestamp("2024-06-10"), pd.Timestamp("2024-06-11")
    model = SarimaForecaster()
    model(consumption.loc[: last_known_hour(first)], hours_of_day(first))
    start = model.last_seen - pd.Timedelta(hours=14 * 24 - 1)
    parameters = model.fitted.params

    history = consumption.loc[: last_known_hour(second)]
    hours = hours_of_day(second)
    updated = model(history, hours)

    everything = history.loc[start:]
    again = sarima_model.SARIMAX(
        everything.to_numpy(),
        exog=calendar_inputs(everything.index),
        order=sarima_model.ORDER,
        seasonal_order=sarima_model.SEASONAL_ORDER,
    ).filter(parameters)
    ahead = pd.date_range(
        history.index[-1] + pd.Timedelta(hours=1), hours[-1], freq="h"
    )
    expected = again.forecast(len(ahead), exog=calendar_inputs(ahead))[-len(hours) :]
    assert updated.to_numpy() == pytest.approx(expected, abs=0.01)


def test_forecast_covers_the_target_day_and_follows_the_rhythm(consumption):
    day = pd.Timestamp("2024-06-10")
    hours = hours_of_day(day)
    forecast = SarimaForecaster()(consumption.loc[: last_known_hour(day)], hours)
    assert list(forecast.index) == list(hours)
    assert (forecast - consumption[hours]).abs().mean() < 40
