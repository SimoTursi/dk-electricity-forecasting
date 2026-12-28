# Data note

Checked on 2026-12-27 against the live API and the official website.

## Dataset
- Name: `GenerationProdTypeExchange` (Generation per Production Type and Exchange)
- Endpoint: `https://api.energidataservice.dk/dataset/GenerationProdTypeExchange`
- Resolution: 1 hour. Available from 2015-01-01, updated hourly.
- Filter: `PriceArea = DK2`

| Column | Meaning |
|---|---|
| `TimeUTC` | Start of the hour, UTC. Our time key. |
| `TimeDK` | Start of the hour, Danish time. |
| `PriceArea` | `DK1` or `DK2` |
| `Version` | `Initial`, `Preliminary` or `Final` |
| `GrossCon` | **Target.** Consumption including transmission loss, MWh |

## Why not the original candidates
- `ElectricityBalanceNonv`: discontinued on 2026-01-06, to be deleted in 2027.
- `ConsumptionDE35Hour`: the API answers "dataset not found".

## Licence
CC BY 4.0 ([terms](https://www.energidataservice.dk/terms-and-conditions)).
Credit the source and say if the data was changed.
Credit line: "Source: Energinet (www.energidataservice.dk)."
Day-ahead, Elspot and imbalance prices are excluded from this licence. We do not use them.

## Known issues
1. **Values are revised.** `Initial` values come from real-time measurements and can
   contain errors. Later they are replaced by `Preliminary` and then `Final` settlement
   data. The API shows only the best version, so history is cleaner than the data
   available on the day of a live forecast. Backtest errors may therefore be optimistic.
2. **Revision delay.** Documented as 8-10 days. On the check date, DK2 values were still
   `Initial` from 2026-12-08 23:00 UTC onwards, about 19 days.
3. **The latest hour can be incomplete.** Confirmed: 2026-12-27 13:00 UTC was first published
   as 1526 MWh, then corrected to 2028 MWh. The cleaning step drops the newest hour when it
   is `Initial`.
4. **Method change.** Energinet calculates values differently from 2026-09-01. Growth over the
   previous year was 5-7% both in June-August and in September-November, so no obvious jump
   is visible.
5. **Rate limits.** Too many requests return HTTP 429 with a waiting time.
6. **Irregular recent values.** From about 2026-12-20 the `Initial` values lose part of their
   daily rhythm. The cause is unknown. Models should be scored on revised values only.

## Weather forecasts
Checked on 2026-12-28.

- Source: Open-Meteo [Previous Runs API](https://open-meteo.com/en/docs/previous-runs-api),
  weather model `ecmwf_ifs025` (ECMWF), one point in Copenhagen (55.68 N, 12.57 E).
- Variables: `temperature_2m_previous_day2` and `wind_speed_10m_previous_day2`, the values
  forecast 48 hours before each hour.
  For the last hour of day D, that is the evening of day D-2, so it is known at 10:00 on D-1.
  The 24-hour versions (`previous_day1`) would leak the future for most hours.
- Coverage: from 2024-02-05, no missing hours.
- Licence: [CC BY 4.0](https://open-meteo.com/en/licence). The free API is for
  **non-commercial use only**.
  Credit line: "[Weather data by Open-Meteo.com](https://open-meteo.com/)".
- DMI was not used: its documentation says that its API keeps only the last 48 hours.

## Forecast time
The forecast for day D is issued at 10:00 Danish time on day D-1. At that moment most of
day D-1 is still unknown, so a 24-hour lag would leak future data for most hours.
Lags of 48 hours or more are known for every hour of day D, provided that data arrives
within a few hours, as seen at the check. The baseline uses a 168-hour lag, so it is safe.
