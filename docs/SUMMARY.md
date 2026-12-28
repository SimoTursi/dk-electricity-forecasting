# How much electricity will Eastern Denmark need tomorrow?

*A one-page summary, with no technical knowledge needed.*

**Every morning, this project forecasts how much electricity Eastern Denmark will use in each hour of
the next day. In a test on 99 days, the forecast was wrong by 3.4% on average. A simple rule, "the
same as last week", was wrong by 5.9%.**

## Why it matters
Electricity has to be produced at the moment it is used. Energy companies therefore buy and sell it
one day ahead, before 12:00. If they expect too much or too little, the difference must be corrected
at the last minute. A better forecast leaves less to correct.

## What a typical day looks like
![Hourly electricity use on 11 October 2026: the forecast follows the actual use more closely than the same day one week before](images/typical_day.png)

*11 October 2026, the test day with the error closest to the average.*

## How it works
The computer learns from past electricity use, the calendar, and the weather forecast for
temperature and wind. It uses only what is known at 10:00 the day before, as a company would.

## What the test showed
- The average error was **42% smaller** than with the simple rule.
- The forecast was closer than the simple rule on **81 days out of 99**.

## What to be careful about
- **The busiest hour of the day is usually forecast too low**, by about 4% on average. Anyone planning
  for the peak should add a margin.
- **The test covers autumn only.** In earlier checks, January and February were the hardest months.
- **Real daily use could be less accurate than the test**, because the newest electricity figures are
  provisional and are corrected later.
- **The savings in money were not measured.**

## Where it stands
Since 28 December 2026 the forecasts are saved before the real figures are known, and will be compared
with them later. There is no accuracy result for these daily forecasts yet.

[Full project](../README.md)

*Electricity data: Energinet (www.energidataservice.dk), CC BY 4.0, cleaned.
[Weather data by Open-Meteo.com](https://open-meteo.com/), ECMWF model, CC BY 4.0.*
