# Validation note

## How it works
Walk-forward validation replays the past, one day at a time. For each target day D (Danish
calendar day, 23, 24 or 25 hours):

1. cut the data at the last hour known at 10:00 Danish time on day D-1;
2. give the model only that part, and ask for all the hours of day D;
3. compare with the actual values, then move to the next day.

The cut is made outside the models, so they cannot see future data. Tests check this.

## Periods (Danish days, both ends included)
| Period | Days | Use |
|---|---|---|
| Before 2025-09-01 | from 2023-01-01 | First training data |
| 2025-09-01 to 2026-08-31 | 365 | Validation: compare and choose models |
| 2026-09-01 to 2026-12-08 | 99 | Final test: used once, at the end |

Data after 2026-12-08 was still provisional on 2026-12-27, so it is not scored.

## Baseline
Seasonal naive: same Danish clock hour, seven days earlier. Validation results are in
`reports/baseline_validation.csv`, created by `make evaluate`.

## Metrics
- **MAE**: average error in MWh, ignoring its sign.
- **MAPE**: average error as a percentage of the actual value of each hour.
- **MAE as % of mean load**: the plain-language version.
- **Bias**: average signed error. Negative means that forecasts are too low.

## Assumptions and limits
- An hour is considered known 3 hours after it starts. This comes from one check of the live
  API, on 2026-12-27.
- Past values are the revised ones. A live forecast would use provisional values, so real
  errors may be larger.
- The final test covers only September to early December, not a full year.
- The exploration included monthly averages of the final test period, to check a method change.
  No model has been scored on it.
