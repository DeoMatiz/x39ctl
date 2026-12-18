.PHONY: install test lint format type check build clean hardware-info

install:
	python -m pip install -e ".[hardware,dev]"

test:
	pytest

lint:
	ruff check .

format:
	ruff format .

type:
	mypy

check: lint format type test

build:
	python -m build

hardware-info:
	python -m x39ctl info

clean:
	rm -rf dist build .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
	find . -name __pycache__ -type d -prune -exec rm -rf {} +