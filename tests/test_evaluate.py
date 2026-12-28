"""Tests for the evaluation periods."""

import pandas as pd

from src.evaluate import split_by_month
from src.validation import TEST_PERIOD, VALIDATION_PERIOD


def test_months_are_cut_at_the_end_of_the_period():
    assert split_by_month(("2026-11-01", "2026-12-08")) == [
        ("2026-11-01", "2026-11-30"),
        ("2026-12-01", "2026-12-08"),
    ]


def test_every_day_is_forecast_once():
    for period in (VALIDATION_PERIOD, TEST_PERIOD):
        months = split_by_month(period)
        days = [day for month in months for day in pd.date_range(*month)]
        assert days == list(pd.date_range(*period))


def test_final_test_starts_after_validation():
    assert pd.Timestamp(TEST_PERIOD[0]) > pd.Timestamp(VALIDATION_PERIOD[1])
