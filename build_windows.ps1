$ErrorActionPreference = "Stop"

Write-Host "Creating the Windows app environment..."
py -3 -m venv .venv

$python = ".\.venv\Scripts\python.exe"
$pyinstaller = ".\.venv\Scripts\pyinstaller.exe"

& $python -m pip install --upgrade pip
& $python -m pip install -r requirements-app.txt

Write-Host "Building PDFRepair.exe..."
& $pyinstaller --noconfirm --clean --onefile --windowed `
  --name PDFRepair `
  --collect-all tkinterdnd2 `
  pdf_repair_app.py

Write-Host "Finished: dist\PDFRepair.exe"
