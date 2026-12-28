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
    describe_replayed,
    describe_results,
    load_compared_hours,
    load_hours,
    load_live,
    load_next_day,
    load_replayed,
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

live_tab, test_tab, guide_tab = st.tabs(
    [
        ":material/sensors: Live",
        ":material/fact_check: Why trust it: test results",
        ":material/menu_book: How it works and limits",
    ]
)

live_tab.write(
    "Real forecasts, made before the actual demand is known. A new one is added every "
    "day. The only exception is the grey bars in section 2."
)
with live_tab, st.container(border=True, key="tomorrow"):
    if next_day:
        next_hours, details = next_day
        today = pd.Timestamp.now(tz=TIMEZONE).date()
        text = describe_next_day(next_hours, details, today)
        words, chart = st.columns(TEXT_AND_CHART, gap="large")
        with words:
            if next_hours["date"].iloc[0] >= today:
                st.badge("Live", icon=":material/sensors:", color="primary")
            else:
                st.badge("Out of date", icon=":material/history:", color="gray")
            st.header(f"1. {text['title']}")
            st.subheader(text["total"])
            st.write(text["peak"])
            st.write(
                f"The shaded range is {usual_error:.0f} MWh either side. In the test, "
                "8 hours out of 10 were this close."
            )
            st.write(
                "The baseline is a simple rule to beat: the same hour, one week before."
            )
        with chart:
            st.altair_chart(
                next_day_chart(next_hours, y_range, usual_error),
                theme=None,
                width="stretch",
                alt=f"{text['title']}. {text['total']} {text['peak']}",
            )
        st.caption(text["created"])
    else:
        st.header("1. Tomorrow")
        st.write(
            "There is no forecast yet. Run `make forecast`, then reload this page."
        )

if live:
    forecasts, scores = live
    text = describe_live(forecasts, scores)
    replayed = load_replayed()
    replay_text = describe_replayed(replayed)
    with live_tab, st.container(border=True, key="live"):
        words, chart = st.columns(TEXT_AND_CHART, gap="large")
        with words:
            st.badge("Live", icon=":material/sensors:", color="primary")
            st.header("2. Daily forecasts so far")
            st.subheader(text["headline"])
            st.write(text["detail"])
            st.caption(replay_text)
            with st.container(height="stretch", vertical_alignment="bottom"):
                # On a narrow window the two numbers go one below the other
                grid = st.grid(2, min_column_width=140)
                for label, status in (
                    ("Provisional results", "provisional"),
                    ("Final results", "revised"),
                ):
                    result = describe_results(scores, replayed, status)
                    with grid.cell():
                        st.metric(label, result["value"])
                        st.caption(result["note"])
        with chart:
            st.write(
                "A new live forecast is saved every day, before the actual demand is known, "
                f"and never changed. The first one was for {text['since']}."
            )
            view = st.segmented_control(
                "Chart",
                ["Error of each day", "Demand on one day"],
                default="Error of each day",
                required=True,
                key="live_view",
            )
            if view == "Error of each day":
                st.altair_chart(
                    live_chart(scores, replayed, pd.Timestamp(forecasts["day"].min())),
                    theme=None,
                    width="stretch",
                    alt=f"Error of each day. Live: {text['headline']} {replay_text}",
                )
                st.caption(
                    "Bars: forecast, pale while the demand is provisional. "
                    "Short marks: baseline."
                )
            else:
                compared = load_compared_hours(forecasts, scores)
                is_live = compared.groupby("date")["live"].first()
                chosen = st.selectbox(
                    "Day",
                    is_live.index[::-1],
                    format_func=lambda day: (
                        f"{day:%A} {day.day} {day:%B %Y}, "
                        + ("live" if is_live[day] else "replayed later")
                    ),
                    key="live_day",
                )
                one_day = compared[compared["date"] == chosen]
                day_text = describe_day(one_day)
                lines = compared[["actual", "forecast", "baseline"]].stack()
                live_range = (lines.min() // 100 * 100, lines.max() // 100 * 100 + 100)
                st.altair_chart(
                    day_chart(one_day, live_range),
                    theme=None,
                    width="stretch",
                    alt=f"{day_text['headline']} {day_text['peak']}",
                )
                st.caption(f"{day_text['headline']} The yellow area is the error.")

model_error = hours["model_error"].mean()
baseline_error = hours["baseline_error"].mean()
share = model_error / hours["actual"].mean()
better = (days["model_error"] < days["baseline_error"]).mean()

test_tab.write(
    "These are not live forecasts. They replay past days to check how good the model is, "
    "using only what was known at 10:00 the day before."
)
with test_tab, st.container(border=True, key="track_record"):
    words, chart = st.columns(TEXT_AND_CHART, gap="large")
    with words:
        st.header("3. How close does it get?")
        st.write(
            f"Choose one of {len(days)} past days. They were kept aside: the model was "
            "chosen without looking at them."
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
                        "baseline": "Baseline, MWh",
                    }
                ),
                hide_index=True,
                alt=f"Hourly values. {text['headline']}",
            )

with test_tab, st.container(border=True, key="all_days"):
    words, chart = st.columns(TEXT_AND_CHART, gap="large")
    with words:
        st.header(f"4. All {len(days)} test days")
        st.subheader(f"Off by {model_error:.1f} MWh an hour, {share:.1%} of demand.")
        st.write(
            f"The baseline was off by {baseline_error:.1f} MWh, "
            f"{baseline_error / hours['actual'].mean():.1%}. The forecast did "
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
            alt=f"The forecast beat the baseline on {better:.0%} of the test days.",
        )
        st.caption("Bars: forecast. Grey marks: baseline.")

daily_peak = hours.groupby("date")[["forecast", "actual"]].max()
peak_gap = (daily_peak["forecast"] - daily_peak["actual"]).mean()

with guide_tab, st.container(border=True, key="guide"):
    st.header("5. How to read this page")
    st.markdown(
        f"""
| Kind of forecast | When it was made | Where you see it |
|---|---|---|
| **Live** | Before the day starts. It is saved and never changed | Sections 1 and 2 |
| **Replayed** | Later, for the days just before the live ones | Grey bars in section 2 |
| **Test** | Later, for {len(days)} days kept aside to judge the model | Sections 3 and 4 |

Replayed and test forecasts use only what was known at 10:00 the day before, like the live
ones.

- **Provisional and final results.** Energinet first publishes provisional demand, then
  corrects it after about three weeks. Only final results are reliable.
- **Baseline.** A simple rule to beat: the same hour, one week before. If the forecast is
  not closer than the baseline, the model is not useful.
- **Error.** The average distance between forecast and actual demand in each hour, in MWh
  and as a share of demand. Lower is better.

**To use it:** read tomorrow's total and busiest hour in section 1, then check in
sections 2 to 4 how far off the forecast usually is.
"""
    )

method, limits = guide_tab.columns(2, border=True)
with limits:
    st.header("7. Before you rely on it")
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
    st.header("6. How it works")
    st.write(
        "A LightGBM model learns from past demand, the Danish calendar, and temperature "
        "and wind forecasts issued 48 hours ahead. It was chosen over SARIMA and Prophet "
        "on a separate year of data, then fixed before the test."
    )
    st.write(
        "[See the code and the full method on GitHub]"
        "(https://github.com/SimoTursi/dk-electricity-forecasting)"
    )
    st.caption(
        "Demand: Energinet (www.energidataservice.dk), CC BY 4.0, cleaned. "
        "[Weather data by Open-Meteo.com](https://open-meteo.com/), ECMWF model, "
        "CC BY 4.0."
    )
