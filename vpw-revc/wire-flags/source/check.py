"""Check the finished files independently of the code that draws the flags."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

import pdfplumber
from PIL import Image

MM = 72 / 25.4
PINS = [f"{n:02d}OBD" for n in range(1, 17)]
REV_C = ["02VPWDATA", "05SIGGND", "16BATT+ISOLATE"] * 2
FULL = (
    [(45, 7.5, face) for face in PINS]
    + [(30, 6, face) for face in PINS + ["02OBD", "05OBD"]]
    + [(45, 8, face) for face in REV_C]
)
# Page dimensions in mm, expected cutouts, and optional 300 dpi PNG dimensions.
SHEETS = {
    "OBD-II-wire-flags-4x6": (101.6, 152.4, FULL, (1200, 1800)),
    "OBD-II-mini-3x2": (76.2, 50.8, [(30, 5.5, face) for face in PINS], (900, 600)),
    "WRAITH-Link-Rev-C-3x2": (76.2, 50.8, [(45, 7.2, face) for face in REV_C], (900, 600)),
    "OBD-II-wire-flags-Letter": (215.9, 279.4, FULL * 2, None),
    "OBD-II-wire-flags-A4": (210, 297, FULL * 2, None),
}


def read_flags(page):
    # Detect actual cut lines, ignoring the shorter decorative strokes.
    tables = page.find_tables(
        {
            "vertical_strategy": "lines_strict",
            "horizontal_strategy": "lines_strict",
            "edge_min_length": 6.5 * MM,
            "snap_tolerance": 0.35,
            "join_tolerance": 0.35,
            "intersection_tolerance": 0.45,
        }
    )
    chars = [((c["x0"] + c["x1"]) / 2, (c["top"] + c["bottom"]) / 2, c["text"]) for c in page.chars]
    for table in tables:
        for left, top, right, bottom in table.cells:
            mid = (left + right) / 2
            # The PDF writes the number first on each face, before the legend.
            faces = [
                "".join(ch for x, y, ch in chars if a < x < b and top < y < bottom)
                for a, b in [(left, mid), (mid, right)]
            ]
            if faces[0] != faces[1]:
                raise ValueError(f"Mismatched faces at {left / MM:.1f}, {top / MM:.1f} mm: {faces}")
            yield round((right - left) / MM, 2), round((bottom - top) / MM, 2), faces[0]


def check(folder):
    for name, (width, height, flags, pixels) in SHEETS.items():
        with pdfplumber.open(folder / f"{name}.pdf") as document:
            (page,) = document.pages
            if abs(page.width / MM - width) > 0.01 or abs(page.height / MM - height) > 0.01:
                raise ValueError(f"Wrong paper size in {name}")
            found, expected = Counter(read_flags(page)), Counter(flags)
            if found != expected:
                raise ValueError(f"{name}: missing {expected - found}, unexpected {found - expected}")
        if pixels:
            with Image.open(folder / f"{name}.png") as image:
                image.verify()
                if image.size != pixels or any(abs(d - 300) > 0.1 for d in image.info["dpi"]):
                    raise ValueError(f"Wrong PNG size or resolution in {name}")
        print(f"{name} passed ({len(flags)} flags)")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    check(parser.parse_args().directory)
