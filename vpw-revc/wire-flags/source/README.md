# Rebuild the wire flags

[Download the finished sheets](../README.md) to print without installing anything.

The generator uses Python 3.11 or newer, the [bundled fonts](../../../THIRD-PARTY.md#wire-flags) and Poppler's `pdftoppm` on your PATH for PNG export. From the repository root, in a virtual environment, run

```sh
python -m pip install reportlab fonttools pdfplumber pillow
python vpw-revc/wire-flags/source/build.py
python vpw-revc/wire-flags/source/check.py vpw-revc/wire-flags/build
```

The default output is the ignored `vpw-revc/wire-flags/build/` directory. Use `--out` to select another directory. Run `check.py` without arguments to check the published copies. It measures the page boxes and cut grid, checks both faces and their pin assignments, and verifies the PNG sizes and resolution.

Review the rendered sheets at actual size before replacing any print files. Preserve the center gap around the wire and keep the two faces upright. The original 4 × 6 PDF predates the generator. Its 300 dpi rendering matches the generated sheet with Poppler 26.11.0, though the PDF metadata differs.

The layouts were built using Python 3.12, ReportLab 4.4.10 and fontTools 4.65.0. Checks used pdfplumber 0.11.9 and Pillow 13.0.0. These packages are only for the print files.
