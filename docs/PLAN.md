# Project plan

## Question
A grid operator or an energy company in Eastern Denmark needs tomorrow's hourly electricity demand
to plan production, purchases and balancing. How much better is a statistical or machine learning
forecast than the simple rule "same hour as last week"?

## Principles
- Build a simple version from start to end first, then improve it.
- Compare every model with the simple rule. If a model is not clearly better, keep the rule.
- Use only data that is available when the forecast is made.
- Choose the model on one period, then test it once on another.

## Steps

| Step | Result | Status |
|---|---|---|
| 1. Setup and choice of data | [Data note](DATA.md) | Done |
| 2. Download | [download.py](../src/download.py), [weather.py](../src/weather.py) | Done |
| 3. Cleaning and exploration | [clean.py](../src/clean.py), [notebook](../notebooks/01_eda.ipynb) | Done |
| 4. Baseline and validation | [Validation note](VALIDATION.md) | Done |
| 5. Model comparison | [Notebook](../notebooks/02_models.ipynb) | Done |
| 6. Error analysis and final test | [Error report](ERROR_ANALYSIS.md) | Done |
| 7. Dashboard and README | [App](../app/streamlit_app.py), [README](../README.md), [one-page summary](SUMMARY.md) | Done |
| 8. Daily automatic forecast | [Scheduled job](../.github/workflows/daily-forecast.yml), [daily.py](../src/daily.py), and a dashboard section comparing saved forecasts and actual demand | Running since 28 December 2026, live accuracy not available yet |

## How step 8 works
- The job downloads new data, checks it, and forecasts tomorrow every day without manual work.
- Each forecast is saved before the actual demand is known, so that the comparison is fair.
- If data is missing the run fails, and an old forecast is never shown as tomorrow's.
- Still to do: report the live accuracy when enough days have revised demand data.

## Risks

| Risk | How it is handled |
|---|---|
| Recent demand values are provisional and can be wrong | A check compares the last week with the year before, and unusual days are marked in the forecast log |
| A complex model is not better than the simple rule | Every model is scored against the baseline |
| Information from the future enters the model | The data is cut before the model sees it, and tests check this |
| Missing hours and clock changes | Times are stored in UTC, gaps stay visible, and tests cover both clock changes |
| GitHub starts a scheduled run late or skips it | Several attempts a day, and forecasts made after bids close at 12:00 are marked |
| The data services change or limit requests | Downloads retry, check the response, and stop with a clear message |
