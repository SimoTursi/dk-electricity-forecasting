.PHONY: all setup download clean-data evaluate final-test replay notebooks figures forecast daily live-log app lint format test

PYTHON := .venv/bin/python

# Run the whole project, after `make setup`
all: download clean-data evaluate final-test notebooks figures test

# Create the virtual environment and install the pinned libraries
setup:
	python3.11 -m venv .venv
	$(PYTHON) -m pip install -r requirements.txt

# Download the raw data (slow the first time: the API limits requests)
download:
	$(PYTHON) -m src.download
	$(PYTHON) -m src.weather

# Build the clean DuckDB table from the raw data
clean-data:
	$(PYTHON) -m src.clean

# Run the notebooks and save the results inside them (needs `make evaluate`)
notebooks:
	.venv/bin/jupyter-execute --inplace notebooks/01_eda.ipynb notebooks/02_models.ipynb \
		notebooks/03_error_analysis.ipynb

# Score the models on the validation period
evaluate:
	$(PYTHON) -m src.evaluate

# Score the final model on the final test period (the model must not change after this)
final-test:
	$(PYTHON) -m src.final_test

# Replay 9-27 December 2026, before the first live forecast. Run it again when Energinet
# has revised the demand of those days
replay: download clean-data
	$(PYTHON) -m src.replay

# Draw the README charts from the saved results
figures:
	$(PYTHON) -m src.figures

# Forecast tomorrow with fresh data. Run it after 10:00 Danish time
forecast: download clean-data
	$(PYTHON) -m src.forecast

# The daily job: add tomorrow's forecast to the log and score the earlier ones
daily: download clean-data
	$(PYTHON) -m src.daily

# Copy the forecasts saved by GitHub Actions into data/live, for the app
live-log:
	git fetch --quiet origin forecast-log
	mkdir -p data/live
	git archive origin/forecast-log | tar -x -C data/live

# Open the app in the browser. Without internet it uses the last copy of the log
app:
	-$(MAKE) live-log
	$(PYTHON) -m streamlit run app/streamlit_app.py --server.address localhost

# Check code style without changing files
lint:
	$(PYTHON) -m ruff check .

# Format the code
format:
	$(PYTHON) -m ruff format .

test:
	$(PYTHON) -m pytest
