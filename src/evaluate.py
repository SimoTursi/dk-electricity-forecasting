"""Compare the models on the validation period and save the results.

The final test period is not used here.
Run all the models:   python -m src.evaluate
Run only some models: python -m src.evaluate prophet
(the others are read from their last saved forecasts)
"""

import multiprocessing
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from src.baseline import seasonal_naive
from src.lightgbm_model import LightGBMForecaster
from src.prophet_model import ProphetForecaster
from src.sarima_model import SarimaForecaster
from src.validation import (
    TIMEZONE,
    VALIDATION_PERIOD,
    Model,
    load_consumption,
    score,
    walk_forward,
)
from src.weather import load_weather

REPORT_DIR = Path("reports")
FORECAST_DIR = Path("data/processed")
BASELINE = "seasonal_naive"
MODELS = (
    BASELINE,
    "lightgbm",
    "prophet",
    "sarima",
    "lightgbm_temp",  # with temperature forecasts
    "lightgbm_weather",  # with temperature and wind forecasts: the final model
)
WORKERS = 3  # low, to stay within 8 GB of RAM


def new_forecaster(name: str) -> Model:
    """Create a model that has not been trained yet."""
    if name == "lightgbm":
        return LightGBMForecaster()
    if name == "lightgbm_temp":
        return LightGBMForecaster(load_weather()[["temperature"]])
    if name == "lightgbm_weather":
        return LightGBMForecaster(load_weather())
    if name == "prophet":
        return ProphetForecaster()
    if name == "sarima":
        return SarimaForecaster()
    return seasonal_naive


def split_by_month(period: tuple[str, str]) -> list[tuple[str, str]]:
    """Cut a period into months. The first and the last can be incomplete."""
    first, last = pd.Timestamp(period[0]), pd.Timestamp(period[1])
    return [
        (f"{max(month.start_time, first):%F}", f"{min(month.end_time, last):%F}")
        for month in pd.period_range(first, last, freq="M")
    ]


def forecast_month(name: str, period: tuple[str, str]) -> pd.DataFrame:
    """Walk forward through one month, starting from an untrained model."""
    return walk_forward(new_forecaster(name), load_consumption(), period)


def forecast_period(
    name: str, pool: ProcessPoolExecutor, period: tuple[str, str] = VALIDATION_PERIOD
) -> pd.DataFrame:
    """Forecast a period, several months at a time.

    Models are trained again every month anyway, so running the months separately
    gives the same result, only faster.
    """
    months = split_by_month(period)
    return pd.concat(pool.map(forecast_month, [name] * len(months), months))


def daily_mae(results: pd.DataFrame) -> pd.Series:
    """Return the mean absolute error of each Danish day."""
    error = (results["forecast"] - results["actual"]).abs()
    return error.groupby(results.index.tz_convert(TIMEZONE).date).mean()


def compare(all_results: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return one row of scores per model, with the gain over the baseline."""
    table = pd.DataFrame({name: score(r) for name, r in all_results.items()}).T
    baseline_mae = table.loc[BASELINE, "mae_mwh"]
    table["mae_gain_pct"] = (1 - table["mae_mwh"] / baseline_mae) * 100
    baseline_days = daily_mae(all_results[BASELINE])
    table["days_better_pct"] = [
        (daily_mae(results) < baseline_days).mean() * 100
        for results in all_results.values()
    ]
    return table.rename_axis("model").round(2)


def compare_by_month(all_results: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return the MAE of each model in each month."""
    columns = {}
    for name, results in all_results.items():
        month = results.index.tz_convert(TIMEZONE).strftime("%Y-%m")
        error = (results["forecast"] - results["actual"]).abs()
        columns[name] = error.groupby(month).mean()
    return pd.DataFrame(columns).rename_axis("month").round(1)


def main() -> None:
    requested = sys.argv[1:] or MODELS
    unknown = set(requested) - set(MODELS)
    if unknown:
        sys.exit(f"Unknown models: {sorted(unknown)}. Choose from: {MODELS}")

    REPORT_DIR.mkdir(exist_ok=True)
    all_results = {}
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(WORKERS, mp_context=context) as pool:
        for name in MODELS:
            path = FORECAST_DIR / f"validation_{name}.csv"
            if name in requested or not path.exists():
                start = time.perf_counter()
                forecast_period(name, pool).to_csv(path)
                seconds = time.perf_counter() - start
                print(f"{name}: done in {seconds:.0f} s", flush=True)
            else:
                print(f"{name}: read from {path}")
            all_results[name] = pd.read_csv(path, index_col=0, parse_dates=True)

    overall = compare(all_results)
    by_month = compare_by_month(all_results)
    overall.to_csv(REPORT_DIR / "validation_models.csv")
    by_month.to_csv(REPORT_DIR / "validation_mae_by_month.csv")
    print(f"\nValidation {' to '.join(VALIDATION_PERIOD)}\n")
    print(overall.to_string(), "\n\nMAE by month (MWh)\n", by_month.to_string(), sep="")


if __name__ == "__main__":
    main()
