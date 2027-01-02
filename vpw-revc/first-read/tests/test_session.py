# SPDX-License-Identifier: GPL-3.0-or-later
"""Hardware-free tests for first read, companion trace and WRAITH handoff."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import read_once as app
from session import Session, publish
from trace_review import parse, decode
import check_first

ID = ("COM4", 0x1A86, 0x55D3, "1-2", None)


class FakeWire(check_first.Wire):
    def __init__(self, text):
        super().__init__(text.splitlines())
        self.opened = self.closed = False
        self.cut = 0

    def write(self, data):
        n = super().write(data)
        return n - 1 if self.cut == len(self.writes) else n

    def open(self):
        self.opened = True
        assert self.port == "COM4" and not self.dtr and not self.rts

    def close(self):
        self.closed = True

    def read_until(self, end, length):
        return super().read_until(end, length) if self.lines else b""


class TestFirst(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        exe = check_first.build(Path(cls.tmp.name), "PROBE")
        cls.text = check_first.run(exe, "match", 25)
        cls.quiet = check_first.run(exe, "quiet", 25)
        cls.crc = check_first.run(exe, "crc", 25)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.tmpcase = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpcase.cleanup)
        self.path = Path(self.tmpcase.name) / "Riviera result & test.probe.txt"
        self.w = FakeWire(self.text)
        self.t = 0
        self.log = StringIO()
        self.loads = []
        self.loader = SimpleNamespace(
            serial=SimpleNamespace(Serial=lambda **kw: self.w),
            run_image=lambda w, data: self.loads.append((w, data)),
        )

    def clock(self):
        self.t += 0.0001
        return self.t

    def host(self, answers, peer=ID):
        iterator = iter(answers)

        def ask(s):
            self.assertFalse(self.w.closed)
            action = next(iterator)
            if action == "advance":
                self.t += 166
                return "READ"
            if action == "ctrl":
                raise KeyboardInterrupt
            return action

        with redirect_stdout(StringIO()):
            return app.operate(
                self.loader,
                b"RAM",
                ID,
                self.log,
                self.path,
                ask,
                get_bridge=lambda _: peer,
                clock=self.clock,
            )

    def test_no_serial_default(self):
        with (
            patch("read_once.check_kit") as check,
            patch("read_once.active") as active,
            patch.object(sys, "argv", ["program"]),
        ):
            self.assertEqual(app.main(), 0)
            check.assert_called_once_with()
            active.assert_not_called()

    def test_desk_record_checks_both_originals(self):
        p = self.path.with_name("recording.fixture.txt")
        other = p.with_suffix(".log")
        p.write_bytes(b"the original summary")
        other.write_bytes(b"the original capture")
        pins = {x.suffix: app.fingerprint(x) for x in (p, other)}
        with (
            patch("read_once.DESK", pins),
            patch("read_once.SAMPLE", p),
            patch("read_once.show") as launch,
            patch.object(sys, "argv", ["program", "--desk-record"]),
        ):
            self.assertEqual(app.main(), 0)
            launch.assert_called_once_with(p)
            for path in (p, other):
                original = path.read_bytes()
                path.write_bytes(original[:-1] + b"?")
                with self.assertRaisesRegex(ValueError, "example changed"):
                    app.main()
                path.write_bytes(original)
            self.assertEqual(launch.call_count, 1)

    def test_trace_rejects_shifted_request_origin(self):
        lines = self.quiet.splitlines()
        # An internally consistent frame should still relate to the start time.
        for i, row in enumerate(lines):
            if row.startswith("E "):
                parts = row.split()
                parts[2] = str(int(parts[2]) + 23 * 160)
                lines[i] = " ".join(parts)
        with self.assertRaisesRegex(ValueError, "request origin"):
            publish(parse("\n".join(lines), "PROBE"), self.path)
        self.assertFalse(self.path.exists())

    def test_no_noninteractive(self):
        with patch("sys.stdin.isatty", return_value=False), patch("session.image") as lookup:
            with self.assertRaises(ValueError):
                app.active()
            lookup.assert_not_called()

    def test_decline_before_serial_or_bridge(self):
        with (
            patch("sys.stdin.isatty", return_value=True),
            patch("sys.stdout.isatty", return_value=True),
            patch("session.image", return_value=(None, self.loader)),
            patch("read_once.bridge") as bridge,
            patch("builtins.print"),
        ):
            with self.assertRaises(ValueError):
                app.active(lambda _: "")
            bridge.assert_not_called()
            self.assertFalse(self.w.opened)

    def test_device_change(self):
        with self.assertRaises(ValueError):
            self.host([], peer=(*ID[:3], "1-4", None))
        self.assertFalse(self.w.opened)
        self.assertEqual(self.loads, [])

    def test_cancel_holds_handle_until_unplug(self):
        with self.assertRaises(ValueError):
            self.host(["", "", "ctrl", "OUT"])
        self.assertTrue(self.w.closed)
        self.assertFalse(self.w.writes)
        self.assertFalse(self.path.exists())

    def test_keyboard_interrupt(self):
        with self.assertRaises(KeyboardInterrupt):
            self.host(["ctrl", "OUT"])
        self.assertTrue(self.w.closed)
        self.assertFalse(self.w.writes)

    def test_expired(self):
        with self.assertRaises(ValueError):
            self.host(["advance", "OUT"])
        self.assertFalse(self.w.writes)
        self.assertTrue(self.w.closed)

    def test_match_and_paired_review(self):
        c = self.host(["READ", "OUT"])
        self.assertEqual(self.loads, [(self.w, b"RAM")])
        self.assertEqual(c.matched().hex(), "486b10410008108000bb")
        self.assertEqual(c.result.pids, ("05", "0C", "11"))
        self.assertTrue(self.w.closed)
        self.assertEqual(
            self.w.writes, [b"RIVIERA READ FFE0A1E0\r", b"ONE PID00 FFE0A1E0 FFE0A3C0\r"]
        )
        self.path.with_suffix(".log").write_text(self.log.getvalue(), encoding="ascii")
        self.assertEqual(app.inspect(self.path), ("PROBE", c.result, c.last))
        self.assertEqual(
            app.viewer_args(Path("app.exe"), self.path),
            ["app.exe", "--review-pid00", str(self.path.resolve())],
        )
        with self.assertRaises(FileExistsError):
            publish(c, self.path)
        self.path.with_suffix(".log").write_text(self.quiet, encoding="ascii")
        with self.assertRaises(ValueError):
            app.inspect(self.path)

    def test_cannot_cross_profile(self):
        self.w = FakeWire(self.text.replace("PROBE ", "FIXTURE "))
        with self.assertRaises(ValueError):
            self.host([])
        self.assertFalse(self.w.writes)
        self.assertTrue(self.w.closed)

    def test_stale_or_invalid_check(self):
        check = self.text.splitlines()[1]
        for error in (
            "FIXTURE CHECK 1 FFE0A1E0 FFE0A3C0 0",
            "PROBE CHECK 1 FFE0A1E0 FFE0A3C0 151",
            "PROBE CHECK 1 FFE0A1E1 FFE0A3C0 0",
            "PROBE READY 1 FFE0A1E0 0",
            check + " 0",
            "PROBE STOP unarmed",
            "?",
            "ATZ",
        ):
            with self.subTest(error=error):
                self.w = FakeWire(self.text.replace(check, error))
                with self.assertRaises(ValueError):
                    self.host(["READ", "OUT"])
                self.assertEqual(len(self.w.writes), 1)
                self.assertFalse(self.path.exists())

    def test_buffered_bytes_stop_before_selection(self):
        self.w.in_waiting = 1
        with self.assertRaises(ValueError):
            self.host([])
        self.assertFalse(self.w.writes)
        self.assertTrue(self.w.closed)

    def test_short_writes_and_no_retry(self):
        for fault in (1, 2):
            self.w = FakeWire(self.text)
            self.w.cut = fault
            with self.assertRaises(OSError):
                self.host(["READ", "OUT"])
            self.assertEqual(len(self.w.writes), fault)
            self.assertFalse(self.path.exists())

    def test_timeout_after_ack(self):
        self.w = FakeWire("\n".join(self.text.splitlines()[:2]))
        with self.assertRaises(TimeoutError):
            self.host(["READ", "OUT"])
        self.assertEqual(len(self.w.writes), 2)
        self.assertTrue(self.w.closed)
        self.assertFalse(self.path.exists())

    def test_missing_or_invalid_trace(self):
        lines = self.text.splitlines()
        for text in (
            "\n".join(lines[:-1]),
            self.text.replace("PROBE END", "FIXTURE END"),
            self.text + "E 2 7 1\n",
            self.text.replace("160 182 0", "160 182 1"),
            self.text.replace("E 0 80 1", "E 0 80 4"),
            self.text.replace("E 0 80 1", "E 0 80 0"),
            self.text.replace("E 1 520", "E 1 79"),
            self.text.replace("E 1 520", "E 4 520"),
            self.text.replace("PROBE RESULT", "TIMER RESULT"),
            self.text.replace("END 1 FFE0A1E0 1", "END 1 FFE0A1E0 0"),
        ):
            with self.assertRaises(ValueError):
                parse(text, "PROBE")

    def test_wrong_output_name(self):
        c = parse(self.text, "PROBE")
        for path in ("out.log", "bad.fixture.txt", "fake.probe.txt.cmd"):
            with self.assertRaises(ValueError):
                publish(c, self.path.parent / path)

    def test_good_summary_with_bad_edges(self):
        lines = self.text.splitlines()
        i = next(i for i, x in enumerate(lines) if x.startswith("E 103 "))
        chunks = lines[i].split()
        chunks[2] = str(int(chunks[2]) + 40 * 160)
        lines[i] = " ".join(chunks)
        with self.assertRaises(ValueError):
            publish(parse("\n".join(lines), "PROBE"), self.path)
        self.assertFalse(self.path.exists())

    def test_corrupt_reply_is_not_a_positive(self):
        c = parse(self.crc, "PROBE")
        with self.assertRaises(ValueError):
            c.matched()
        with self.assertRaises(ValueError):
            decode(c.times(2)[50:])
        self.assertEqual(c.result.code, -9)

    def test_absent_reply(self):
        c = parse(self.quiet, "PROBE")
        with self.assertRaises(ValueError):
            c.matched()
        self.assertEqual(c.result.code, -7)
        self.assertEqual(len(c.times(2)), 50)
        self.assertEqual(len(c.times(1)), 50)

    def test_second_attempt_forbidden(self):
        s = Session("PROBE", self.w, self.log)
        s.begin()
        s.finish()
        with self.assertRaises(RuntimeError):
            s.finish()
        with self.assertRaises(RuntimeError):
            s.begin()
        self.assertEqual(len(self.w.writes), 2)

    def test_claimed_quiet_has_later_edges(self):
        lines = self.text.splitlines()
        lines[2] = self.quiet.splitlines()[2]
        with self.assertRaisesRegex(ValueError, "later edge count"):
            publish(parse("\n".join(lines), "PROBE"), self.path)
        self.assertFalse(self.path.exists())

    def test_trace_rejects_late_measured_finish(self):
        lines = self.text.splitlines()
        lines[2] = lines[2].replace(" 6000 ", " 118000 ")
        for i, row in enumerate(lines):
            if row.startswith("E ") and int(row.split()[1]) >= 100:
                parts = row.split()
                parts[2] = str(int(parts[2]) + 112000 * 160)
                lines[i] = " ".join(parts)
        with self.assertRaisesRegex(ValueError, "capture window"):
            publish(parse("\n".join(lines), "PROBE"), self.path)
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
