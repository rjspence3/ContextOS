#!/bin/bash
set -e

echo "--- 1. Linting (Ruff) ---"
ruff check .

echo "--- 2. Type Checking (MyPy) ---"
# Use explicit package bases to avoid duplicate module errors
mypy . --explicit-package-bases --ignore-missing-imports

echo "--- 3. Testing (Pytest) ---"
python -m pytest tests/
