"""Draw the charts of the README and the summary from the saved results.

This way they always match the numbers.

Run with: make figures (after `make evaluate`)
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to files, without opening a window

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

from src.evaluate import BASELINE, FORECAST_DIR, REPORT_DIR
from src.final_test import FINAL_MODEL
from src.validation import TIMEZONE
from src.weather import load_weather

IMAGE_DIR = Path("docs/images")
FONT_PATH = Path("app/static/SchibstedGrotesk.ttf")
INK, MUTED, GRID = "#16273b", "#5b6b7b", "#e1e8ec"
PETROL, GREY = "#007f91", "#a9b4be"
LABELS = {
    "seasonal_naive": "Same hour, week before (baseline)",
    "prophet": "Prophet",
    "lightgbm": "LightGBM",
    "sarima": "SARIMA",
    "lightgbm_temp": "LightGBM + temperature",
    "lightgbm_weather": "LightGBM + temperature and wind",
}


def set_style() -> None:
    """Use the same font and colours as the dashboard."""
    font_manager.fontManager.addfont(FONT_PATH)
    plt.rcParams.update(
        {
            "font.family": font_manager.FontProperties(fname=FONT_PATH).get_name(),
            "font.size": 12,
            "text.color": INK,
            "axes.labelcolor": MUTED,
            "axes.edgecolor": GRID,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "axes.titlesize": 16,
            "axes.titlelocation": "left",
            "axes.titlepad": 16,
            "axes.axisbelow": True,
            "grid.color": GRID,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "xtick.major.size": 0,
            "ytick.major.size": 0,
            "figure.dpi": 160,
            "figure.constrained_layout.use": True,
        }
    )


def model_comparison() -> plt.Figure:
    """Average error of every model on the validation year."""
    errors = pd.read_csv(REPORT_DIR / "validation_models.csv", index_col="model")
    errors = errors.loc[list(LABELS), "mae_mwh"].sort_values()
    fig, ax = plt.subplots(figsize=(9, 3.9))
    colors = [PETROL if name == FINAL_MODEL else GREY for name in errors.index]
    bars = ax.barh([LABELS[name] for name in errors.index], errors, color=colors)
    # The file has two decimals: round halves up, so 71.25 is shown as 71.3 as elsewhere
    labels = [f"{np.floor(error * 10 + 0.5) / 10:.1f}" for error in errors]
    ax.bar_label(bars, labels, padding=6, color=INK)
    ax.invert_yaxis()
    ax.tick_params(axis="y", labelcolor=INK)
    ax.xaxis.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.set_title("Adding weather forecasts gave the lowest error")
    fig.supxlabel("Average error in MWh, one year of validation", color=MUTED, size=11)
    return fig


def error_by_month() -> plt.Figure:
    """Error of the final model and the baseline in each validation month."""
    table = pd.read_csv(REPORT_DIR / "validation_mae_by_month.csv", index_col="month")
    position = np.arange(len(table))
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.bar(position - 0.2, table[BASELINE], 0.38, color=GREY, label="Baseline")
    ax.bar(position + 0.2, table[FINAL_MODEL], 0.38, color=PETROL, label="Final model")
    names = [pd.Period(month).strftime("%b") for month in table.index]
    names[0] += "\n2025"
    names[4] += "\n2026"
    ax.set_xticks(position, names)
    ax.grid(axis="y")
    ax.set_ylabel("Average error, MWh")
    ax.set_title("The gain is largest in the coldest months")
    ax.legend(frameon=False, ncols=2, loc="upper right")
    return fig


def daily_bias(name: str) -> pd.Series:
    """Average signed error of each Danish day: negative means too low."""
    path = FORECAST_DIR / f"validation_{name}.csv"
    results = pd.read_csv(path, index_col=0, parse_dates=True)
    error = results["forecast"] - results["actual"]
    return error.groupby(results.index.tz_convert(TIMEZONE).date).mean()


def wind_effect() -> plt.Figure:
    """Signed error by forecast wind, before and after wind became an input."""
    before, after = daily_bias("lightgbm_temp"), daily_bias("lightgbm_weather")
    wind = load_weather()["wind"]
    wind = (
        wind.groupby(wind.index.tz_convert(TIMEZONE).date).mean().reindex(after.index)
    )
    groups = pd.qcut(wind, 4, labels=["Calmest days", "Calm", "Windy", "Windiest days"])
    table = pd.DataFrame({"before": before, "after": after})
    table = table.groupby(groups, observed=True).mean()

    position = np.arange(len(table))
    fig, ax = plt.subplots(figsize=(9, 4))
    for shift, column, color, label in (
        (-0.2, "before", GREY, "Temperature only"),
        (0.2, "after", PETROL, "Temperature and wind"),
    ):
        bars = ax.bar(position + shift, table[column], 0.38, color=color, label=label)
        ax.bar_label(bars, fmt="%+.0f", padding=4, color=INK)
    ax.axhline(0, color=MUTED, linewidth=1)
    ax.margins(y=0.15)
    ax.set_xticks(position, table.index)
    ax.yaxis.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.set_title("With wind as an input, windy days are no longer underestimated")
    ax.legend(frameon=False, loc="lower left")
    fig.supxlabel(
        "Average error in MWh, validation year. Below zero: the forecast was too low",
        color=MUTED,
        size=11,
    )
    return fig


def typical_day() -> plt.Figure:
    """Forecast and actual demand on the test day with the error closest to the average."""
    hours = pd.read_csv(REPORT_DIR / "final_test_hourly.csv", parse_dates=["time_utc"])
    clock = hours["time_utc"].dt.tz_convert(TIMEZONE)
    error = (hours["forecast"] - hours["actual"]).abs()
    by_day = error.groupby(clock.dt.date).mean()
    chosen = (by_day - error.mean()).abs().idxmin()
    day = hours[clock.dt.date == chosen].reset_index(drop=True)

    fig, ax = plt.subplots(figsize=(9, 4.2))
    for column, label, style in (
        ("baseline", "Same day, one week before", {"color": GREY, "linestyle": "--"}),
        ("actual", "Actual use", {"color": INK}),
        ("forecast", "Forecast", {"color": PETROL}),
    ):
        ax.plot(day.index, day[column], label=label, linewidth=2.5, **style)
    ax.set_xticks(range(0, 24, 3), [f"{hour:02d}:00" for hour in range(0, 24, 3)])
    ax.grid(axis="y")
    ax.yaxis.set_major_formatter("{x:,.0f}")
    ax.set_ylabel("MWh in each hour")
    ax.set_title(f"Electricity use in Eastern Denmark, {chosen.day} {chosen:%B %Y}")
    ax.legend(frameon=False, loc="upper left")
    return fig


def main() -> None:
    set_style()
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    for draw in (model_comparison, error_by_month, wind_effect, typical_day):
        path = IMAGE_DIR / f"{draw.__name__}.png"
        draw().savefig(path)
        print(f"Saved {path}")


if __name__ == "__main__":
    main()
