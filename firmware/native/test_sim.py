# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the exact binary stream through a local child process. No serial I/O."""

from pathlib import Path
import subprocess
import sys
import unittest

EXE = Path(__file__).resolve().parents[1] / "build" / (
    "wraith-link-sim.exe" if sys.platform == "win32" else "wraith-link-sim"
)
BANNER = b"WRAITH-Link SIM\r>"
SUPPORT = b"48 6B 10 41 00 08 10 80 00 BB\r>"
RPM = b"48 6B 10 41 0C 1A F8 B2\r>"


def exchange(data):
    return subprocess.run(
        [str(EXE)], input=data, stdout=subprocess.PIPE, timeout=5, check=True
    ).stdout


class SimulatorTest(unittest.TestCase):
    def test_full_sessions_with_reset_and_close(self):
        request = (
            b"ATZ\rATI\rATM0\rATE0\rATL0\rATS1\rATH1\rATTP2\r"
            b"0100\rATDPN\r010C\rATPC\r010C\r"
        )
        expected = (
            b"ATZ\r" + BANNER + b"ATI\r" + BANNER
            + b"ATM0\rOK\r>ATE0\rOK\r>" + b"OK\r>" * 4
            + SUPPORT + b"2\r>" + RPM + b"OK\r>?\r>"
        )
        self.assertEqual(exchange(request * 10), expected * 10)

    def test_vpw_requires_selection_and_resets_with_atz(self):
        self.assertEqual(
            exchange(b"ATE0\r0100\rATDPN\r010C\rATTP2\r010C\rATZ\r010C\r"),
            b"ATE0\rOK\r>" + b"?\r>" * 3 + b"OK\r>" + RPM + b"ATZ\r" + BANNER
            + b"010C\r?\r>",
        )

    def test_allowlist_and_no_repeat(self):
        invalid = [b"", b"03", b"04", b"0105", b"0111", b"ATTP0", b"ATSP2", b"010c"]
        data = b"ATE0\rATTP2\r010C\r" + b"".join(cmd + b"\r" for cmd in invalid)
        self.assertEqual(exchange(data), b"ATE0\rOK\r>OK\r>" + RPM + b"?\r>" * len(invalid))

    def test_discard_whole_bad_line_then_recover(self):
        for bad in (b"ATI\0", b"AT\x1aI", b"AT\nI", b"AT>I", b"\xff", b"X" * 65536 + b"ATI"):
            with self.subTest(prefix=bad[:5]):
                self.assertEqual(exchange(bad + b"\rATI\r"), b"?\r>ATI\r" + BANNER)

    def test_optional_lf_and_unfinished_line(self):
        self.assertEqual(exchange(b"ATI\r\nATI\r\nATZ"), (b"ATI\r" + BANNER) * 2)


if __name__ == "__main__":
    unittest.main()
