"""Altair charts for the app."""

import altair as alt
import pandas as pd

INK, MUTED, GRID = "#16273b", "#5b6b7b", "#e1e8ec"
PETROL, GREY, YELLOW = "#007f91", "#8a98a5", "#ffd23f"
FONT = "Schibsted Grotesk"
NEXT_DAY_HEIGHT, DAY_HEIGHT, ERROR_HEIGHT = 460, 380, 220
COLORS = {"actual": INK, "forecast": PETROL, "baseline": GREY}
SERIES = {
    "actual": "Actual",
    "forecast": "Forecast",
    "baseline": "Baseline",
}


def style(chart: alt.LayerChart) -> alt.LayerChart:
    """Apply the look shared by the two charts."""
    return (
        chart.configure(font=FONT, background="transparent")
        .configure_view(stroke=None)
        .configure_axis(
            labelColor=MUTED,
            titleColor=MUTED,
            labelFontSize=13,
            titleFontSize=13,
            titleFontWeight="normal",
            gridColor=GRID,
            domain=False,
            ticks=False,
            labelPadding=8,
        )
        .configure_legend(labelColor=INK, labelFontSize=14, symbolStrokeWidth=3)
    )


def day_axes(
    day: pd.DataFrame, y_range: tuple[float, float]
) -> tuple[alt.X, alt.Scale, alt.Axis]:
    """Return the axes of a 24-hour chart. The y range is shared, so days compare."""
    order = day["clock"].tolist()
    x = alt.X(
        "clock:O",
        sort=order,
        scale=alt.Scale(type="point", padding=0.2),
        axis=alt.Axis(
            values=order[::3],
            labelAngle=0,
            labelOverlap=True,  # on a phone, skip the labels that do not fit
            title="Danish time",
        ),
    )
    scale = alt.Scale(domain=y_range, zero=False, nice=False)
    return x, scale, alt.Axis(title="MWh in each hour", tickCount=6, format=",.0f")


def series_lines(
    day: pd.DataFrame, columns: list[str], x: alt.X, scale: alt.Scale, axis: alt.Axis
) -> alt.Chart:
    """Draw one line per column, with a legend."""
    long = day.melt("clock", columns, "series", "mwh").replace({"series": SERIES})
    names = [SERIES[column] for column in columns]
    colors = [COLORS[column] for column in columns]
    dashes = [[4, 4] if column == "baseline" else [1, 0] for column in columns]
    return (
        alt.Chart(long)
        .mark_line(strokeWidth=2.5)
        .encode(
            x=x,
            y=alt.Y("mwh:Q", scale=scale, axis=axis),
            color=alt.Color(
                "series:N",
                scale=alt.Scale(domain=names, range=colors),
                legend=alt.Legend(orient="top", title=None, symbolType="stroke"),
            ),
            strokeDash=alt.StrokeDash(
                "series:N", scale=alt.Scale(domain=names, range=dashes), legend=None
            ),
        )
    )


def hover_rule(day: pd.DataFrame, columns: list[str], x: alt.X) -> alt.Chart:
    """Show the values of the hour under the pointer."""
    hover = alt.selection_point(
        on="pointerover", nearest=True, encodings=["x"], empty=False, clear="pointerout"
    )
    values = [
        alt.Tooltip(f"{column}:Q", title=SERIES[column], format=",.0f")
        for column in columns
    ]
    return (
        alt.Chart(day)
        .mark_rule(color=MUTED)
        .encode(
            x=x,
            opacity=alt.condition(hover, alt.value(0.6), alt.value(0)),
            tooltip=[alt.Tooltip("clock:O", title="Hour"), *values],
        )
        .add_params(hover)
    )


def next_day_chart(
    day: pd.DataFrame, y_range: tuple[float, float], usual_error: float
) -> alt.LayerChart:
    """Draw a forecast with a band as wide as the usual error."""
    x, scale, axis = day_axes(day, y_range)
    columns = ["forecast", "baseline"]
    band = (
        alt.Chart(
            day.assign(
                low=day["forecast"] - usual_error, high=day["forecast"] + usual_error
            )
        )
        .mark_area(color=PETROL, opacity=0.16)
        .encode(x=x, y=alt.Y("low:Q", scale=scale, axis=axis), y2="high:Q")
    )
    lines = series_lines(day, columns, x, scale, axis)
    layers = alt.layer(band, lines, hover_rule(day, columns, x))
    return style(layers.properties(height=NEXT_DAY_HEIGHT))


def day_chart(day: pd.DataFrame, y_range: tuple[float, float]) -> alt.LayerChart:
    """Draw a past day, with the gap between forecast and actual filled in yellow."""
    x, scale, axis = day_axes(day, y_range)
    gap = (
        alt.Chart(day)
        .mark_area(color=YELLOW, opacity=0.75)
        .encode(x=x, y=alt.Y("actual:Q", scale=scale, axis=axis), y2="forecast:Q")
    )
    lines = series_lines(day, list(SERIES), x, scale, axis)
    layers = alt.layer(gap, lines, hover_rule(day, list(SERIES), x))
    return style(layers.properties(height=DAY_HEIGHT))


