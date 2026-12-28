# Error report

Final model: LightGBM with temperature and wind forecasts.
Validation period: 2025-09-01 to 2026-08-31.
Details and charts: `notebooks/03_error_analysis.ipynb`.

## In plain words
Eastern Denmark uses about 1,787 MWh per hour. The forecast made the day before is wrong by
65 MWh on average, about 3.7%. The simple rule "same hour as last week" is wrong by 106 MWh.

## Where the model is weaker
| Situation | Model error (MWh) | Baseline error (MWh) | Note |
|---|---|---|---|
| Highest hour of the day | 90 | 107 | Forecast 76 MWh too low on average |
| Holidays (10 days) | 78 | 167 | Worse than the baseline only on New Year's Day |
| Weekends | 72 | 108 | |
| Working days | 62 | 101 | |
| Days below 0 °C (forecast) | 78 | 179 | Not larger as a share of consumption |
| Clock changes (2 days) | 54 and 44 | 68 and 95 | No problem found, but only two cases |

- From April to September the forecast is too low from late morning to early afternoon. The
  cause is unknown.
- On most of the worst days nearly all hours are wrong in the same direction. The worst 10%
  of days hold 18% of the total error.

## What it led to
An earlier version used temperature only and was 44 MWh too low on the windiest days. Adding
wind forecasts removed that pattern and lowered the average error from 71 to 65 MWh. The link
is clear, the cause is not proven.

## What it means
- Add a margin to the forecast peak when planning capacity.
- Recent errors cannot correct the forecast much: at 10:00 the last complete day is two days
  before the target, and the errors of days that far apart are weakly linked (0.24).
