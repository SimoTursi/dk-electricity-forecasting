"""Score the baseline on the validation period and save the results.

The final test period is not used here.
Run with: python -m src.evaluate
"""

from pathlib import Path

import pandas as pd

from src.baseline import seasonal_naive
from src.validation import (
    TIMEZONE,
    VALIDATION_PERIOD,
    load_consumption,
    score,
    walk_forward,
)

REPORT_DIR = Path("reports")


def main() -> None:
    results = walk_forward(seasonal_naive, load_consumption(), VALIDATION_PERIOD)
    month = results.index.tz_convert(TIMEZONE).strftime("%Y-%m")

    overall = score(results).to_frame("all").T
    by_month = pd.DataFrame({m: score(g) for m, g in results.groupby(month)}).T
    table = pd.concat([overall, by_month]).rename_axis("period").round(2)
    table["hours"] = table["hours"].astype(int)

    REPORT_DIR.mkdir(exist_ok=True)
    path = REPORT_DIR / "baseline_validation.csv"
    table.to_csv(path)
    print(f"Seasonal naive, validation {' to '.join(VALIDATION_PERIOD)}")
    print(table.to_string())
    print(f"Saved to {path}")


if __name__ == "__main__":
    main()
