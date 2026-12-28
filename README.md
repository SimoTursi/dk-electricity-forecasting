# Forecast log

Written every day by the workflow "Daily forecast". Do not edit by hand.

- `forecasts.csv`: one row per hour. Rows are only added, never changed.
- `actuals.csv`: actual demand for the same hours. `Initial` values are provisional.
- `scores.csv`: average error of each day. Only days marked `revised` are reliable.

Demand: Energinet (www.energidataservice.dk), CC BY 4.0.
[Weather data by Open-Meteo.com](https://open-meteo.com/), CC BY 4.0.
