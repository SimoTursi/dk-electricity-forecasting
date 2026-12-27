"""Tests for the validation setup and the baseline. The main risk is data leakage."""

import numpy as np
import pandas as pd
import pytest

from src.baseline import seasonal_naive
from src.validation import (
    TEST_PERIOD,
    VALIDATION_PERIOD,
    hours_of_day,
    last_known_hour,
    score,
    walk_forward,
)


@pytest.fixture
def consumption():
    """Invented series in which every hour has a different value."""
    index = pd.date_range("2024-01-01", "2024-12-31 23:00", freq="h", tz="UTC")
    return pd.Series(np.arange(len(index), dtype=float) + 1, index=index)


def test_validation_ends_before_the_final_test():
    assert pd.Timestamp(VALIDATION_PERIOD[1]) < pd.Timestamp(TEST_PERIOD[0])


@pytest.mark.parametrize(
    ("day", "expected"), [("2024-03-31", 23), ("2024-06-01", 24), ("2024-10-27", 25)]
)
def test_a_danish_day_can_have_23_24_or_25_hours(day, expected):
    assert len(hours_of_day(pd.Timestamp(day))) == expected


def test_last_known_hour_is_the_morning_before():
    # 10:00 in Denmark is 09:00 UTC in winter and 08:00 UTC in summer
    winter = last_known_hour(pd.Timestamp("2024-01-10"))
    summer = last_known_hour(pd.Timestamp("2024-06-10"))
    assert winter == pd.Timestamp("2024-01-09 06:00", tz="UTC")
    assert summer == pd.Timestamp("2024-06-09 05:00", tz="UTC")


def test_model_never_receives_future_data(consumption):
    checked = []

    def spy(history, hours):
        issue_time = hours[0].tz_convert("Europe/Copenhagen") - pd.Timedelta(hours=14)
        assert history.index.max() < issue_time
        checked.append(hours[0])
        return pd.Series(0.0, index=hours)

    walk_forward(spy, consumption, ("2024-05-01", "2024-05-10"))
    assert len(checked) == 10


def test_changing_the_future_does_not_change_the_forecast(consumption):
    day = pd.Timestamp("2024-05-10")
    period = ("2024-05-10", "2024-05-10")
    changed = consumption.copy()
    changed.loc[changed.index > last_known_hour(day)] = 999_999.0

    before = walk_forward(seasonal_naive, consumption, period)["forecast"]
    after = walk_forward(seasonal_naive, changed, period)["forecast"]
    pd.testing.assert_series_equal(before, after)


def test_baseline_copies_the_same_hour_of_the_previous_week(consumption):
    hours = hours_of_day(pd.Timestamp("2024-05-10"))
    expected = consumption.loc[hours - pd.Timedelta(days=7)].to_numpy()
    assert seasonal_naive(consumption, hours).to_numpy() == pytest.approx(expected)


@pytest.mark.parametrize(
    "day", ["2024-03-31", "2024-04-07", "2024-10-27", "2024-11-03"]
)
def test_baseline_follows_the_clock_when_the_time_changes(consumption, day):
    # Replace each value with its Danish clock hour: the forecast must match it
    clock_hour = consumption.index.tz_convert("Europe/Copenhagen").hour
    series = pd.Series(clock_hour.astype(float), index=consumption.index)
    hours = hours_of_day(pd.Timestamp(day))
    expected = hours.tz_convert("Europe/Copenhagen").hour.to_numpy(dtype=float)
    if day == "2024-04-07":
        expected[2] = 3.0  # 02:00 did not exist the week before
    assert seasonal_naive(series, hours).to_numpy() == pytest.approx(expected)


def test_missing_forecast_is_an_error(consumption):
    def broken(history, hours):
        return pd.Series(np.nan, index=hours)

    with pytest.raises(ValueError, match="no forecast"):
        walk_forward(broken, consumption, ("2024-05-01", "2024-05-01"))


def test_score_on_a_hand_calculated_example():
    results = pd.DataFrame(
        {"actual": [100.0, 200.0, np.nan], "forecast": [110.0, 180.0, 50.0]}
    )
    scores = score(results)
    assert scores["hours"] == 2
    assert scores["mae_mwh"] == pytest.approx(15)
    assert scores["mape_pct"] == pytest.approx(10)
    assert scores["mae_pct_of_mean_load"] == pytest.approx(10)
    assert scores["bias_mwh"] == pytest.approx(-5)
