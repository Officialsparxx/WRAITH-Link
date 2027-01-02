"""Build the print sheets from local fonts. All drawing coordinates are in mm."""

from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path
from subprocess import run

from fontTools.ttLib import TTFont
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.units import inch, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont as ReportLabFont
from reportlab.pdfgen.canvas import Canvas

HERE = Path(__file__).resolve().parent
PINS = tuple(range(1, 17))
MINIS = PINS + (2, 5)
REV_C = (2, 5, 2, 5, 16, 16)
SIGNALS = {2: ("VPW", "DATA"), 5: ("SIG", "GND"), 16: ("BATT+", "ISOLATE")}


def load_fonts():
    for name, face in [
        ("Title", "exo-2-latin-800"),
        ("Medium", "dm-sans-latin-600"),
        ("Bold", "dm-sans-latin-700"),
        ("Heavy", "dm-sans-latin-800"),
    ]:
        font = TTFont(HERE / "fonts" / f"{face}-normal.woff", recalcTimestamp=False)
        font.flavor = None
        data = BytesIO()
        font.save(data)
        data.seek(0)
        pdfmetrics.registerFont(ReportLabFont(name, data))


class Sheet:
    """Single-sided print at actual size, with the origin at the top left."""

    def __init__(self, path, size, title):
        self.path = path
        self.width, self.height = (value / mm for value in size)
        self.pdf = Canvas(str(path), pagesize=size, invariant=True, pdfVersion=(1, 7))
        self.pdf.setTitle(title)
        self.pdf.setCreator("WRAITH | Wire flags")
        self.pdf.setAuthor("WRAITH")
        self.pdf.setViewerPreference("PrintScaling", "None")
        self.pdf.setViewerPreference("Duplex", "Simplex")
        self.pdf.setLineJoin(1)
        self.pdf.translate(0, size[1])

    def save(self, *, png=False):
        self.pdf.showPage()
        self.pdf.save()
        if png:
            run(
                ["pdftoppm", "-png", "-singlefile", "-r", "300", self.path, self.path.with_suffix("")],
                check=True,
            )

    def line(self, x, y, x2, y2, width=0.17):
        self.pdf.setLineWidth(width * mm)
        self.pdf.line(x * mm, -y * mm, x2 * mm, -y2 * mm)

    def polygon(self, points, outline=0):
        path = self.pdf.beginPath()
        path.moveTo(points[0][0] * mm, -points[0][1] * mm)
        for x, y in points[1:]:
            path.lineTo(x * mm, -y * mm)
        path.close()
        self.pdf.setLineWidth((outline or 0.35) * mm)
        self.pdf.drawPath(path, fill=int(not outline), stroke=int(bool(outline)))

    def text(self, x, y, value, size, font="Bold", *, align="center", limit=None, white=False):
        """Place the center of the capital letters at y. Return the printed width."""
        width = pdfmetrics.stringWidth(value, font, size) / mm
        if limit and width > limit:
            size *= limit / width
            width = limit
        if size < 6:
            raise ValueError(f"Text too small for the print area: {value}")
        left = x - width * {"left": 0, "center": 0.5, "right": 1}[align]
        cap_height = size * (0.69 if font == "Title" else 0.70)
        self.pdf.setFillGray(int(white))
        self.pdf.setFont(font, size)
        self.pdf.drawString(left * mm, -y * mm - cap_height / 2, value)
        self.pdf.setFillGray(0)
        return width

    def socket(self, x, y):
        self.polygon([(x, y), (x + 10.8, y), (x + 9.6, y + 4.55), (x + 1.2, y + 4.55)], 0.49)
        for i in range(8):
            for dy in (1.52, 3.02):
                self.pdf.circle((x + 1.9 + i) * mm, -(y + dy) * mm, 0.293 * mm, stroke=0, fill=1)

    def ruler(self, x, y, *, metric=False):
        length, label = (20, "20 mm") if metric else (25.4, "1 IN")
        self.text(x + length / 2, y - 3.08, f"{label} AT 100%", 7.25, "Heavy")
        self.line(x, y, x + length, y, 0.26)
        for i in range(9):
            h = 0.94 if i in (0, 8) else 0.66 if i == 4 else 0.37
            at = x + i * length / 8
            self.line(at, y - h, at, y + h, 0.25 if i in (0, 8) else 0.18)

    def heading(self, left, y, title, info, size=8.65):
        right = self.width - left
        a = self.text(left, y, title, size, "Title", align="left")
        b = self.text(right, y, info, size - 1.2, align="right")
        self.line(left + a + 2.1, y, right - b - 2.1, y, 0.23)

    def block(self, x, y, w, h):
        left, right = x - w / 2, x + w / 2
        top, bottom = y - h / 2, y + h / 2
        self.polygon(
            [(left, top), (right - 0.75, top), (right, top + 0.75), (right, bottom), (left, bottom)]
        )

    def flag(self, x, y, h, pin, kind):
        # Both faces read upright when folded around a vertical wire.
        digits = f"{pin:02d}"
        for side in (-1, 1):
            base = y + side * (h / 2 - 0.6)
            self.polygon([(x - 0.82, base), (x + 0.82, base), (x, base - side * 0.89)])
        for side in (-1, 1):
            if kind == "mini":
                self.text(x + side * 11.32, y, digits, 11.2, "Title")
                self.text(x + side * 5.63, y, "OBD", 6.66, "Heavy")
            elif kind == "regular":
                self.text(x + side * 17.39, y, digits, 16.1, "Title")
                self.block(x + side * 8.32, y, 8.15, 3.95)
                self.text(x + side * 8.32, y, "OBD", 8.33, "Heavy", white=True)
            elif kind == "revc":
                number, words = x + side * 17.57, x + side * 7.95
                if pin == 16:
                    self.block(number, y, 8.08, min(6.03, h - 1.8))
                    self.text(number, y, digits, 13.9, "Title", white=True)
                else:
                    self.text(number, y, digits, 15.4, "Title")
                    self.line(x + side * 13.34, y - 2.46, x + side * 13.34, y + 2.46, 0.32)
                top, bottom = SIGNALS[pin]
                self.text(words, y - 1.48, top, 8.42, "Heavy", limit=9.24)
                self.text(words, y + 1.48, bottom, 8.42, "Heavy", limit=9.24)
            else:
                raise ValueError(kind)

    def grid(self, left, top, cols, height, pins, kind):
        rows, extra = divmod(len(pins), cols)
        width = 30 if kind == "mini" else 45
        right, bottom = left + cols * width, top + rows * height
        if extra or min(left, top, self.width - right, self.height - bottom) < 3:
            raise ValueError(f"Check grid margins and row count for {self.path.name}")
        for j in range(rows + 1):
            self.line(left, top + height * j, right, top + height * j, 0.155)
        for i in range(cols + 1):
            self.line(left + width * i, top, left + width * i, bottom, 0.155)
        for i, pin in enumerate(pins):
            row, col = divmod(i, cols)
            self.flag(left + width * (col + 0.5), top + height * (row + 0.5), height, pin, kind)
        return bottom


