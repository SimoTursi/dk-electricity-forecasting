# Next-day electricity demand in Eastern Denmark

**A forecast of tomorrow's hourly electricity demand, made with what is known at 10:00 today.**
Tested on 99 next-day forecasts, for days that were not used to choose the model, it was wrong by
**62.5 MWh on average, or 3.4% of demand**. That is **42% less** than the simple rule "same hour as
last week".

![Dashboard: forecast and actual demand on 11 October 2026, and the error on all 99 test days](docs/images/dashboard.png)

*The dashboard on 11 October 2026, the test day with the error closest to the average.*

## The business problem
Electricity must be produced at the moment it is used. Companies that buy and sell it have to
decide one day ahead: bids for the next day close at
[12:00 on the Nordic day-ahead market](https://support.nordpoolgroup.com/support/solutions/articles/8000077444-about-the-day-ahead-auction-in-nordics-baltics).

If demand is forecast too low or too high, the difference has to be corrected at the last minute.
So the question is: **how much closer can a model get than a simple rule, with only the data
available in the morning?**

## The solution
A forecast for every hour of tomorrow, using what is known at 10:00, two hours before bids close.
For now it is started by hand with one command; a
[daily automatic run](#next-a-daily-automatic-forecast) is the next step. A dashboard shows:
- how much electricity Eastern Denmark is expected to use, hour by hour, and when the peak comes;
- how far the forecast is usually from the real value;
- a warning when the latest demand data looks wrong.

## The results

| Final test, 1 September to 8 December 2026 | Average error | Share of demand |
|---|---|---|
| Same hour, week before (baseline) | 108.2 MWh | 5.9% |
| **Final model** | **62.5 MWh** | **3.4%** |

The final model was better than the baseline on 82% of the days. The savings in money were not
measured.

### Which model works best?
Three models were compared on a separate year, from September 2025 to August 2026. Without weather
data, LightGBM and SARIMA were tied. LightGBM was then improved with temperature and wind forecasts.

![Average error by model: baseline 105.6 MWh, Prophet 85.2, LightGBM 79.9, SARIMA 79.3, LightGBM with temperature 71.3, with temperature and wind 65.2](docs/images/model_comparison.png)

SARIMA was not tested with weather data, so this is not a general verdict on SARIMA.

### When does it help most?
In January and February, when the simple rule is at its worst, the model cuts the error by more
than half. In July it gives almost no advantage.

![Average error by month: the final model is below the baseline in every month, with the largest gap in January and February](docs/images/error_by_month.png)

### What did the error analysis change?
An earlier version used temperature only and was 44 MWh too low on the windiest days. With wind
forecasts as an input, the gap went down to 2 MWh. The link with wind is clear, the cause is not
proven.

![Average signed error by wind level, before and after adding wind: on the windiest days it goes from minus 44 to minus 2 MWh](docs/images/wind_effect.png)

## How it was built

```mermaid
flowchart LR
    A[Energinet API<br/>hourly demand] --> C[DuckDB<br/>cleaning with SQL]
    C --> D[Python and pandas<br/>model inputs]
    B[Open-Meteo API<br/>weather forecasts] --> D
    D --> E[LightGBM<br/>24-hour forecast]
    E --> F[Streamlit<br/>dashboard]
```

| Step | Tools | Code |
|---|---|---|
| Download with retries and checks | Python, REST APIs | [download.py](src/download.py), [weather.py](src/weather.py) |
| Cleaning | SQL, DuckDB | [clean.py](src/clean.py) |
| Model inputs | pandas | [features.py](src/features.py) |
| Models | LightGBM, SARIMA (statsmodels), Prophet | [LightGBM](src/lightgbm_model.py), [SARIMA](src/sarima_model.py), [Prophet](src/prophet_model.py) |
| Validation and final test | pandas | [validation.py](src/validation.py), [final_test.py](src/final_test.py) |
| Analysis | Jupyter, matplotlib | [exploration](notebooks/01_eda.ipynb), [comparison](notebooks/02_models.ipynb), [errors](notebooks/03_error_analysis.ipynb) |
| Dashboard | Streamlit, Altair | [app](app/streamlit_app.py) |
| Quality | pytest, ruff, Makefile | [tests](tests), [Makefile](Makefile) |

## The data
*Summary of the [data note](docs/DATA.md).*

- **Demand:** hourly values for Eastern Denmark (price area DK2) from Energinet, from 2023, with no
  missing hours. They include the energy lost in the transmission grid.
- **Weather:** temperature and wind for Copenhagen from Open-Meteo, from February 2024. These are
  the values **forecast 48 hours before**, not the measured ones.
- **Known problems:** recent demand values are provisional and are revised later. The newest hour
  can be incomplete, so the cleaning step removes it.

## The method
*Summary of the [validation note](docs/VALIDATION.md).*

- **No information from the future:** each forecast uses only what was known at 10:00 the day
  before. Automated tests check this.
- **Validation:** a full year is replayed day by day, and the models are trained again each month.
  This year was used to compare the models and choose one.
- **Final test:** the model was fixed first, then scored once on the last 99 days. The advantage
  over the baseline is 46 MWh, with a 95% range of 33 to 58, so it is very unlikely to be luck.
- **Live forecast:** it follows the same steps as the test, and stops if any needed data is missing.

## Where it goes wrong
*Summary of the [error report](docs/ERROR_ANALYSIS.md), on the validation year unless stated.*

| Situation | Model error | Baseline error |
|---|---|---|
| Working days | 62 MWh | 101 MWh |
| Weekends | 72 MWh | 108 MWh |
| Holidays (10 days) | 78 MWh | 167 MWh |
| Days below 0 °C | 78 MWh | 179 MWh |
| Highest hour of the day | 90 MWh | 107 MWh |

- **Peaks are the weak point.** In the final test the highest hour of the day was forecast 92 MWh
  too low on average, so planning needs a margin.
- **Around midday from April to September** the forecast is too low. The cause is unknown.
- **The final test covers autumn only.** In validation, January and February were the hardest months.
- **A live forecast could be worse than the test,** because it starts from provisional demand values.
- **One weather point,** Copenhagen, stands for the whole region.

## Status and next steps
*Summary of the [project plan](docs/PLAN.md).*

- **Done:** data, baseline, model comparison, error analysis, final test, dashboard, and a forecast
  for tomorrow started by hand.
- **Next:** a daily automatic forecast, described below.
- **Idea, not tested:** forecast a high and a low value as well, to handle the peaks better.

### Next: a daily automatic forecast
*Planned, not built yet.* A scheduled GitHub Actions job will run every day, without manual work:

1. download the new demand and weather data, and check them;
2. forecast the next day and save the result before the actual demand is known;
3. compare earlier forecasts with the actual demand once it is published;
4. update the dashboard, and report a failure instead of showing an old forecast as new.

The final test replays the past. This job will measure the accuracy of real forecasts, day after day.

## Run it
Requires Python 3.11.

```bash
make setup     # create the environment
make app       # open the dashboard with the saved test results
make forecast  # download new data and forecast tomorrow, after 10:00 Danish time
make all       # rebuild everything: data, models, final test, notebooks
```

Energinet limits how often data can be requested, so the first download includes some waiting:
`make all` took about 15 minutes on a laptop with 8 GB of memory.
Recent demand values are still being revised, so a new run can give slightly different numbers.

## Data sources
- Demand: Energinet (www.energidataservice.dk), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
  cleaned.
- [Weather data by Open-Meteo.com](https://open-meteo.com/), ECMWF model, CC BY 4.0. The free API
  is for non-commercial use only.
