"""Prophet forecaster: trend + yearly, weekly and daily rhythms + holidays."""

import logging

import pandas as pd
from prophet import Prophet

from src.validation import TIMEZONE

logging.getLogger("cmdstanpy").setLevel(logging.ERROR)  # hide training messages

LEVEL_WINDOW = 7 * 24  # hours used to correct the level
COLD_MONTHS = (10, 11, 12, 1, 2, 3)


def to_prophet_frame(hours: pd.DatetimeIndex) -> pd.DataFrame:
    """Convert UTC hours to the table Prophet needs, in Danish clock time."""
    clock = hours.tz_convert(TIMEZONE).tz_localize(None)
    frame = pd.DataFrame({"ds": clock})
    weekend = clock.dayofweek >= 5
    cold = clock.month.isin(COLD_MONTHS)
    # The daily rhythm differs between these four situations (see notebook 01)
    frame["working_cold"] = ~weekend & cold
    frame["working_warm"] = ~weekend & ~cold
    frame["weekend_cold"] = weekend & cold
    frame["weekend_warm"] = weekend & ~cold
    return frame


def new_model() -> Prophet:
    """Create an untrained model with one daily rhythm per situation."""
    model = Prophet(daily_seasonality=False, uncertainty_samples=0)
    model.add_country_holidays("DK")
    for name in ("working_cold", "working_warm", "weekend_cold", "weekend_warm"):
        model.add_seasonality(
            f"daily_{name}", period=1, fourier_order=6, condition_name=name
        )
    return model


class ProphetForecaster:
    """Trained again at the start of every month, with the level corrected daily.

    Prophet does not look at recent values between two trainings. To compare it fairly
    with the other models, each forecast is shifted by its average error over the
    last known week.
    """

    def __init__(self) -> None:
        self.trained_for: tuple[int, int] | None = None
        self.model: Prophet | None = None

    def _train(self, history: pd.Series) -> None:
        frame = to_prophet_frame(history.index)
        frame["y"] = history.to_numpy()  # Prophet skips missing values by itself
        self.model = new_model()
        self.model.fit(frame)

    def __call__(self, history: pd.Series, hours: pd.DatetimeIndex) -> pd.Series:
        first_hour = hours[0].tz_convert(TIMEZONE)
        month = (first_hour.year, first_hour.month)
        if month != self.trained_for:
            self._train(history)
            self.trained_for = month

        recent = history.iloc[-LEVEL_WINDOW:]
        all_hours = recent.index.append(hours)
        fitted = self.model.predict(to_prophet_frame(all_hours))["yhat"].to_numpy()
        fitted = pd.Series(fitted, index=all_hours)
        correction = (recent - fitted[recent.index]).mean()
        return fitted[hours] + correction
