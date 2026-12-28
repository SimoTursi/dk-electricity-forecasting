"""Tests for the replay: same rules as the final test, and visible differences."""

import pandas as pd
import pytest

from src.replay import REPLAY_PERIOD, check_against_final_test
from src.validation import TEST_PERIOD


@pytest.fixture
def test_days():
    table = pd.read_csv("reports/final_test_hourly.csv", parse_dates=["time_utc"])
    return table.assign(day="2026-12-08")


def test_replay_starts_after_the_final_test():
    assert REPLAY_PERIOD[0] > TEST_PERIOD[1]


def test_replay_must_match_the_final_test(test_days):
    assert check_against_final_test(test_days) == 1
    with pytest.raises(ValueError, match="differs"):
        check_against_final_test(test_days.assign(forecast=0.0))
