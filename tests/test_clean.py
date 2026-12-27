"""Tests for the cleaning step, on small invented files."""

import json
from datetime import datetime

import duckdb
import pytest

from src.clean import build_table


@pytest.fixture
def clean(tmp_path):
    """Return a function: raw rows in, clean rows out."""

    def run(rows):
        records = [
            {"TimeUTC": time, "Version": version, "GrossCon": value}
            for time, version, value in rows
        ]
        path = tmp_path / "consumption_DK2_2024.json"
        path.write_text(json.dumps({"records": records}))
        connection = duckdb.connect()
        build_table(connection, tmp_path)
        return connection.execute(
            "SELECT time_utc, time_dk, consumption_mwh, version FROM consumption"
        ).fetchall()

    return run


def test_missing_hour_becomes_an_empty_row(clean):
    rows = clean(
        [
            ("2024-01-01T00:00:00", "Final", 1000.0),
            ("2024-01-01T02:00:00", "Final", 1200.0),
        ]
    )
    assert [row[2] for row in rows] == [1000.0, None, 1200.0]


def test_duplicate_hour_keeps_the_most_reliable_version(clean):
    rows = clean(
        [
            ("2024-01-01T00:00:00", "Initial", 1.0),
            ("2024-01-01T00:00:00", "Final", 3.0),
            ("2024-01-01T00:00:00", "Preliminary", 2.0),
        ]
    )
    assert [row[2] for row in rows] == [3.0]


@pytest.mark.parametrize(("version", "expected"), [("Initial", 1), ("Final", 2)])
def test_newest_hour_is_dropped_only_if_initial(clean, version, expected):
    rows = clean(
        [
            ("2024-01-01T00:00:00", "Initial", 1000.0),
            ("2024-01-01T01:00:00", version, 700.0),
        ]
    )
    assert len(rows) == expected


def test_impossible_values_become_missing(clean):
    rows = clean(
        [
            ("2024-01-01T00:00:00", "Final", 0.0),
            ("2024-01-01T01:00:00", "Final", -5.0),
        ]
    )
    assert [row[2] for row in rows] == [None, None]


def test_spring_clock_change_skips_two_o_clock(clean):
    rows = clean(
        [
            ("2024-03-31T00:00:00", "Final", 1000.0),
            ("2024-03-31T01:00:00", "Final", 1000.0),
        ]
    )
    assert [row[1] for row in rows] == [
        datetime(2024, 3, 31, 1),
        datetime(2024, 3, 31, 3),
    ]


def test_autumn_clock_change_keeps_both_two_o_clocks(clean):
    rows = clean(
        [
            ("2024-10-27T00:00:00", "Final", 1000.0),
            ("2024-10-27T01:00:00", "Final", 900.0),
        ]
    )
    # Same Danish time twice, but two separate UTC hours
    assert [row[1] for row in rows] == [datetime(2024, 10, 27, 2)] * 2
    assert [row[2] for row in rows] == [1000.0, 900.0]
