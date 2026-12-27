"""Tests for the features and the LightGBM model, mostly about data leakage."""

import numpy as np
import pandas as pd
import pytest

from src import lightgbm_model
from src.features import HISTORY_NEEDED, LAGS, build_features
from src.lightgbm_model import LightGBMForecaster
from src.validation import hours_of_day, last_known_hour, walk_forward


@pytest.fixture
def consumption():
    """Invented series: a daily rhythm plus random noise."""
    index = pd.date_range("2024-01-01", "2024-12-31 23:00", freq="h", tz="UTC")
    noise = np.random.default_rng(42).normal(0, 20, len(index))
    return pd.Series(1500 + 200 * np.sin(index.hour / 24 * 6.28) + noise, index=index)


# Normal days and both clock changes
@pytest.mark.parametrize(
    "day", ["2024-05-10", "2024-03-31", "2024-04-01", "2024-10-27"]
)
def test_features_do_not_change_when_the_future_changes(consumption, day):
    day = pd.Timestamp(day)
    hours = hours_of_day(day)
    changed = consumption.copy()
    changed.loc[changed.index > last_known_hour(day)] = 999_999.0
    pd.testing.assert_frame_equal(
        build_features(consumption, hours), build_features(changed, hours)
    )


def test_every_lag_is_known_for_every_hour(consumption):
    for day in pd.date_range("2024-02-01", "2024-12-31"):
        newest_lag = hours_of_day(day)[-1] - pd.Timedelta(hours=min(LAGS))
        assert newest_lag <= last_known_hour(day)


def test_training_and_forecast_features_are_identical(consumption):
    """The same day must give the same row, alone or inside the full training set."""
    day = pd.Timestamp("2024-06-10")
    hours = hours_of_day(day)
    in_training = build_features(consumption, consumption.index).loc[hours]
    cut = last_known_hour(day)
    alone = build_features(consumption.loc[cut - HISTORY_NEEDED : cut], hours)
    pd.testing.assert_frame_equal(in_training, alone)


def test_danish_holidays(consumption):
    def is_holiday(day):
        hours = hours_of_day(pd.Timestamp(day))
        return build_features(consumption, hours)["is_holiday"].unique().tolist()

    assert is_holiday("2024-03-28") == [1]  # Maundy Thursday
    assert is_holiday("2023-05-05") == [1]  # Great Prayer Day, last time in 2023
    assert is_holiday("2024-04-26") == [0]  # abolished from 2024


def test_model_is_repeatable_and_retrained_monthly(consumption, monkeypatch):
    small = {**lightgbm_model.PARAMS, "n_estimators": 20}
    monkeypatch.setattr(lightgbm_model, "PARAMS", small)
    trainings = []
    original = LightGBMForecaster._train

    def count(self, history):
        trainings.append(history.index[-1])
        original(self, history)

    monkeypatch.setattr(LightGBMForecaster, "_train", count)
    period = ("2024-05-30", "2024-06-02")
    first = walk_forward(LightGBMForecaster(), consumption, period)
    assert len(trainings) == 2
    second = walk_forward(LightGBMForecaster(), consumption, period)
    pd.testing.assert_frame_equal(first, second)