def error_chart(days: pd.DataFrame, chosen: str) -> alt.LayerChart:
    """Draw the average error of every day. A click on a bar selects that day."""
    table = days.reset_index()
    table["day"] = table["date"].astype(str)
    table["label"] = pd.to_datetime(table["date"]).dt.strftime("%a %d %B %Y")
    first_of_month = table.loc[table["day"].str.endswith("-01"), "day"].tolist()
    x = alt.X(
        "day:O",
        scale=alt.Scale(paddingInner=0.25),
        axis=alt.Axis(
            values=first_of_month,
            title=None,
            labelAngle=0,
            labelAlign="left",
            labelExpr="timeFormat(toDate(datum.value + 'T12:00'), '%B')",
        ),
    )
    y = alt.Y("model_error:Q", title="Average error, MWh", axis=alt.Axis(tickCount=4))
    tooltip = [
        alt.Tooltip("label:N", title="Day"),
        alt.Tooltip("model_error:Q", title="Forecast error", format=".0f"),
        alt.Tooltip("baseline_error:Q", title="Baseline error", format=".0f"),
    ]
    pick = alt.selection_point(name="pick", fields=["day"], on="click", empty=False)
    bars = (
        alt.Chart(table)
        .mark_bar()
        .encode(
            x=x,
            y=y,
            tooltip=tooltip,
            color=alt.condition(
                alt.datum.day == chosen, alt.value(INK), alt.value(PETROL)
            ),
        )
    )
    ticks = (
        alt.Chart(table)
        .mark_tick(color=GREY, thickness=2)
        .encode(x=x, y="baseline_error:Q", tooltip=tooltip)
    )
    # Bars are thin: an invisible full-height column makes each day easy to click
    columns = (
        alt.Chart(table)
        .mark_bar(opacity=0, cursor="pointer", width=alt.RelativeBandSize(1.34))
        .encode(x=x, y=alt.value(0), y2=alt.value(ERROR_HEIGHT), tooltip=tooltip)
        .add_params(pick)
    )
    return style(alt.layer(bars, ticks, columns).properties(height=ERROR_HEIGHT))


def live_chart(
    scores: pd.DataFrame, replayed: pd.DataFrame, first_live: pd.Timestamp
) -> alt.LayerChart:
    """Draw the error of each day: replayed days in grey, live days in colour.

    Live days are pale while the actual demand is provisional.
    """
    table = replayed.assign(kind="Replayed later, not live")
    if len(scores):
        live = scores.assign(kind="Live, saved in advance")
        table = pd.concat([table, live])
    table["label"] = table["day"].dt.strftime("%-d %b %y")
    table["full"] = table["day"].dt.strftime("%a %-d %B %Y")
    # Leave room for the first live days
    last = max(table["day"].max(), first_live + pd.Timedelta(days=6))
    labels = pd.date_range(table["day"].min(), last).strftime("%-d %b %y").tolist()
    x = alt.X(
        "label:O",
        scale=alt.Scale(domain=labels, paddingInner=0.25),
        axis=alt.Axis(
            title=None,
            labelAngle=0,
            labelOverlap=True,
            labelExpr="slice(datum.label, 0, -3)",  # hide the year
        ),
    )
    tooltip = [
        alt.Tooltip("full:N", title="Day"),
        alt.Tooltip("kind:N", title="Forecast"),
        alt.Tooltip("model_error:Q", title="Forecast error", format=".0f"),
        alt.Tooltip("baseline_error:Q", title="Baseline error", format=".0f"),
        alt.Tooltip("status:N", title="Actual demand"),
    ]
    color = alt.condition(
        alt.datum.kind == "Live, saved in advance", alt.value(PETROL), alt.value(GREY)
    )
    bars = (
        alt.Chart(table)
        .mark_bar()
        .encode(
            x=x,
            y=alt.Y("model_error:Q", title="Average error, MWh"),
            fill=color,
            stroke=color,
            fillOpacity=alt.condition(
                alt.datum.status == "revised", alt.value(1), alt.value(0.25)
            ),
            tooltip=tooltip,
        )
    )
    ticks = (
        alt.Chart(table)
        .mark_tick(color=MUTED, thickness=2)
        .encode(x=x, y="baseline_error:Q", tooltip=tooltip)
    )
    start = alt.Chart(pd.DataFrame({"label": [f"{first_live:%-d %b %y}"]}))
    edge = alt.X("label:O", scale=alt.Scale(domain=labels), bandPosition=0)
    line = start.mark_rule(color=INK, xOffset=-3).encode(x=edge)
    note = start.mark_text(
        text="Live", align="left", dx=4, color=INK, font=FONT, fontSize=13
    ).encode(x=edge, y=alt.value(6))
    layers = alt.layer(bars, ticks, line, note)
    return style(layers.properties(height=ERROR_HEIGHT))
