.PHONY: setup download lint format test

PYTHON := .venv/bin/python

# Create the virtual environment and install the pinned libraries
setup:
	python3.11 -m venv .venv
	$(PYTHON) -m pip install -r requirements.txt

# Download the raw data (slow the first time: the API limits requests)
download:
	$(PYTHON) -m src.download

# Check code style without changing files
lint:
	$(PYTHON) -m ruff check .

# Format the code
format:
	$(PYTHON) -m ruff format .

test:
	$(PYTHON) -m pytest
