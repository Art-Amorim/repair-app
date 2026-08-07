# PDF redaction preparation tool

The supplied PDFs were exported by macOS Preview with real vector text but
empty `ToUnicode` maps. Acrobat can display the text, but cannot search or
select it correctly. `repair_pdf.py` restores the missing character map while
leaving the original page content, tables, lines, and embedded images intact.

The samples also contain a Preview clipping rectangle and header position that
cut off the top of the repeated header. The tool widens that known clip and
lowers only the header group by default. The page size stays Letter, and the
original PDF is never modified.

## Usage

```bash
python3 repair_pdf.py input.pdf repaired.pdf
```

The output path is optional. If omitted, the tool creates
`input_repaired.pdf` beside the input file:

```bash
python3 repair_pdf.py test2.pdf
```

For the sample files, this produces a repaired PDF with a complete header. To
preserve the source clipping behavior for comparison, add `--no-top-clip-fix`.

## macOS/Linux setup

From this folder, install the dependency into the same Python used to run the
script:

```bash
python3 -m pip install -r requirements.txt
python3 repair_pdf.py test2.pdf
```

If your Python installation does not allow global package installs, use a
virtual environment instead:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python repair_pdf.py test2.pdf
```

## Which version should someone use?

- **End user:** open `dist/PDFRepair.app` on macOS or `dist\PDFRepair.exe` on
  Windows. Python is not needed; it is bundled inside the packaged app.
- **Developer/source usage:** run `repair_pdf.py` or `pdf_repair_app.py` with
  Python installed and install the packages from the requirements files.
- **Building a new app:** Python is needed on the computer doing the build,
  but not on the computer that later runs the `.app` or `.exe`.

## GitHub downloads

GitHub Actions tests the source and builds packages for Windows, Intel macOS,
and Apple Silicon macOS. The build artifacts are available from the Actions
run. When a version tag such as `v0.1.0` is pushed, GitHub also creates a
release containing the downloadable app files.

The source-code page will still show the Python instructions and will not show
`dist/` or the generated `.zip` files. Those build outputs are intentionally
kept out of Git history. End users should use the repository's **Releases**
page, where they can download the packaged apps without installing Python.

End users can download the appropriate file from the repository's **Releases**
page:

- `PDFRepair-Windows.exe` for Windows;
- `PDFRepair-macOS-arm64.zip` for Apple Silicon Macs;
- `PDFRepair-macOS-intel.zip` for Intel Macs.

If a workflow fails during **Set up job** with messages such as “Internal
server error,” “Service unavailable,” or “Failed to resolve action download
info,” GitHub failed before the repository code ran. Rerun the workflow first;
those messages usually indicate a temporary hosted-service problem. Only
change the project or workflow after a rerun reaches an actual project step.

## Local desktop app

`pdf_repair_app.py` provides a small window for choosing or dropping a PDF. It
creates the repaired file beside the original and does not upload anything.
The app creates an image-backed PDF with one invisible selectable text object
per word. This is slightly larger than the original but is designed for
Acrobat's word-level selection and redaction workflow. Redactions are still
applied in Acrobat.

To run the GUI directly:

```bash
python3 -m pip install -r requirements-app.txt
python3 pdf_repair_app.py
```

This source-code command is for development/testing. It is not needed by the
person using the packaged app.

For command-line word-level output, use:

```bash
python3 repair_pdf.py input.pdf --word-layer
```

The optional `--dpi 200` or `--dpi 300` controls the visible page raster
quality. The default is 150 DPI, which keeps files substantially smaller
while remaining suitable for on-screen redaction.

## Build the Windows app

The final `.exe` must be built on Windows. Copy this folder to the Windows
computer, install Python from python.org, open PowerShell in this folder, and
run:

```powershell
.\build_windows.ps1
```

The finished app will be at `dist\PDFRepair.exe`. Send that file to your
girlfriend; she does not need Python or a terminal. Windows may show a first-
run security warning because the executable is not code-signed yet.

## Build the macOS app

The same GUI can be packaged as a macOS application. From Terminal, run this
inside the tool folder:

```bash
chmod +x build_mac.sh
./build_mac.sh
open dist/PDFRepair.app
```

The finished app is `dist/PDFRepair.app`. To email it, zip the app first so
macOS preserves the application bundle:

```bash
ditto -c -k --sequesterRsrc --keepParent \
  dist/PDFRepair.app dist/PDFRepair-macOS-arm64.zip
```

The recipient should unzip it, then right-click the app, choose **Open**, and
confirm once in the security dialog. This build targets Apple Silicon Macs;
an Intel Mac should build its own version with the same script.

The packaged app needs a Python build that includes Tkinter, the graphical
interface library used by this program. The GitHub build checks for Tkinter
before packaging the macOS app. If a downloaded app appears briefly and then
closes, launch its executable from Terminal to see the actual error:

```bash
/path/to/PDFRepair.app/Contents/MacOS/PDFRepair
```

## Windows setup

1. Download Python from [python.org/downloads/windows](https://www.python.org/downloads/windows/).
   Choose the current **Windows installer (64-bit)**.
2. In the installer, check **Add python.exe to PATH**, then choose **Install Now**.
3. Open PowerShell and verify Python:

   ```powershell
   py --version
   ```

4. Install the one required package:

   ```powershell
   py -m pip install --upgrade pip
   py -m pip install pypdf
   ```

5. Put `repair_pdf.py` in an easy-to-find folder, such as
   `C:\Users\YourName\Documents\pdf-redaction-tool`.
6. Run it in PowerShell. Use full paths if the PDF is in another folder:

   ```powershell
   py C:\Users\YourName\Documents\pdf-redaction-tool\repair_pdf.py `
     C:\Users\YourName\Downloads\input.pdf `
     C:\Users\YourName\Downloads\input_repaired.pdf
   ```

The second path is the new output file; the original remains unchanged. Open
the repaired file in Acrobat, test Search and highlighting, and then use
Acrobat's actual **Apply Redactions** and sanitization steps. A black rectangle
alone is not a secure redaction.

The repair is conservative and only activates for the encoding profile found
in the sample files. Keep the original PDF and review the repaired file in
Acrobat before applying redactions.

The next planned layer is an OCR/manual fallback for PDFs that do not contain a
repairable text layer. That fallback will use word boxes for suggested matches,
allow manual review of table cells, burn the final redactions into page pixels,
and optionally OCR only the visible result.
