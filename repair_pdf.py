#!/usr/bin/env python3
"""Repair the missing Unicode map in PDFs exported by macOS Preview.

The sample PDFs in this workspace contain real vector text, but their embedded
Identity-H fonts have empty ToUnicode CMaps.  The glyph codes use a consistent
Quartz mapping: printable characters are encoded as Unicode codepoint - 29 and
the bullet glyph is CID 98.  This script restores that mapping without
rasterizing or rewriting the page content, so tables and typography remain
unchanged.

This is intentionally conservative: an existing non-empty ToUnicode map is
left alone, and the automatic profile only activates when the page content
looks like the known Quartz offset encoding.
"""

from __future__ import annotations

import argparse
import io
import re
import sys
import tempfile
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject


HEX_STRING_RE = re.compile(rb"<([0-9A-Fa-f\s]+)>")
TOP_CLIP_RE = re.compile(rb"28 48 556 668 re W n")
HEADER_CLIP_RE = re.compile(
    rb"28 764 m 584\.7869 764 l 584\.7869 715\.1037 l 28 715\.1037 l h W n"
)


def extract_cids(reader: PdfReader) -> set[int]:
    """Collect two-byte character codes from page content streams."""

    cids: set[int] = set()
    for page in reader.pages:
        contents = page.get_contents()
        if contents is None:
            continue
        data = contents.get_data()
        for match in HEX_STRING_RE.finditer(data):
            raw = re.sub(rb"\s+", b"", match.group(1))
            if len(raw) % 4:
                continue
            for index in range(0, len(raw), 4):
                cids.add(int(raw[index : index + 4], 16))
    return cids


def quartz_mapping(cids: set[int]) -> dict[int, str]:
    """Return the mapping used by the supplied Preview-generated samples."""

    mapping: dict[int, str] = {}
    for cid in sorted(cids):
        if 3 <= cid <= 97:
            mapping[cid] = chr(cid + 29)
        elif cid == 98:
            mapping[cid] = "\u2022"
    return mapping


def looks_like_quartz_offset(cids: set[int]) -> bool:
    """Avoid applying the sample-specific repair to unrelated PDFs."""

    printable = {cid for cid in cids if 3 <= cid <= 98}
    if any(cid > 98 for cid in cids):
        return False
    if not printable:
        return False
    # The sample uses the shifted ASCII ranges for both uppercase and
    # lowercase letters, plus CID 3 for spaces.
    upper = sum(36 <= cid <= 61 for cid in printable)
    lower = sum(68 <= cid <= 93 for cid in printable)
    return 3 in printable and upper >= 3 and lower >= 5


def has_missing_type0_maps(reader: PdfReader) -> bool:
    """Whether any embedded Type0 font actually needs a Unicode repair."""

    for page in reader.pages:
        resources = page.get("/Resources")
        fonts = resources.get("/Font") if resources else None
        if not fonts:
            continue
        for font_ref in fonts.values():
            font = font_ref.get_object()
            if font.get("/Subtype") == "/Type0" and not stream_has_mappings(font):
                return True
    return False


def cmap_bytes(mapping: dict[int, str]) -> bytes:
    """Build a compact ToUnicode CMap stream."""

    entries = []
    for cid, character in sorted(mapping.items()):
        codepoint = ord(character)
        entries.append(f"<{cid:04X}> <{codepoint:04X}>")

    lines = [
        "/CIDInit /ProcSet findresource begin",
        "12 dict begin",
        "begincmap",
        "/CIDSystemInfo <<",
        "  /Registry (Adobe)",
        "  /Ordering (UCS)",
        "  /Supplement 0",
        ">> def",
        "/CMapName /Adobe-Identity-UCS def",
        "/CMapType 2 def",
        "1 begincodespacerange",
        "<0000><FFFF>",
        "endcodespacerange",
        f"{len(entries)} beginbfchar",
        *entries,
        "endbfchar",
        "endcmap",
        "CMapName currentdict /CMap defineresource pop",
        "end",
        "end",
    ]
    return ("\n".join(lines) + "\n").encode("ascii")