def full_label(out):
    s = Sheet(out / "OBD-II-wire-flags-4x6.pdf", (4 * inch, 6 * inch), "OBD-II wire flags | 4 x 6 in")
    left = 5.8
    s.socket(left + 0.28, 4.75)
    s.text(left + 13, 6.96, "OBD-II wire flags", 15.9, "Title", align="left")
    s.ruler(70.4, 8.61)
    s.text(
        50.8,
        12.33,
        "Cut the grid. Align wire with triangles. Fold sticky sides together.",
        7.95,
        "Medium",
        limit=89.9,
    )
    y = s.grid(left, 14.9, 2, 7.5, PINS, "regular")
    s.heading(left, y + 3.15, "MINI FLAGS", "30 × 6 mm")
    y = s.grid(left, y + 6.5, 3, 6, MINIS, "mini")
    s.heading(left, y + 3.15, "WRAITH-LINK  /  REV C", "Insulate unused leads")
    s.grid(left, y + 6.5, 2, 8, REV_C, "revc")
    s.save(png=True)


def small_labels(out):
    size = (3 * inch, 2 * inch)
    s = Sheet(out / "OBD-II-mini-3x2.pdf", size, "OBD-II mini flags | 3 x 2 in")
    s.grid(7.5, 3.4, 2, 5.5, PINS, "mini")
    # Move the title and scale into the side margins to keep the full wrap length.
    s.pdf.translate(0, -size[1])
    s.pdf.rotate(90)
    s.text(25.4, 4.25, "OBD-II   /   MINI FLAGS", 8.75, "Title")
    s.ruler(12.7, 72.2)
    s.save(png=True)

    s = Sheet(out / "WRAITH-Link-Rev-C-3x2.pdf", size, "WRAITH-Link Rev C | 3 x 2 in")
    s.socket(9.0, 5.25)
    s.text(14.4, 14.1, "REV C", 15.5, "Title")
    s.text(14.4, 19.15, "WRAITH-LINK", 8.0, "Heavy")
    s.line(4.4, 23.1, 24.4, 23.1, 0.24)
    for i, line in enumerate(("Insulate all", "unused leads,", "including 16.")):
        s.text(14.4, 27.1 + i * 3.75, line, 8.1, "Bold")
    s.grid(27.4, 3.8, 1, 7.2, REV_C, "revc")
    s.ruler(4.4, 45.8, metric=True)
    s.save(png=True)


