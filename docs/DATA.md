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
3. **The latest hour may be incomplete.** At the check, the last hour was 1526 MWh after
   2123 MWh the hour before. To investigate in step 3.
4. **Method change.** Energinet calculates values differently from 2026-09-01.
   Check for a jump in the series.
5. **Rate limits.** Too many requests return HTTP 429 with a waiting time.

## Forecast time
The forecast for day D is issued at 10:00 Danish time on day D-1. At that moment most of
day D-1 is still unknown, so a 24-hour lag would leak future data for most hours.
Lags of 48 hours or more are known for every hour of day D, provided that data arrives
within a few hours, as seen at the check. The baseline uses a 168-hour lag, so it is safe.
