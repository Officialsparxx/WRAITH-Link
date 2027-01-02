# SPDX-License-Identifier: GPL-3.0-or-later
"""Check operator prompts and logging with an in-process mock USB transport."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import native
from check_snapshot import Wire
from record import new_record
from snapshot_log import verify_pair
from frames import load


class Mock(Wire):
    def __init__(self, text, events):
        super().__init__(text)
        self.events = events

    def open(self):
        assert self.port == "COM4" and self.dtr is False and self.rts is False
        self.events.append("opened")

    def close(self):
        self.events.append("closed")


class Operator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = TemporaryDirectory()
        cls.exe = native.build(Path(cls.work.name))

    @classmethod
    def tearDownClass(cls):
        cls.work.cleanup()

    def run_mock(self, case="valid", cap=17, step=1, answer=None, change=False, cut=False):
        self.events = []
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        text, _ = native.run(self.exe, case, step, cap)
        if cut:
            text = text[: text.index("SNAP RESULT 1 FFFE4747 4")]
        self.peer = Mock(text, self.events)
        answers = iter([answer if answer is not None else f"READ {cap}", "HOLD", "OUT"])

        def ask(prompt):
            assert "closed" not in self.events
            if not self.events[-1] == "HOLD" and "READ" in prompt:
                assert not self.peer.writes
            result = next(answers)
            self.events.append(result)
            if result == "^C":
                raise KeyboardInterrupt
            return result

        identity = ("COM4", 0x1A86, 0x55D3, "port", None)
        loader = NS(
            serial=NS(Serial=lambda **kw: self.peer),
            run_image=lambda w, b: self.events.append("loaded"),
        )
        with redirect_stdout(StringIO()):
            return new_record(
                loader,
                b"",
                identity,
                cap,
                self.folder,
                "Mock only",
                ask,
                get_bridge=lambda _: None if change else identity,
            )

    def test_good(self):
        for cap in (3, 17):
            path = self.run_mock(cap=cap)
            self.assertEqual(len(load(path)), cap)
            self.assertEqual(len(verify_pair(path.with_suffix(".log"))), cap)
            self.assertEqual(
                self.events, ["opened", "loaded", f"READ {cap}", "HOLD", "OUT", "closed"]
            )
            self.assertEqual(len(self.peer.writes), 2 * cap + 1)

    def test_fault(self):
        for case in ("silent", "crc", "no_echo", "idle"):
            with self.assertRaises(ValueError):
                self.run_mock(case, step=6)
            self.assertEqual(self.events[-2:], ["OUT", "closed"])
            self.assertEqual(len(load(next(self.folder.glob("*.tsv")))), 5)
            self.assertLessEqual(len(self.peer.writes), 13)

    def test_unplugged(self):
        with self.assertRaises(OSError):
            self.run_mock(cut=True)
        self.assertEqual(self.events[-2:], ["OUT", "closed"])
        self.assertEqual(len(load(next(self.folder.glob("*.tsv")))), 3)
        self.assertEqual(len(self.peer.writes), 9)

    def test_wrong_usb(self):
        with self.assertRaises(ValueError):
            self.run_mock(change=True)
        self.assertFalse(self.events)

    def test_cancel(self):
        for command in ("", "READ", "READ 3", "0100", "^C"):
            with self.assertRaises((ValueError, KeyboardInterrupt)):
                self.run_mock(answer=command)
            self.assertEqual(self.events[-2:], ["OUT", "closed"])
            self.assertFalse(self.peer.writes)
            self.assertFalse(list(self.folder.glob("*.tsv")))

    def test_failed_startup(self):
        with self.assertRaises(ValueError):
            self.run_mock(case="startup")
        self.assertEqual(self.events, ["opened", "loaded", "closed"])
        self.assertFalse(self.peer.writes)


if __name__ == "__main__":
    unittest.main()
