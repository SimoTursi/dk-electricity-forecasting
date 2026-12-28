"""Tests for the forecast of the next day."""

import numpy as np
import pandas as pd
import pytest

from src import lightgbm_model
from src.forecast import NORMAL_RATIO, ForecastError, forecast_day, level_ratio
from src.lightgbm_model import LightGBMForecaster
from src.validation import last_known_hour, walk_forward

DAY = pd.Timestamp("2025-03-12")


@pytest.fixture
def data(monkeypatch):
    """Invented consumption and weather, and a small model to keep the tests fast."""
    small = {**lightgbm_model.PARAMS, "n_estimators": 20}
    monkeypatch.setattr(lightgbm_model, "PARAMS", small)
    index = pd.date_range("2024-01-01", "2025-03-31 23:00", freq="h", tz="UTC")
    random = np.random.default_rng(42)
    daily = 200 * np.sin(index.hour / 24 * 6.28)
    consumption = pd.Series(
        1500 + daily + random.normal(0, 20, len(index)), index=index
    )
    weather = pd.DataFrame(
        {
            "temperature": random.normal(8, 3, len(index)),
            "wind": random.normal(15, 3, len(index)),
        },
        index=index,
    )
    return consumption, weather


def test_same_result_as_the_walk_forward_test(data):
    consumption, weather = data
    period = ("2025-03-01", f"{DAY:%Y-%m-%d}")
    tested = walk_forward(LightGBMForecaster(weather), consumption, period)
    live = forecast_day(DAY, consumption, weather)
    pd.testing.assert_series_equal(
        live["forecast"], tested["forecast"].reindex(live.index), check_names=False
    )


def test_values_after_the_deadline_are_not_used(data):
    consumption, weather = data
    changed = consumption.copy()
    changed.loc[changed.index > last_known_hour(DAY)] = 99_999.0
    pd.testing.assert_frame_equal(
        forecast_day(DAY, consumption, weather), forecast_day(DAY, changed, weather)
    )


def test_no_forecast_with_late_consumption_or_missing_weather(data):
    consumption, weather = data
    late = consumption.loc[: last_known_hour(DAY) - pd.Timedelta(hours=1)]
    with pytest.raises(ForecastError, match="not published yet"):
        forecast_day(DAY, late, weather)
    with pytest.raises(ForecastError, match="weather"):
        forecast_day(DAY, consumption, weather.loc[:"2025-03-11"])


def test_a_strange_week_is_detected(data):
    consumption, _ = data
    assert NORMAL_RATIO[0] < level_ratio(consumption) < NORMAL_RATIO[1]
    consumption.iloc[-7 * 24 :] *= 0.8
    assert level_ratio(consumption) < NORMAL_RATIO[0]
