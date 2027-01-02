# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline loader checks. No real port enumeration or device access."""

from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import receiver

IDENTITY = receiver.BANNER + b"\r>"
GOOD = [b"ATZ\r" + IDENTITY, b"ATI\r" + IDENTITY]


class Wire:
    def __init__(self, replies=GOOD, pending=0, short=False):
        self.replies = iter(replies)
        self.writes = []
        self.in_waiting = pending
        self.short = short
        self.closed = self.opened = False
        self.rts = self.dtr = True
        self.flushed = False

    def reset_input_buffer(self):
        self.flushed = True

    def write(self, cmd):
        assert self.baudrate == 38400 and self.timeout == 1 and self.flushed
        self.writes.append(cmd)
        return len(cmd) - int(self.short)

    def flush(self):
        pass

    def read_until(self, end, limit):
        assert (end, limit) == (b">", 96)
        return next(self.replies, b"")

    def open(self):
        assert not self.rts and not self.dtr and not self.opened
        self.opened = True

    def close(self):
        self.closed = True


class TestLoader(unittest.TestCase):
    def test_simulated_voltage_requires_distinct_profile(self):
        vbat = [line.replace(receiver.BANNER, receiver.SIM_VBAT_BANNER) for line in GOOD]
        replies = vbat + [b"AT RV\r12.6V\r>"]
        wire = Wire(replies)
        receiver.identify(wire, True)
        self.assertEqual(wire.writes, [b"ATZ\r", b"ATI\r", b"AT RV\r"])
        for supplied, mode in (
            (replies, False),
            (GOOD, True),
            (vbat, True),
            (vbat + [b"AT RV\r12.1V\r>"], True),
        ):
            with self.assertRaises(ValueError):
                receiver.identify(Wire(supplied), mode)

    def test_simulation_needs_explicit_confirmation(self):
        loader = Mock()
        loader.ports.return_value = ["COM-FAKE"]
        with (
            patch("sys.stdin.isatty", return_value=True),
            patch("builtins.input", return_value="DETACHED RX"),
            patch("builtins.print"),
        ):
            with self.assertRaises(ValueError):
                receiver.detached(b"test", loader, "COM-FAKE", True)
        loader.serial.Serial.assert_not_called()
        loader.run_image.assert_not_called()

    def test_identify(self):
        wire = Wire()
        receiver.identify(wire)
        self.assertEqual(wire.writes, [b"ATZ\r", b"ATI\r"])

    def test_reopen_after_echo_off(self):
        receiver.identify(Wire([IDENTITY, GOOD[1]]))
        receiver.identify(
            Wire(
                [
                    receiver.SIM_VBAT_BANNER + b"\r>",
                    b"ATI\r" + receiver.SIM_VBAT_BANNER + b"\r>",
                    b"AT RV\r12.6V\r>",
                ]
            ),
            True,
        )
        with self.assertRaises(ValueError):
            receiver.identify(Wire([IDENTITY, IDENTITY]))
        with self.assertRaises(ValueError):
            receiver.identify(Wire([receiver.SIM_VBAT_BANNER + b"\r>", GOOD[1]]))

    def test_wrong_profile(self):
        for index in (0, 1):
            for bad in (
                b"",
                b"LISTEN READY 1 0\n",
                b"ATZ\rELM327 v1.5\r>",
                GOOD[index].replace(b" RX", b" SIM"),
                GOOD[index][:-1],
                GOOD[index] + b">",
                b"\0" + GOOD[index],
            ):
                replies = GOOD.copy()
                replies[index] = bad
                wire = Wire(replies)
                with self.assertRaises(ValueError):
                    receiver.identify(wire)
                self.assertEqual(len(wire.writes), index + 1)

    def test_short_or_stale(self):
        for wire in (Wire(short=True), Wire(pending=1)):
            with self.assertRaises(OSError):
                receiver.identify(wire)
            self.assertLessEqual(len(wire.writes), 1)

    def test_wrong_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.bin"
            path.write_bytes(receiver.BANNER + b"ATMA")
            with self.assertRaises(ValueError):
                receiver.validate(path)

    def detached(self, ports, answer="DETACHED RX", replies=GOOD):
        self.loader = Mock()
        self.loader.ports.side_effect = ports
        self.wire = Wire(replies)
        self.loader.serial.Serial.return_value = self.wire
        with (
            patch("sys.stdin.isatty", return_value=True),
            patch("time.sleep"),
            patch("builtins.input", return_value=answer),
            patch("builtins.print"),
        ):
            receiver.detached(b"pinned-test", self.loader, "COM-FAKE")

    def test_interlocks(self):
        for ports, answer in (
            ([[]], "DETACHED RX"),
            ([["COM-FAKE", "other"]], "DETACHED RX"),
            ([["COM-FAKE"], ["other"]], "DETACHED RX"),
            ([["COM-FAKE"]], "no"),
        ):
            with self.assertRaises(ValueError):
                self.detached(ports, answer)
            self.assertFalse(self.wire.opened)
            self.loader.run_image.assert_not_called()

    def test_cleanup(self):
        for valid in (False, True):
            ports = [["COM-FAKE"]] * 2
            if valid:
                self.detached(ports)
            else:
                with self.assertRaises(ValueError):
                    self.detached(ports, replies=[])
            self.assertTrue(self.wire.opened and self.wire.closed)
            self.loader.run_image.assert_called_once_with(self.wire, b"pinned-test")
            self.assertEqual(self.wire.writes, [b"ATZ\r", b"ATI\r"] if valid else [b"ATZ\r"])


if __name__ == "__main__":
    unittest.main()