def stream_has_mappings(font_obj) -> bool:
    """Whether a font's ToUnicode stream already contains character maps."""

    cmap = font_obj.get("/ToUnicode")
    if cmap is None:
        return False
    try:
        data = cmap.get_object().get_data().decode("latin1")
    except Exception:
        return False
    return "beginbfchar" in data or "beginbfrange" in data


def widen_preview_top_clip(data: bytes) -> tuple[bytes, int]:
    """Expose Preview's repeated header, which was clipped by the body clip."""

    data, first_count = TOP_CLIP_RE.subn(b"28 0 556 792 re W n", data, count=1)
    data, header_count = HEADER_CLIP_RE.subn(
        b"28 792 m 584.7869 792 l 584.7869 715.1037 l 28 715.1037 l h W n",
        data,
        count=1,
    )
    return data, first_count + header_count


def lower_preview_header(data: bytes) -> tuple[bytes, int]:
    """Move only the repeated Preview header safely below its clip boundary."""

    # These values are stable in the supplied Preview export. Moving the
    # header group down avoids clipped ascenders without moving table content.
    replacements = [
        (b"28 749.0157\ncm BT", b"28 739.0157\ncm BT"),
        (b"384.4698 732.454 cm /Im1 Do", b"384.4698 722.454 cm /Im1 Do"),
        (b"28 733.2427\ncm BT", b"28 723.2427\ncm BT"),
        (b"28 764 cm 0.5", b"28 754 cm 0.5"),
    ]
    count = 0
    for old, new in replacements:
        data, changed = data.replace(old, new, 1), data.count(old)
        count += changed
    return data, count


def repair(
    input_path: Path,
    output_path: Path,
    force: bool = False,
    fix_top_clip: bool = True,
) -> tuple[int, int, int]:
    reader = PdfReader(str(input_path))
    cids = extract_cids(reader)
    needs_font_repair = has_missing_type0_maps(reader)
    if needs_font_repair and not force and not looks_like_quartz_offset(cids):
        raise RuntimeError(
            "The PDF does not match the conservative Quartz-offset profile. "
            "Use --force only after reviewing the PDF's encoding."
        )

    mapping = quartz_mapping(cids) if needs_font_repair else {}
    if needs_font_repair and not mapping:
        raise RuntimeError("No repairable character codes were found.")

    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    repaired = 0
    skipped = 0
    clip_fixes = 0
    cmap_ref = None
    if mapping:
        cmap = DecodedStreamObject()
        cmap.set_data(cmap_bytes(mapping))
        cmap_ref = writer._add_object(cmap)

    for page in writer.pages:
        if fix_top_clip:
            contents = page.get_contents()
            if contents is not None:
                original_data = contents.get_data()
                fixed_data, count = widen_preview_top_clip(original_data)
                fixed_data, header_count = lower_preview_header(fixed_data)
                if count or header_count:
                    fixed_stream = DecodedStreamObject()
                    fixed_stream.set_data(fixed_data)
                    page[NameObject("/Contents")] = writer._add_object(fixed_stream)
                    clip_fixes += count + header_count

        resources = page.get("/Resources")
        fonts = resources.get("/Font") if resources else None
        if not fonts:
            continue
        for _, font_ref in fonts.items():
            font = font_ref.get_object()
            if font.get("/Subtype") != "/Type0":
                continue
            if stream_has_mappings(font) and not force:
                skipped += 1
                continue
            if cmap_ref is None:
                continue
            font[NameObject("/ToUnicode")] = cmap_ref
            repaired += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("wb") as stream:
        writer.write(stream)
    return repaired, skipped, clip_fixes


def _safe_overlay_text(value: str) -> str:
    """Keep common Latin text searchable with ReportLab's built-in font."""

    replacements = {
        "\u00a0": " ",
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2026": "...",
    }
    for source, target in replacements.items():
        value = value.replace(source, target)
    return value.encode("cp1252", "replace").decode("cp1252")


