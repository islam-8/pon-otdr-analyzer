PY ?= python3
export PYTHONPATH := src

.PHONY: all test dataset demo benchmark clean

all: dataset demo benchmark test

test:
	$(PY) -m unittest discover -s tests -t . -v

dataset:
	$(PY) scripts/generate_dataset.py

demo:
	$(PY) -m ponotdr demo --out results

benchmark:
	$(PY) scripts/benchmark.py --n 400 --seed 2026 --out results/benchmark.json --plot results/benchmark.png

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf build dist *.egg-info .pytest_cache
