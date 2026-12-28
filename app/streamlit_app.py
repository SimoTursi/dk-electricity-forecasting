"""Dashboard: tomorrow's electricity demand in Eastern Denmark, and how far to trust it.

Run with: make app
"""

import pandas as pd
import streamlit as st
from charts import day_chart, error_chart, live_chart, next_day_chart
from summary import (
    TIMEZONE,
    describe_day,
    describe_live,
    describe_next_day,
    load_hours,
    load_live,
    load_next_day,
    summarise_days,
)

st.set_page_config(page_title="Electricity demand in Eastern Denmark", layout="wide")
# Only the forecast has a tinted background: it is the reason to open the page
st.html("<style>.st-key-tomorrow {background: #eef3f5;}</style>")
TEXT_AND_CHART = [1, 2.4]


@st.cache_data
def load():
    hours = load_hours()
    return hours, summarise_days(hours)


def open_clicked_day() -> None:
    """Show the day whose bar was clicked."""
    picked = st.session_state["errors"]["selection"].get("pick", [])
    if picked:
        clicked = picked[0]["day"]
        st.session_state["day"] = next(day for day in days.index if str(day) == clicked)


hours, days = load()
# Small files that change every day: read at every run, without a cache
live = load_live()
next_day = load_next_day(live[0] if live else None)
first_day, last_day = days.index[0], days.index[-1]
st.session_state.setdefault("day", last_day)

values = hours[["actual", "forecast", "baseline"]].stack()
usual_error = hours["model_error"].quantile(0.8)
if next_day:
    forecast = next_day[0]["forecast"]
    edges = [forecast - usual_error, forecast + usual_error, next_day[0]["baseline"]]
    values = pd.concat([values, *edges])
y_range = (values.min() // 100 * 100, values.max() // 100 * 100 + 100)

st.title("Electricity demand in Eastern Denmark")

with st.container(border=True, key="tomorrow"):
    if next_day:
        next_hours, details = next_day
        today = pd.Timestamp.now(tz=TIMEZONE).date()
        text = describe_next_day(next_hours, details, today)
        words, chart = st.columns(TEXT_AND_CHART, gap="large")
        with words:
            st.header(text["title"])
            st.subheader(text["total"])
            st.write(text["peak"])
            st.write(
                f"The shaded range is {usual_error:.0f} MWh either side. In the test, "
                "8 hours out of 10 were this close."
            )
            if details["unusual_data"]:
                st.warning(text["warning"], title="Treat this forecast with care")
            st.caption(text["created"])
        with chart:
            st.altair_chart(
                next_day_chart(next_hours, y_range, usual_error),
                theme=None,
                width="stretch",
                alt=f"{text['title']}. {text['total']} {text['peak']}",
            )
    else:
        st.header("Tomorrow")
        st.write(
            "There is no forecast yet. Run `make forecast`, then reload this page."
        )

if live:
    forecasts, scores = live
    text = describe_live(forecasts, scores)
    with st.container(border=True, key="live"):
        words, chart = st.columns(TEXT_AND_CHART, gap="large")
        with words:
            st.header("Daily forecasts so far")
            st.subheader(text["headline"])
            st.write(text["detail"])
        with chart:
            st.write(
                "A new forecast is saved every day, before the actual demand is known, "
                f"and never changed. The first one was for {text['since']}."
            )
            if len(scores):
                st.altair_chart(
                    live_chart(scores),
                    theme=None,
                    width="stretch",
                    alt=f"Error of each daily forecast. {text['headline']}",
                )
                st.caption(
                    "Bars: forecast. Pale bars: demand is still provisional. "
                    "Grey marks: same day of the week before."
                )

model_error = hours["model_error"].mean()
baseline_error = hours["baseline_error"].mean()
share = model_error / hours["actual"].mean()
better = (days["model_error"] < days["baseline_error"]).mean()

with st.container(border=True, key="track_record"):
    words, chart = st.columns(TEXT_AND_CHART, gap="large")
    with words:
        st.header("How close does it get?")
        st.write(
            f"Here are {len(days)} past days that were kept aside to test the model. Each "
            "was forecast using only what was known at 10:00 the day before."
        )
        st.date_input(
            "Test day",
            key="day",
            min_value=first_day,
            max_value=last_day,
            format="DD/MM/YYYY",
        )
        day = hours[hours["date"] == st.session_state["day"]]
        text = describe_day(day)
        st.subheader(text["headline"])
        st.write(text["total"])
        st.write(text["peak"])
    with chart:
        st.altair_chart(
            day_chart(day, y_range),
            theme=None,
            width="stretch",
            alt=f"{text['headline']} {text['peak']}",
        )
        st.caption("The yellow area is the error.")
        with st.expander("See the hourly values"):
            st.dataframe(
                day[["clock", "actual", "forecast", "baseline"]].rename(
                    columns={
                        "clock": "Danish time",
                        "actual": "Actual, MWh",
                        "forecast": "Forecast, MWh",
                        "baseline": "Week before, MWh",
                    }
                ),
                hide_index=True,
                alt=f"Hourly values. {text['headline']}",
            )

with st.container(border=True, key="all_days"):
    words, chart = st.columns(TEXT_AND_CHART, gap="large")
    with words:
        st.header(f"All {len(days)} test days")
        st.subheader(f"Off by {model_error:.1f} MWh an hour, {share:.1%} of demand.")
        st.write(
            f"Copying the week before was off by {baseline_error:.1f}. The forecast did "
            f"better on {better:.0%} of the days."
        )
        st.write("Click a bar to open that day above.")
    with chart:
        st.altair_chart(
            error_chart(days, str(st.session_state["day"])),
            theme=None,
            width="stretch",
            key="errors",
            on_select=open_clicked_day,
            selection_mode="pick",
            alt=f"The forecast beat the week before on {better:.0%} of the test days.",
        )
        st.caption("Bars: forecast. Grey marks: same day of the week before.")

daily_peak = hours.groupby("date")[["forecast", "actual"]].max()
peak_gap = (daily_peak["forecast"] - daily_peak["actual"]).mean()

limits, method = st.columns(2, border=True)
with limits:
    st.header("Before you rely on it")
    st.markdown(
        f"""
- **Peaks come out too low.** The highest hour of the day is underestimated by
  {abs(peak_gap):.0f} MWh on average, so capacity planning needs a margin.
- **The test covers autumn only.** In earlier checks, January and February were the
  hardest months.
- **Live forecasts could be worse than the test.** They start from provisional demand
  data, while the test used revised values.
"""
    )
with method:
    st.header("How it works")
    st.write(
        "A LightGBM model learns from past demand, the Danish calendar, and temperature "
        "and wind forecasts issued 48 hours ahead. It was chosen over SARIMA and Prophet "
        "on a separate year of data, then fixed before the test."
    )
    st.caption(
        "Demand: Energinet (www.energidataservice.dk), CC BY 4.0, cleaned. "
        "[Weather data by Open-Meteo.com](https://open-meteo.com/), ECMWF model, "
        "CC BY 4.0."
    )
