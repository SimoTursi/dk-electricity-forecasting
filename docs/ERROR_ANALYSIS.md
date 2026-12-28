# Error report

Final model: LightGBM with temperature forecasts. Validation period: 2025-09-01 to 2026-08-31.
Details and charts: `notebooks/03_error_analysis.ipynb`.

## In plain words
Eastern Denmark uses about 1,787 MWh per hour. The forecast made the day before is wrong by
71 MWh on average, about 4%. The simple rule "same hour as last week" is wrong by 106 MWh.
Three hours out of four are within 100 MWh.

## Where the model is weaker
| Situation | Model error (MWh) | Baseline error (MWh) | Note |
|---|---|---|---|
| Highest hour of the day | 96 | 107 | Forecast 81 MWh too low on average |
| Holidays (10 days) | 91 | 167 | Worse than the baseline on Christmas Day and New Year's Day |
| Other days around Christmas (11 days) | 86 | 125 | Forecast 54 MWh too low |
| Weekends | 77 | 108 | |
| Working days | 68 | 101 | |
| Days below 0 °C (forecast) | 94 | 179 | Same share of consumption as other days, about 4% |
| Clock changes (2 days) | 45 and 50 | 68 and 95 | No problem found, but only two cases |

- From April to September the forecast is too low from late morning to early afternoon. The
  cause is unknown.
- On the worst days nearly all hours are wrong in the same direction. The worst 10% of days
  hold 21% of the total error.

## What it means
- Add a margin to the forecast peak when planning capacity.
- Recent errors cannot correct the forecast much: at 10:00 the last complete day is two days
  before the target, and the errors of days that far apart are weakly linked (0.19).
- Wind is the next input to test: the model is too low on windy days. The link is clear, the
  cause is not proven.
