"""Build the clean hourly table from the raw JSON files, using DuckDB.

Run with: python -m src.clean
"""

import sys
from pathlib import Path

import duckdb

RAW_DIR = Path("data/raw")
DB_PATH = Path("data/processed/consumption.duckdb")

# Each JSON file has one long list called "records": unnest gives one row per hour
LOAD_SQL = """
CREATE OR REPLACE TEMP TABLE raw AS
SELECT
    record.TimeUTC::TIMESTAMP AS time_utc,
    record.Version::VARCHAR   AS version,
    record.GrossCon::DOUBLE   AS consumption_mwh
FROM (SELECT unnest(records) AS record FROM read_json(?))
"""

# If an hour appears twice, keep the most reliable version
DEDUPLICATE_SQL = """
CREATE OR REPLACE TEMP TABLE one_row_per_hour AS
SELECT * FROM raw
QUALIFY row_number() OVER (
    PARTITION BY time_utc
    ORDER BY CASE version WHEN 'Final' THEN 1 WHEN 'Preliminary' THEN 2 ELSE 3 END
) = 1
"""

# The newest hour can be published before all its measurements have arrived
DROP_NEWEST_SQL = """
DELETE FROM one_row_per_hour
WHERE version = 'Initial'
  AND time_utc = (SELECT max(time_utc) FROM one_row_per_hour)
"""

# Join the data to a complete list of hours, so that gaps become visible NULLs.
# Zero or negative consumption is impossible for a whole region: treat it as missing.
BUILD_SQL = """
CREATE OR REPLACE TABLE consumption AS
WITH hours AS (
    SELECT unnest(generate_series(min(time_utc), max(time_utc), INTERVAL 1 HOUR))
        AS time_utc
    FROM one_row_per_hour
)
SELECT
    hours.time_utc,
    hours.time_utc AT TIME ZONE 'UTC' AT TIME ZONE 'Europe/Copenhagen' AS time_dk,
    CASE WHEN d.consumption_mwh > 0 THEN d.consumption_mwh END AS consumption_mwh,
    d.version
FROM hours
LEFT JOIN one_row_per_hour AS d USING (time_utc)
ORDER BY hours.time_utc
"""


def build_table(connection: duckdb.DuckDBPyConnection, raw_dir: Path) -> None:
    """Create the table `consumption`: one row per UTC hour, gaps kept as NULL."""
    connection.execute(LOAD_SQL, [str(raw_dir / "consumption_DK2_*.json")])
    connection.execute(DEDUPLICATE_SQL)
    connection.execute(DROP_NEWEST_SQL)
    connection.execute(BUILD_SQL)


def main() -> None:
    if not list(RAW_DIR.glob("consumption_DK2_*.json")):
        sys.exit("No raw data found. Run `make download` first.")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(DB_PATH)) as connection:
        build_table(connection, RAW_DIR)
        hours, missing, first, last = connection.execute(
            """
            SELECT count(*), count(*) - count(consumption_mwh),
                   min(time_utc), max(time_utc)
            FROM consumption
            """
        ).fetchone()
    print(f"{hours} hours, {missing} missing, {first} to {last} UTC -> {DB_PATH}")


if __name__ == "__main__":
    main()
