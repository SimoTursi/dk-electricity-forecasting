# Plan: next-day electricity consumption forecast, DK2

Time budget: about 10 to 15 hours per week. Steps 1 to 7 are the core project. Step 8 (automation) starts only when the model from steps 4 to 6 works and has been reviewed.

## Business question
A grid operator or energy company in Eastern Denmark needs the hourly consumption for tomorrow, to plan production, purchases and balancing. How much better is a statistical or ML forecast than the simple rule "same hour as last week"?

## Data
Energi Data Service (Energinet), open API, area DK2. Dataset: `GenerationProdTypeExchange`, target column `GrossCon`, hourly (verified in step 1, see `docs/DATA.md`). Optional extra inputs: temperature (check a free source and its licence) and Danish holidays. Everything stored as UTC.

## Metrics
MAE and MAPE against the seasonal naive baseline, on several walk-forward windows. Plain-language metric: average error in MWh and as a percentage of typical load. Also compare errors on peak hours and holidays.

## Steps (one deliverable each)
1. **Setup and decisions.** Repo, `.gitignore`, pinned `requirements.txt`, Makefile, provisional README. Check the licence and the exact dataset. Simone confirms the target (consumption, our recommendation). Deliverable: repo skeleton and a short data note.
2. **Download.** `src/download.py` fetches a limited history via the API into `data/raw/`, with retry and clear errors. Deliverable: script plus raw data (not in Git).
3. **Cleaning and EDA.** Load into DuckDB, handle gaps, duplicates and daylight saving, explore daily, weekly and yearly seasonality. Deliverable: EDA notebook and pytest tests on the cleaning.
4. **Baseline and validation setup.** Seasonal naive (same hour, previous week) and a walk-forward splitter, with a test that proves no future data is used. Deliverable: baseline MAE and MAPE table.
5. **Models.** SARIMA, Prophet, LightGBM (calendar features, lags of at least 48 h, see `docs/DATA.md`, optional temperature), all through the same validation. Deliverable: comparison table of the three models against the baseline, and a clear choice with reasons. If none beats the baseline, say so.
6. **Error analysis.** Where and why the chosen model fails (peaks, holidays, cold days, daylight saving). Deliverable: short error report and the plain-language metric.
7. **Streamlit app and write-up.** App with history, forecast and baseline comparison. README in English, one-page summary for non-technical readers, CV lines, LinkedIn post. Deliverable: working app and README.
8. **Daily pipeline (only after step 7 works).** GitHub Actions job every day: download the new data, run data checks, produce tomorrow's forecast, compare past forecasts with the actual values, update the app data. Decide at the start of this step where the small forecast log lives (for example a file in a separate data branch), keep secrets out of the repo, and make failures visible. Deliverable: scheduled workflow, a forecast-vs-actual page in the app, notes on limits.

## Main risks
- Licence or API terms: checked in step 1.
- Missing hours and daylight saving: handled in step 3, tested.
- A complex model that does not beat the baseline: we keep the simple method and say it.
- Limited memory (8 GB): short history, DuckDB, small experiments.
- Pipeline fragility (API changes, schedule failures): data checks and alerts in step 8.
