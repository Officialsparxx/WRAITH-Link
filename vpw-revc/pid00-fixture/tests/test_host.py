# SPDX-License-Identifier: GPL-3.0-or-later
"""No serial imports, real clock waits, reset, image load or vehicle operations."""

import io
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import records
import fixture

FIRST, GOOD = (HERE / "synthetic/match.fixture.txt").read_text().splitlines()
ARM = b"DETACHED PID00 1234ABCD\r"


class Wire:
    def __init__(self, lines, pending=0, short=False):
        self.lines = iter(lines)
        self.sent = []
        self.in_waiting = pending
        self.short = short

    def read_until(self, stop, limit):
        assert (stop, limit) == (b"\n", 194)
        line = next(self.lines, b"")
        return line if isinstance(line, bytes) else (line + "\r\n").encode("ascii")

    def write(self, data):
        self.sent.append(data)
        return len(data) - int(self.short)


def clock():
    t = 0

    def now():
        nonlocal t
        t += 0.08
        return t

    return now


class Check(unittest.TestCase):
    def exchange(self, *lines, **kw):
        self.wire = Wire(lines, **kw)
        self.log = io.StringIO()
        return fixture.exchange(self.wire, self.log, clock())

    def test_clean(self):
        outcome = self.exchange("boot", FIRST, GOOD)
        self.assertEqual(outcome.pids, ("05", "0C", "11"))
        self.assertEqual(self.wire.sent, [ARM])
        self.assertEqual(self.log.getvalue(), FIRST + "\n" + GOOD + "\n")
        self.assertEqual(records.review(self.log.getvalue()), outcome)

    def test_published_fixture_results(self):
        for path in sorted((HERE / "synthetic").glob("*.txt")):
            with self.subTest(path=path):
                first, last = path.read_text().splitlines()
                outcome = self.exchange(first, last)
                self.assertEqual(path.name.startswith("match"), outcome.code == 2)
                self.assertEqual(self.wire.sent, [ARM])
                self.assertEqual(outcome, records.review(path.read_text()))

    def test_no_arm(self):
        for line in (
            "LISTEN READY 1 0",
            "BENCH READY 1",
            "PUMP CHECK ground ok 750",
            "FIXTURE STOP preflight",
            FIRST.replace(" 1 ", " 2 "),
            FIRST + "1",
            FIRST[:-1] + "151",
            b"FIXTURE READY",
            b"x" * 240 + b"\n",
            b"",
            GOOD,
        ):
            with self.subTest(first=line):
                with self.assertRaises((ValueError, TimeoutError)):
                    self.exchange(line)
                self.assertEqual(self.wire.sent, [])
        with self.assertRaises(ValueError):
            self.exchange(FIRST, GOOD, pending=1)
        self.assertEqual(self.wire.sent, [])

    def test_no_retry(self):
        for line in (
            FIRST,
            "FIXTURE STOP unarmed",
            b"bad data",
            "RESET",
            b"\0\n",
            "FIXTURE RESULT 1",
            b"",
            GOOD.replace("1234ABCD", "00000000"),
        ):
            with self.subTest(last=line):
                with self.assertRaises((ValueError, TimeoutError)):
                    self.exchange(FIRST, line)
                self.assertEqual(self.wire.sent, [ARM])
        with self.assertRaises(OSError):
            self.exchange(FIRST, GOOD, short=True)
        self.assertEqual(self.wire.sent, [ARM])

    def test_early_late_or_incomplete(self):
        for i, wrong in [
            (1, "OTHER"),
            (2, "2"),
            (4, "1"),
            (5, "24"),
            (6, "49"),
            (7, "4743"),
            (7, "4767"),
            (8, "81"),
            (9, "5030"),
            (9, "124730"),
            (10, "83"),
            (11, "1"),
            (12, "25"),
            (13, "-"),
        ]:
            fields = GOOD.split()
            fields[i] = wrong
            with self.subTest(fields=fields):
                with self.assertRaises(ValueError):
                    records.verify(FIRST, " ".join(fields))

    def test_spacing(self):
        for us in (281, 289, 299, 300):
            self.assertEqual(
                records.verify(FIRST, GOOD.replace(" 6000 ", f" {4750 + us} ")).code, 2
            )

    def test_wrong_crc_or_header(self):
        fields = GOOD.split()
        frame = bytes.fromhex(fields[-1])
        for i in range(10):
            with self.subTest(byte=i):
                altered = bytearray(frame)
                altered[i] ^= 1
                fields[-1] = altered.hex().upper()
                with self.assertRaises(ValueError):
                    records.verify(FIRST, " ".join(fields))
                if i < 5:
                    altered[-1] = records.j1850(altered[:-1])
                    fields[-1] = altered.hex().upper()
                    with self.assertRaises(ValueError):
                        records.verify(FIRST, " ".join(fields))

    def test_mask_and_crc(self):
        self.assertEqual(records.j1850(b"123456789"), 0x4B)
        self.assertEqual(records.j1850(records.QUERY[:-1]), 0x17)
        for index in range(32):
            data = bytes.fromhex("48 6B 10 41 00") + (1 << index).to_bytes(4, "big")
            payload = (data + bytes([records.j1850(data)])).hex().upper()
            out = records.verify(FIRST, GOOD.rsplit(" ", 1)[0] + " " + payload)
            self.assertEqual(out.pids, (f"{32 - index:02X}",))

    def test_malformed_transcript(self):
        for text in [
            FIRST,
            GOOD,
            FIRST + "\n" + FIRST + "\n" + GOOD,
            FIRST + "\n" + GOOD + "\n\n",
            FIRST + "\n" + GOOD + "\n" + GOOD,
            FIRST + "\r" + GOOD,
            FIRST + "\n" + GOOD + " ",
            FIRST + "\n" + GOOD + "ä",
            "x" * 513,
        ]:
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    records.review(text)

    def test_no_bootstrap_on_wrong_image(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "bad.bin")
            path.write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "digest"):
                fixture.validate_image(path)
        self.assertNotIn("serial", sys.modules)


if __name__ == "__main__":
    unittest.main()
