#!/usr/bin/env bash
# Regenerate everything in results/ and data/processed/. Run from the project root:
#   bash scripts/collect_results.sh            (PY defaults to "python")
set -u
PY=${PY:-python}
RUFF=${RUFF:-ruff}
mkdir -p results

{
  echo "\$ python -m pytest -v"
  echo "# $($PY -c 'import pandas, platform; print(f"pandas {pandas.__version__}, Python {platform.python_version()}, {platform.system()} {platform.machine()}")')"
  $PY -m pytest -v -p no:cacheprovider 2>&1
} > results/test_results.txt

{
  echo "\$ python -m pytest --cov"
  $PY -m pytest -q -p no:cacheprovider --cov --cov-report=term-missing 2>&1 | sed -n '/coverage:/,$p'
} > results/coverage.txt

{
  echo "\$ ruff check src tests study"
  $RUFF check --no-cache src tests study 2>&1
  echo "\$ ruff format --check src tests study"
  $RUFF format --no-cache --check src tests study 2>&1
} > results/ruff.txt

rm -rf data/processed
{
  echo "\$ sha256sum data/raw/tickets_raw.csv   # before"
  sha256sum data/raw/tickets_raw.csv
  echo "\$ python -m ticket_wrangling"
  $PY -m ticket_wrangling 2>&1; echo "exit code: $?"
  echo "\$ sha256sum data/raw/tickets_raw.csv   # after"
  sha256sum data/raw/tickets_raw.csv
  echo
  echo "\$ python -m ticket_wrangling --output-dir data/raw/processed   # must be refused"
  $PY -m ticket_wrangling --output-dir data/raw/processed 2>&1; echo "exit code: $?"
} > results/pipeline_run.log

$PY study/pandas_study.py > results/study_output.txt 2>&1

# Optional: prove the lowest supported pandas still works (PY_MIN=/path/to/python).
if [ -n "${PY_MIN:-}" ]; then
  {
    echo "\$ python -m pytest -q   # minimum supported pandas"
    echo "# $($PY_MIN -c 'import pandas, platform; print(f"pandas {pandas.__version__}, Python {platform.python_version()}")')"
    PYTHONPATH=src $PY_MIN -m pytest -q -p no:cacheprovider 2>&1 | tail -3
  } > results/test_results_min_pandas.txt
fi
tail -1 results/test_results.txt
