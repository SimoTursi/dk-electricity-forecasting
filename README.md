# Next-day electricity consumption forecast for Eastern Denmark (DK2)

**Status: work in progress. No results yet.**

## Question
A grid operator or energy company needs tomorrow's hourly consumption to plan
production, purchases and balancing. How much better is a statistical or machine
learning forecast than the simple rule "same hour as last week"?

## Approach
SARIMA, Prophet and LightGBM are compared with a seasonal naive baseline, using
walk-forward validation: each model is trained on the past and tested on the days
that follow.

## Setup
Requires Python 3.11.

```bash
make setup
```

## Data
Source: Energinet (www.energidataservice.dk), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

[Weather data by Open-Meteo.com](https://open-meteo.com/) (ECMWF model), CC BY 4.0.

See the [data note](docs/DATA.md).
