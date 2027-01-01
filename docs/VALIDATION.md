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

## SARIMA
SARIMA(2,0,1)(0,1,1,24), trained on the last 5 weeks at the start of each month and updated
every day with the new values. A weekly rhythm inside the model would last 168 hours and need
too much memory, so weekdays, days off and holidays (treated as Sundays) are external inputs.

Validation MAE is 79.3 MWh. The design was chosen on a few months, not on the full year:

| Version | Feb 2026 | Apr 2026 | Jun 2026 |
|---|---|---|---|
| Difference from the previous week | 159.7 | - | 86.2 |
| Weekday inputs, 8 weeks | 129.2 | - | 61.9 |
| + holidays, 5 weeks | - | 91.1 | - |
| + different rhythm on days off, 5 weeks | 105.3 | 80.3 | 58.5 |

## LightGBM with temperature
Same model, with three more inputs: forecast temperature of the hour, average of the Danish
day, and difference between that average and the last known week. Temperatures were forecast
48 hours before each hour, so they were known at issue time (see `docs/DATA.md`).

| Version | MAE (MWh) |
|---|---|
| Without temperature | 79.9 |
| Only the temperature of the hour | 75.0 |
| All three inputs | 71.3 |
| Without temperature, trained from February 2024 | 81.7 |
| All three inputs, trained from February 2024 | 72.6 |

There are no temperature forecasts before 5 February 2024. The last two rows show that this
gap does not explain the improvement. The three inputs were fixed before seeing the results.

## LightGBM with temperature and wind
The error analysis showed that forecasts were too low on windy days. Three wind inputs were
added, built like the temperature ones. The rule was set before seeing the results: keep wind
only if the 95% range of the improvement excludes zero.

| Version | MAE (MWh) |
|---|---|
| Temperature only | 71.3 |
| + wind of the hour | 67.2 |
| + all three wind inputs | 65.2 |

The improvement is 6.1 MWh (95% range about 3.6 to 8.5), so wind was kept.

## Comparison
See `notebooks/02_models.ipynb`. Without weather, LightGBM and SARIMA are tied and their
simple average is better than both (75.0 MWh). With temperature and wind, LightGBM alone
reaches 65.2 MWh, and averaging it with SARIMA does not improve it.

**Final model: LightGBM with temperature and wind.** It is fixed before the final test.

Prophet is not a candidate for the final forecast: it has the highest error of the three
models without weather, and adding it to the average of the other two does not lower the
error. Its code, tests and results stay in the project as part of the comparison.

## Final test
Run on 2026-12-28 with `make final-test`, after the model was fixed. Period: 2026-09-01 to
2026-12-08, 99 days that were not used to choose the model.

| | MAE (MWh) | % of mean load | Bias (MWh) |
|---|---|---|---|
| Baseline | 108.2 | 5.9 | -32.8 |
| Final model | 62.5 | 3.4 | -19.8 |

- The error is 42% lower than the baseline. The daily difference is 46 MWh (95% range 33 to
  58), and the model is better on 82% of days.
- 82% of hours are within 100 MWh.
- **Compared with the same dates of 2025** (validation), the error is higher: 62.5 against
  52.3 MWh. The baseline error is higher too, 108.2 against 85.7.
- **Peaks remain the weak point:** the highest hour of the day is 92 MWh too low on average.
- The period covers autumn only. It says nothing about January and February, the hardest
  months in validation.
- These values are `Preliminary`: a later download may change the results slightly.

The model must not be changed because of these results.

## Live forecast
`make forecast` predicts tomorrow with the same steps as the final test: training with the data
known at the start of the month, then values known at 10:00 today. A test checks that both
give the same numbers.

- It stops if the consumption of the last needed hour or any weather value is missing.
- It warns if the last week is below 90% or above 130% of the same week one year before. From
  January 2025 to 19 December 2026 the ratio stayed between 91% and 128%.
- On 2026-12-28 the ratio was 84%, and one hour was reported at 622 MWh, against a minimum of
  about 1,265 MWh in the same week of the three previous years. The values are provisional and
  may be wrong. They are not corrected by hand: the forecast is
  marked in the log (`unusual_data`). The dashboard does not show this mark.

### Daily log
A GitHub Actions job, started by an external timer, runs the same steps every day (`make daily`) and saves the forecast in
the branch `forecast-log`. Saved forecasts are never changed.

- A day is scored when its actual demand is published. The score is `provisional` until Energinet
  revises the values, then `revised`. The live accuracy uses revised days only.
- Forecasts made after 12:00, when bids close, stay in the average and are marked.
- On 2026-12-28 the log had one forecast, for 29 December, and no scored day. That run was started by
  hand and finished after 12:00.

### Replayed days
`make replay` forecasts 9 to 27 December 2026, between the final test and the first live forecast. The
forecasts were made on 28 December, with the data cut at 10:00 on the day before. They are not live, and
the dashboard keeps them out of the live accuracy. Two other numbers, for provisional and for
final demand values, include both kinds of days and say how many there are of each. The model was not changed because of them.

| Days | Model MAE (MWh, % of mean load) | Baseline MAE (MWh, % of mean load) |
|---|---|---|
| All 19 days | 200.5 (10.4%) | 310.8 (16.0%) |
| 9 to 20 December (12 days) | 71.6 (3.4%) | 150.3 (7.0%) |
| 21 to 27 December (7 days) | 421.6 (26.3%) | 586.1 (36.6%) |

The split was made after seeing the results, to describe the jump. The demand values are all
provisional, and those from 21 December look wrong: the lowest hour is 622 MWh, against 1,265 to 1,416
in the same days of the three previous years. In the same days of 2025 the daily error of the model was
between 49 and 103 MWh. This points to the data, but it is not proven: the days will be scored
again when the values are revised.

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
- One point, Copenhagen, stands for the weather of the whole of DK2.
- The final test covers only September to early December, not a full year.
- The exploration included monthly averages of the final test period, to check a method change.
  No model was scored on it before the final test.