def paper_steps(s, left, y):
    """Illustrate an intact strip, the center fold and the taped flag."""
    centers = (left + 29, left + 93, left + 157)
    a, b, c = centers
    # The solid outline is the cut line. The two triangles stay on the strip.
    s.polygon([(a - 16, y - 3.8), (a + 16, y - 3.8), (a + 16, y + 3.8), (a - 16, y + 3.8)], 0.35)
    s.flag(a, y, 7.6, 2, "mini")
    s.pdf.setDash(1.2 * mm, 0.9 * mm)
    for dy in (-3.8, 3.8):
        s.line(a - 23, y + dy, a - 16, y + dy, 0.3)
        s.line(a + 16, y + dy, a + 23, y + dy, 0.3)
    s.pdf.setDash()

    # End view of the fold. The dot is the wire cross section.
    s.pdf.circle(b * mm, -(y - 4) * mm, 1.8 * mm, fill=1, stroke=0)
    fold = s.pdf.beginPath()
    fold.moveTo((b - 13) * mm, -(y + 6) * mm)
    fold.lineTo((b - 2.3) * mm, -(y - 6) * mm)
    fold.curveTo(
        (b - 1.1) * mm, -(y - 7.6) * mm, (b + 1.1) * mm, -(y - 7.6) * mm, (b + 2.3) * mm, -(y - 6) * mm
    )
    fold.lineTo((b + 13) * mm, -(y + 6) * mm)
    s.pdf.setLineWidth(0.55 * mm)
    s.pdf.drawPath(fold)
    for sign in (-1, 1):
        s.line(b + sign * 19, y + 1, b + sign * 11.5, y + 1, 0.42)
        s.polygon([(b + sign * 10.5, y + 1), (b + sign * 13.5, y - 0.35), (b + sign * 13.5, y + 2.35)])

    # Dashed overhang is clear tape beyond the three open edges.
    s.line(c - 10, y - 9, c - 10, y + 9, 1.8)
    s.polygon([(c - 11, y - 4.5), (c + 10, y - 4.5), (c + 10, y + 4.5), (c - 11, y + 4.5)], 0.35)
    s.text(c - 4.2, y, "OBD", 9, "Heavy")
    s.text(c + 4.4, y, "02", 16, "Title")
    s.pdf.setDash(1.25 * mm, 0.75 * mm)
    for dy in (-6.5, 6.5):
        s.line(c - 11, y + dy, c + 12, y + dy, 0.28)
    s.line(c + 12, y - 6.5, c + 12, y + 6.5, 0.28)
    s.pdf.setDash()

    steps = [
        ("1   Cut", "Cut along the grid lines.", "Keep both halves together."),
        ("2   Fold", "Center the wire at the triangles.", "Fold with the print facing out."),
        ("3   Tape", "Cover both faces with clear tape.", "Seal the edges and trim the excess."),
    ]
    for x, (title, first, second) in zip(centers, steps):
        s.text(x, y + 14, title, 12.2, "Title")
        s.text(x, y + 20.5, first, 9, "Medium")
        s.text(x, y + 25, second, 9, "Medium")


def paper(out, name, size):
    s = Sheet(out / f"OBD-II-wire-flags-{name}.pdf", size, f"OBD-II wire flags | {name}")
    left, top = (s.width - 186) / 2, (s.height - 247) / 2
    right = s.width - left
    s.socket(left + 0.25, top + 2.25)
    s.text(left + 14, top + 4.45, "OBD-II wire flags", 22, "Title", align="left")
    s.text(right - 33, top + 4.6, f"PLAIN PAPER   /   {name.upper()}", 10, "Heavy", align="right")
    s.ruler(right - (20 if name == "A4" else 25.4), top + 6.2, metric=name == "A4")
    s.text(
        left,
        top + 15,
        "Print one-sided at actual size (100%). Check the ruler above. "
        "Use the matching sets to label both ends of each wire.",
        9.4,
        "Medium",
        align="left",
    )
    s.line(left, top + 21, right, top + 21, 0.4)
    paper_steps(s, left, top + 37)

    y = top + 72
    for title, info, pins, kind, cols, h in [
        ("PIN NUMBERS", "45 × 7.5 mm", PINS, "regular", 2, 7.5),
        ("MINI FLAGS", "30 × 6 mm", MINIS, "mini", 3, 6),
        ("WRAITH-LINK  /  REV C", "45 × 8 mm", REV_C, "revc", 2, 8),
    ]:
        s.heading(left, y, title, info, 10.8)
        for start in (left, left + 96):
            end = s.grid(start, y + 5.2, cols, h, pins, kind)
        y = end + 8.3

    s.text(
        left,
        y + 0.8,
        "Rev C uses pin 2 for VPW data and pin 5 for signal ground. "
        "Insulate every unused lead separately, especially pin 16.",
        9.15,
        "Bold",
        align="left",
    )
    s.text(
        left,
        y + 6.5,
        "Trace each wire on the disconnected, unpowered harness. "
        "Paper flags and clear tape are for identification only.",
        9.15,
        "Medium",
        align="left",
    )

    s.save()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE.parent / "build")
    out = parser.parse_args().out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    load_fonts()
    full_label(out)
    small_labels(out)
    paper(out, "Letter", letter)
    paper(out, "A4", A4)


if __name__ == "__main__":
    main()