def rebuild_word_layer(
    input_path: Path,
    output_path: Path,
    dpi: int = 300,
) -> tuple[int, int]:
    """Create an image-backed PDF with one invisible text object per word.

    This is the compatibility path for Acrobat files whose native text is
    extractable but selected as one large block. The visible page is rendered
    to an image, then pdfplumber word boxes are placed as invisible Helvetica
    text over that image. Applying redactions in Acrobat therefore covers the
    visible pixels while the hidden word layer remains individually selectable.
    """

    try:
        import fitz
        import pdfplumber
        from reportlab.pdfgen import canvas
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfbase.pdfmetrics import stringWidth
    except ImportError as exc:
        raise RuntimeError(
            "Word-level Acrobat mode needs pdfplumber, PyMuPDF, and reportlab. "
            "Install requirements-app.txt and try again."
        ) from exc

    if dpi < 100 or dpi > 600:
        raise ValueError("dpi must be between 100 and 600")

    with tempfile.TemporaryDirectory(prefix="pdf-repair-") as temp_dir:
        native_path = Path(temp_dir) / "native-repaired.pdf"
        repair(input_path, native_path)

        with pdfplumber.open(str(native_path)) as text_doc, fitz.open(str(native_path)) as image_doc:
            if len(text_doc.pages) != len(image_doc):
                raise RuntimeError("PDF page count changed while preparing the word layer")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            first_page = text_doc.pages[0]
            pdf = canvas.Canvas(str(output_path), pagesize=(first_page.width, first_page.height))
            total_words = 0
            scale = dpi / 72.0

            for text_page, image_page in zip(text_doc.pages, image_doc):
                width, height = text_page.width, text_page.height
                pdf.setPageSize((width, height))
                pixmap = image_page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                pdf.drawImage(
                    ImageReader(io.BytesIO(pixmap.tobytes("png"))),
                    0,
                    0,
                    width=width,
                    height=height,
                    preserveAspectRatio=False,
                    mask="auto",
                )

                for word in text_page.extract_words(keep_blank_chars=False):
                    text = _safe_overlay_text(word.get("text", ""))
                    if not text.strip():
                        continue
                    x0 = float(word["x0"])
                    x1 = float(word["x1"])
                    word_height = max(4.0, float(word["bottom"]) - float(word["top"]))
                    baseline = height - float(word["bottom"]) + word_height * 0.12
                    font_size = word_height * 0.86
                    actual_width = stringWidth(text, "Helvetica", font_size)
                    text_object = pdf.beginText()
                    text_object.setTextOrigin(x0, baseline)
                    text_object.setFont("Helvetica", font_size)
                    if actual_width > 0:
                        text_object.setHorizScale(max(10.0, (x1 - x0) / actual_width * 100.0))
                    text_object.setTextRenderMode(3)
                    text_object.textOut(text)
                    pdf.drawText(text_object)
                    total_words += 1

                pdf.showPage()

            pdf.save()
            return total_words, len(text_doc.pages)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument(
        "output",
        type=Path,
        nargs="?",
        help="Optional output path; defaults to <input>_repaired.pdf beside the input.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Apply the Quartz mapping even when the conservative detector fails.",
    )
    parser.add_argument(
        "--no-top-clip-fix",
        action="store_true",
        help="Preserve the source's clipping rectangle, including its clipped header.",
    )
    parser.add_argument(
        "--word-layer",
        action="store_true",
        help="Rasterize pages and add one invisible selectable text object per word.",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="Raster resolution for --word-layer (default: 300).",
    )
    args = parser.parse_args()
    output_path = args.output or args.input.with_name(
        f"{args.input.stem}_repaired{args.input.suffix}"
    )

    try:
        if args.word_layer:
            words, pages = rebuild_word_layer(args.input, output_path, dpi=args.dpi)
            print(f"wrote {output_path}")
            print(f"built word-selectable layer: {words} words across {pages} pages")
            return 0
        repaired, skipped, clip_fixes = repair(
            args.input,
            output_path,
            force=args.force,
            fix_top_clip=not args.no_top_clip_fix,
        )
    except Exception as exc:
        print(f"repair failed: {exc}", file=sys.stderr)
        return 2

    check = PdfReader(str(output_path))
    preview = (check.pages[0].extract_text() or "").replace("\n", " ")
    print(f"wrote {output_path}")
    print(f"fonts repaired: {repaired}; existing maps kept: {skipped}")
    print(f"top clipping fixes: {clip_fixes}")
    if repaired == 0 and clip_fixes == 0:
        print("no changes were necessary: the PDF already has a usable text layer")
    print(f"text preview: {preview[:180]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
