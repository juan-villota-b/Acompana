.PHONY: install models models-large build-llama run test smoke

PYTHON ?= .venv/bin/python

# Allow `VOSK_MODEL=/path make run|smoke` to reach the scripts.
export VOSK_MODEL

install:
	uv venv --python 3.11 .venv
	uv pip install --python .venv/bin/python -r requirements.txt

models:
	bash scripts/download_models.sh

models-large:
	ACOMPANA_VOSK_LARGE=1 bash scripts/download_models.sh

build-llama:
	bash scripts/build_llama.sh

run:
	bash scripts/run_mvp.sh

test:
	PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 $(PYTHON) -m pytest -q

smoke: test
	PYTHONPATH=. $(PYTHON) scripts/smoke_voice.py
