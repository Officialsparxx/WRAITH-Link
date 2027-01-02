# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the real state machine with fake low-level hardware. This file never opens a port."""

from pathlib import Path
from io import StringIO
import argparse
import os
import sys
import tempfile
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import session
from trace_review import parse, records


class Wire:
    def __init__(self, lines):
        self.lines = list(lines)
        self.in_waiting = 0
        self.writes = []

    def read_until(self, end, length):
        return (self.lines.pop(0) + "\r\n").encode()

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def flush(self):
        pass


def play(text, kind):
    wire = Wire(text.splitlines())
    log = StringIO()
    run = session.Session(kind, wire, log)
    run.begin()
    result = run.finish()
    assert len(wire.writes) == 2 and wire.writes[0].startswith(
        session.PROFILES[kind].select.encode()
    )
    assert wire.writes[1].startswith(b"ONE PID00 ") and not wire.lines
    try:
        run.finish()
    except RuntimeError:
        pass
    else:
        raise AssertionError("Rearmed")
    assert len(wire.writes) == 2
    return result


def build(temp, kind):
    firmware = HERE.parent / "firmware/main"
    common = HERE.parents[1] / "pid00-fixture/firmware/main"
    shutil.copyfile(firmware / "first.c", temp / "first.c")
    shutil.copyfile(firmware / "select_board.h", temp / "select_board.h")
    shutil.copyfile(firmware / "trace.h", temp / "trace.h")
    for filename in ("run.h", "pid00.h"):
        shutil.copyfile(common / filename, temp / filename)
    shutil.copyfile(HERE / "board_stub.h", temp / "board.h")
    (temp / "idle.h").write_text("/* Stubbed in board.h */\n")
    exe = temp / (kind + (".exe" if os.name == "nt" else ""))
    role = "-DWL_BENCH" if kind == "FIXTURE" else "-DWL_PROBE"
    cc = [os.environ["ZIG"], "cc"] if os.getenv("ZIG") else [os.environ.get("CC", "cc")]
    subprocess.run(
        [*cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", role, "first.c", "-o", str(exe)],
        check=True,
        cwd=temp,
    )
    return exe


def run(exe, fault, sent):
    return subprocess.run(
        [exe, fault, str(sent)], text=True, capture_output=True, timeout=4, check=True
    ).stdout


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--samples", type=Path)
    args = p.parse_args()
    before = "startup tick clock timer high sender tag timeout short1 short2 other app pid wrong repeat blank extra1 extra2 slow idle".split()
    outcomes = {
        "quiet_busy": (0, -1),
        "warm_busy": (0, -1),
        "refused": (0, -6),
        "no_echo": (1, -2),
        "collision": (1, -3),
        "quiet": (25, -7),
        "crc": (25, -9),
        "match": (25, 2),
        "early": (25, -8),
    }
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for kind in ("FIXTURE", "PROBE"):
            exe = build(folder, kind)
            for name in before:
                raw = run(exe, name, 0)
                assert kind + " STOP " in raw and " RESULT " not in raw, (kind, name, raw)
            for name, (count, code) in outcomes.items():
                raw = run(exe, name, count)
                result = play(raw, kind)
                assert result.result.code == code, (name, result)
                assert result == parse(raw, kind)
                if count == 25:
                    result.request()
                if code == 2:
                    assert result.matched() == bytes.fromhex("48 6B 10 41 00 08 10 80 00 BB")
                    assert result.result.pids == ("05", "0C", "11")
                if args.samples:
                    args.samples.mkdir(exist_ok=True, parents=True)
                    prefix = args.samples / ("synthetic-" + name + "." + kind.lower())
                    Path(str(prefix) + ".log").write_text(raw, encoding="ascii")
                    Path(str(prefix) + ".txt").write_text(
                        result.first + "\n" + result.last + "\n", encoding="ascii"
                    )
            print(
                kind,
                len(before),
                "pre-arm stops and",
                len(outcomes),
                "single-attempt outcomes passed",
            )
    assert records.j1850(records.QUERY[:-1]) == records.QUERY[-1]


if __name__ == "__main__":
    main()
