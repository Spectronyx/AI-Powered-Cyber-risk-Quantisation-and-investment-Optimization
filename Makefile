.PHONY: install run test lint seed demo clean

VENV_BIN = .venv/bin
PYTHON = $(VENV_BIN)/python
UVICORN = $(VENV_BIN)/uvicorn
PYTEST = $(VENV_BIN)/pytest
RUFF = $(VENV_BIN)/ruff
MYPY = $(VENV_BIN)/mypy

install:
	uv pip install -e ".[dev]"

run:
	$(UVICORN) app.main:app --host 0.0.0.0 --port 8000 --reload

test:
	$(PYTEST) -q

lint:
	$(RUFF) check .
	$(MYPY) app

seed:
	$(PYTHON) scripts/seed_db.py

demo:
	$(PYTHON) scripts/demo.py

clean:
	rm -rf __pycache__ .pytest_cache .mypy_cache .ruff_cache *.db out/
	find . -type d -name "__pycache__" -exec rm -rf {} +
