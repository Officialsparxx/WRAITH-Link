# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated ADC record parser, classification and one-arm protocol. No ports."""

import io
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import pulse
import fixture

READY = "PULSE READY 1 DEADBEEF"
BEGIN = "PULSE BEGIN 1 DEADBEEF 78125 384 25"
END = "PULSE END 1 DEADBEEF"
ARM = b"DETACHED PULSE DEADBEEF\r"


def transcript(first=65, count=16, high=2700, level=None, extra=()):
    points = [(28, 25)] * 384
    points[first : first + count] = [(level if level is not None else high + 200, high)] * count
    for i, code, mv in extra:
        points[i] = (code, mv)
    return [READY, BEGIN, *(f"PULSE S {i} {code} {mv}" for i, (code, mv) in enumerate(points)), END]


class Wire:
    def __init__(self, lines, pending=0, short=False, trailing=0):
        self.lines = list(reversed(lines))
        self.sent = []
        self.pending, self.short, self.trailing = pending, short, trailing
        self.t = 0

    def clock(self):
        self.t += 0.005
        return self.t

    @property
    def in_waiting(self):
        return self.trailing if self.sent else self.pending

    def read_until(self, stop, limit):
        assert (stop, limit) == (b"\n", 97)
        item = self.lines.pop() if self.lines else b""
        return item if isinstance(item, bytes) else (item + "\r\n").encode("ascii")

    def write(self, data):
        self.sent.append(data)
        return len(data) - int(self.short)


class PulseCheck(unittest.TestCase):
    def exchange(self, lines, **opts):
        self.wire = Wire(lines, **opts)
        self.log = io.StringIO()
        return pulse.exchange(self.wire, self.log, self.wire.clock)

    def test_roundtrip(self):
        for n in (15, 16):
            lines = transcript(count=n)
            result = self.exchange(["ESP ROM", *lines])
            self.assertEqual(result, pulse.parse(lines))
            self.assertEqual(self.wire.sent, [ARM])
            self.assertEqual(self.log.getvalue(), "\n".join(lines) + "\n")
            self.assertEqual(result.pre_mv, 25)
            self.assertIn("One local pulse", result.finding)
            self.assertIn("unverified", result.describe())
            self.assertEqual(result.runs(1620), [(65, 65 + n)])
            self.assertFalse(result.overrange)

    def test_no_or_low_signal(self):
        self.assertIn("No local pulse", pulse.parse(transcript(count=0)).finding)
        self.assertIn("Below", pulse.parse(transcript(high=1619)).finding)
        self.assertIn("One local", pulse.parse(transcript(high=1620)).finding)

    def test_clipping(self):
        for level, mv in ((4095, 2700), (4030, 2900), (4095, 3100)):
            result = pulse.parse(transcript(high=mv, level=level))
            self.assertTrue(result.overrange)
            self.assertIn("Outside calibrated", result.describe())
            self.assertNotIn(f"{mv} mV", result.describe())

    def test_timing(self):
        for first, count in ((65, 5), (64, 19), (82, 16)):
            self.assertIn("Unexpected", pulse.parse(transcript(first, count)).finding)
        self.assertIn("Multiple", pulse.parse(transcript(extra=[(72, 28, 25)])).finding)
        self.assertIn("Residual", pulse.parse(transcript(extra=[(380, 200, 151)])).finding)
        self.assertIn("Residual", pulse.parse(transcript(count=319)).finding)

    def test_metadata(self):
        for i, change in (
            (0, READY.lower()),
            (0, READY + " "),
            (1, BEGIN[:-2] + "151"),
            (1, BEGIN.replace("78125", "80000")),
            (1, BEGIN.replace("384", "385")),
            (1, BEGIN.replace("1 DEAD", "2 DEAD")),
            (1, BEGIN[:-2] + "24"),
            (-1, END.replace("BEEF", "0000")),
            (-1, END + "\n"),
            (2, "PULSE S 0 4096 25"),
            (2, "PULSE S 0 28 4096"),
            (2, "PULSE S 0 28 24"),
            (3, "PULSE S 0 28 25"),
        ):
            with self.subTest(i=i, change=change):
                lines = transcript()
                lines[i] = change
                with self.assertRaises(ValueError):
                    pulse.parse(lines)

    def test_bad_lengths(self):
        lines = transcript()
        for altered in ([], lines[:-1], lines[1:], lines + lines, lines[:6] + lines[7:]):
            with self.assertRaises(ValueError):
                pulse.parse(altered)

    def test_startup_refusal(self):
        for line in (
            "PULSE READY 2 DEADBEEF",
            "PULSE STOP unarmed",
            "PULSE READY 1 BAD",
            "FIXTURE READY 1 DEADBEEF 1",
            "LISTEN MSG 0",
            b"partial",
            b"x" * 100 + b"\n",
        ):
            with self.assertRaises(ValueError):
                self.exchange([line])
            self.assertFalse(self.wire.sent)
        with self.assertRaises(ValueError):
            self.exchange(transcript(), pending=1)
        self.assertFalse(self.wire.sent)
        with self.assertRaises(TimeoutError):
            self.exchange([])
        self.assertFalse(self.wire.sent)

    def test_no_second_arm(self):
        for lines, opts in (
            ([READY, READY], {}),
            ([READY, "PULSE STOP capture"], {}),
            ([READY, "other session"], {}),
            ([READY], {}),
            (transcript(), {"short": True}),
            (transcript(), {"trailing": 1}),
        ):
            with self.assertRaises((ValueError, OSError)):
                self.exchange(lines, **opts)
            self.assertEqual(self.wire.sent, [ARM])

    def test_separate_from_frame_capture(self):
        self.assertNotEqual(pulse.IMAGE_SHA256, fixture.IMAGE_SHA256)
        with self.assertRaises(ValueError):
            fixture.review("\n".join(transcript()))
        with self.assertRaises(ValueError):
            pulse.parse((HERE / "synthetic/match.fixture.txt").read_text().splitlines())


if __name__ == "__main__":
    unittest.main()
