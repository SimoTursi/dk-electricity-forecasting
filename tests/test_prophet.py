"""Tests for the Prophet model, with one small real training."""

import numpy as np
import pandas as pd
import pytest

from src.prophet_model import ProphetForecaster, to_prophet_frame
from src.validation import hours_of_day, last_known_hour


@pytest.fixture(scope="module")
def consumption():
    """Invented series: a daily rhythm in Danish clock time."""
    index = pd.date_range("2024-01-01", "2024-04-30 23:00", freq="h", tz="UTC")
    clock_hour = index.tz_convert("Europe/Copenhagen").hour
    return pd.Series(1500 + 200 * np.sin(clock_hour / 24 * 2 * np.pi), index=index)


def test_every_hour_has_exactly_one_daily_rhythm():
    hours = pd.date_range("2024-01-01", "2024-12-31", freq="h", tz="UTC")
    situations = to_prophet_frame(hours).drop(columns="ds")
    assert (situations.sum(axis=1) == 1).all()


def test_forecast_is_complete_and_follows_a_sudden_change_in_level(consumption):
    day = pd.Timestamp("2024-04-20")
    hours = hours_of_day(day)
    history = consumption.loc[: last_known_hour(day)]

    model = ProphetForecaster()
    normal = model(history, hours)
    # Same trained model, but the last known week is 300 MWh higher
    higher = history.copy()
    higher.iloc[-7 * 24 :] += 300
    shifted = model(higher, hours)

    assert list(normal.index) == list(hours)
    assert (shifted - normal).to_numpy() == pytest.approx(300)
    assert normal.to_numpy() == pytest.approx(consumption[hours].to_numpy(), abs=40)


def test_clock_change_days_have_the_right_number_of_hours(consumption):
    day = pd.Timestamp("2024-03-31")
    forecast = ProphetForecaster()(
        consumption.loc[: last_known_hour(day)], hours_of_day(day)
    )
    assert len(forecast) == 23
    assert forecast.notna().all()
