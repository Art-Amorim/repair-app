#!/bin/sh
set -eu

PYTHON="${PYTHON:-python3}"

echo "Creating the macOS app environment..."
"$PYTHON" -m venv .venv

PYTHON_BIN=".venv/bin/python"
PYINSTALLER=".venv/bin/pyinstaller"

"$PYTHON_BIN" -m pip install --upgrade pip
"$PYTHON_BIN" -m pip install -r requirements-app.txt

echo "Building PDFRepair.app..."
"$PYINSTALLER" --noconfirm --clean --windowed \
  --name PDFRepair \
  --collect-all tkinterdnd2 \
  pdf_repair_app.py

echo "Finished: dist/PDFRepair.app"
