# SPDX-License-Identifier: GPL-3.0-or-later
"""Input-only ADC reviewer and strict VPW widths. No serial imports or device access."""

import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scope
import pulse
import fixture

READY = "SCOPE READY 1 FEDCBA98 78125 1067 2343750"
END = "SCOPE END 1 FEDCBA98"
QUIET = [READY, "SCOPE QUIET 1 FEDCBA98 2343750 28 21", END]
GOOD = bytes.fromhex("48 6B 10 41 00 08 10 80 00 BB")


def waveform(data=GOOD, start=16, short=5, long=10, idle=128, tail=None):
    v = [21] * idle + [2475] * start
    for byte in data:
        for i in range(7, -1, -1):
            active = i % 2 == 0
            width = short if bool(byte & (1 << i)) == active else long
            v.extend([2475 if active else 21] * width)
    v += [21] * (scope.N - len(v) if tail is None else tail)
    return v


def log(mv=None, at=3000):
    if mv is None:
        mv = waveform()
    lines = [READY, f"SCOPE WINDOW 1 FEDCBA98 {at} {at + 1920} 2048"]
    lines += [f"SCOPE S {i} {round(v * 4 / 3)} {v}" for i, v in enumerate(mv)]
    return lines + [END]


class Port:
    """No write method. Capture must never send even an arm or a carriage return."""

    def __init__(self, lines, extra=0):
        self.lines = iter(lines)
        self.t = 0
        self.in_waiting = extra

    def clock(self):
        self.t += 0.002
        return self.t

    def read_until(self, delimiter, limit):
        assert (delimiter, limit) == (b"\n", 97)
        row = next(self.lines, b"")
        if isinstance(row, bytes):
            self.t += 0.2
            return row
        return (row + "\r\n").encode("ascii")


class ScopeTest(unittest.TestCase):
    def test_no_write(self):
        lines = log()
        port = Port(["boot", *lines])
        out = io.StringIO()
        result = scope.capture(port, out, port.clock)
        self.assertEqual(out.getvalue(), "\n".join(lines) + "\n")
        self.assertEqual(result, scope.parse(lines))
        self.assertEqual(result.frames, ((128, GOOD),))
        self.assertFalse(result.overrange)

    def test_quiet(self):
        result = scope.parse(QUIET)
        self.assertIsNone(result.trigger)
        self.assertEqual(result.frames, ())
        hi = QUIET.copy()
        hi[1] = hi[1].replace("28 21", "4095 3071")
        result = scope.parse(hi)
        self.assertTrue(result.overrange)
        self.assertIn("Excursions", result.describe())

    def test_trigger(self):
        for at in (128, 129, 256, scope.WAIT - 2):
            result = scope.parse(log(at=at))
            self.assertEqual((result.trigger, result.count), (at, at + 1920))
        for at in (127, scope.WAIT - 1):
            with self.assertRaises(ValueError):
                scope.parse(log(at=at))
        for index in (0, 1, 73, 126, 127):
            v = waveform()
            v[index : index + 2] = [2475, 2475]
            with self.assertRaises(ValueError):
                scope.parse(log(v))
        for index in (128, 129):
            v = waveform()
            v[index] = 21
            with self.assertRaises(ValueError):
                scope.parse(log(v))
        self.assertFalse(scope.parse(log([2475] * scope.N, at=128)).frames)

    def test_no_cross_profile(self):
        for parser in (pulse.parse, lambda x: fixture.review("\n".join(x))):
            with self.assertRaises(ValueError):
                parser(log())
        for head in ("PULSE READY 1 FEDCBA98", "FIXTURE READY 1 FEDCBA98 0", "LISTEN READY 1 0"):
            port = Port([head])
            with self.assertRaises(ValueError):
                scope.capture(port, io.StringIO(), port.clock)

    def test_broken(self):
        for bad in (
            [],
            [READY],
            [READY, READY],
            [READY, "SCOPE STOP acquisition"],
            [READY, "noise"],
            [b"partial"],
            [b"x" * 104 + b"\n"],
        ):
            port = Port(bad)
            with self.assertRaises((TimeoutError, ValueError)):
                scope.capture(port, io.StringIO(), port.clock)
        port = Port(QUIET, 1)
        with self.assertRaises(ValueError):
            scope.capture(port, io.StringIO(), port.clock)

    def test_session_metadata(self):
        lines = log()
        for i, change in (
            (0, READY.replace("78125", "80000")),
            (0, READY.replace("1067", "4095")),
            (0, READY.lower()),
            (1, lines[1].replace("4920", "4919")),
            (2, "SCOPE S 0 28 23"),
            (3, "SCOPE S 1 4096 2100"),
            (3, lines[2]),
            (3, "SCOPE S 1 20 800"),
            (-1, END.lower()),
        ):
            altered = lines.copy()
            altered[i] = change
            with self.assertRaises(ValueError):
                scope.parse(altered)
        for bad in (lines + lines, lines[1:], lines[:10], lines[:-2] + [END]):
            with self.assertRaises(ValueError):
                scope.parse(bad)

    def test_bounds(self):
        for key, accepted, rejected in (
            ("idle", (23, 24), (0, 22)),
            ("start", (14, 17), (13, 18)),
            ("short", (4, 6), (3, 7)),
            ("long", (9, 11), (8, 12)),
            ("tail", (20, 21), (0, 19)),
        ):
            for width in (*accepted, *rejected):
                mv = waveform(**{key: width})
                frames = [b for _, b in scope.candidates(mv)]
                self.assertEqual(frames, [GOOD] if width in accepted else [], (key, width))
        for bit in range(80):
            changed = bytearray(GOOD)
            changed[bit // 8] ^= 1 << (bit % 8)
            self.assertFalse(tuple(scope.candidates(waveform(changed))))
        v = waveform()
        v[131] = 21
        self.assertFalse(tuple(scope.candidates(v)))

    def test_partial_and_consecutive(self):
        a = waveform(tail=25)
        b = waveform(idle=0)
        self.assertEqual(tuple(scope.candidates(a + b)), ((128, GOOD), (len(a), GOOD)))
        self.assertFalse(tuple(scope.candidates(a[:260])))


if __name__ == "__main__":
    unittest.main()
