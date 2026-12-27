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
`reports/validation_models.csv`, created by `make evaluate`.

## LightGBM
Decision trees trained again at the start of each month, on all the data known by then.

- **Inputs**: hour, weekday, day of year, Danish holidays, consumption 48, 72, 168 and 336
  hours earlier, and the average level of the last known day and week.
- **Target**: distance from the average of the last known week. Trees cannot predict values
  above those seen in training, and consumption is growing.

Validation MAE is 79.9 MWh, against 105.6 for the baseline (24% lower).
To check the design, one choice was changed at a time:

| Version | MAE (MWh) |
|---|---|
| Chosen model | 79.9 |
| Without holiday inputs | 81.4 |
| Predicting consumption directly | 81.3 |
| Squared error instead of absolute error | 79.5 |

The last difference is too small to justify a change, so the original choice was kept.

## Prophet
Trend plus yearly, weekly and daily rhythms and Danish holidays, trained again at the start
of each month.

- **Daily rhythm**: four versions, for working days and weekends in cold and warm months.
- **Level correction**: Prophet does not look at recent values between two trainings, so each
  forecast is shifted by its average error over the last known week.

| Version | MAE (MWh) |
|---|---|
| Chosen model | 85.2 |
| One daily rhythm for all days | 93.8 |
| One daily rhythm, no level correction | 122.6 |

Without the level correction, Prophet is worse than the baseline (105.6).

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
