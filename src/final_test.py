"""Score the final model on the final test period, against the baseline.

The model was fixed before this period was scored for the first time (2026-12-28).
Do not use these results to change the model: they would no longer be a fair test.
Run with: python -m src.final_test
"""

import multiprocessing
from concurrent.futures import ProcessPoolExecutor

from src.evaluate import (
    BASELINE,
    FORECAST_DIR,
    REPORT_DIR,
    WORKERS,
    compare,
    compare_by_month,
    forecast_period,
)
from src.validation import TEST_PERIOD

FINAL_MODEL = "lightgbm_weather"


def main() -> None:
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(WORKERS, mp_context=context) as pool:
        results = {
            name: forecast_period(name, pool, TEST_PERIOD)
            for name in (BASELINE, FINAL_MODEL)
        }

    REPORT_DIR.mkdir(exist_ok=True)
    for name, forecasts in results.items():
        forecasts.to_csv(FORECAST_DIR / f"test_{name}.csv")
    overall, by_month = compare(results), compare_by_month(results)
    overall.to_csv(REPORT_DIR / "final_test.csv")
    by_month.to_csv(REPORT_DIR / "final_test_mae_by_month.csv")
    print(f"Final test {' to '.join(TEST_PERIOD)}\n")
    print(overall.to_string(), "\n\nMAE by month (MWh)\n", by_month.to_string(), sep="")


if __name__ == "__main__":
    main()
