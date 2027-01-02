# SPDX-License-Identifier: GPL-3.0-or-later
"""Native build of snapshot.c. Register and UART calls terminate at board_stub.h."""

import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from build_snapshot import stage


def build(tmp):
    stage(tmp, stub=HERE / "board_stub.h")
    exe = tmp / ("board.exe" if os.name == "nt" else "board")
    cc = [os.environ["ZIG"], "cc"] if os.getenv("ZIG") else [os.environ.get("CC", "cc")]
    subprocess.run(
        [*cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", "snapshot.c", "-o", str(exe)],
        cwd=tmp / "main",
        check=True,
    )
    return exe


def run(exe, scenario, at=1, limit=17):
    result = subprocess.run(
        [exe, scenario, str(at), str(limit)], text=True, capture_output=True, timeout=5
    )
    m = re.fullmatch(r"attempts (\d+) pulses (\d+) pumps (\d+) commands (\d+)\n", result.stderr)
    if result.returncode or not m:
        raise AssertionError((scenario, at, result.returncode, result.stdout[-160:], result.stderr))
    return result.stdout, tuple(map(int, m.groups()))


def cases(exe):
    total = 0
    for cap in (3, 17):
        for good in ("valid", "measured"):
            text, stats = run(exe, good, 1, cap)
            assert stats == (cap, cap * 25, cap, cap * 2 + 1), (good, stats, text[-220:])
            assert "SNAP DONE" in text and "SNAP STOP" not in text
            yield (good, 1, cap, text, cap)
            total += 1
    for case in "startup tick clock timer high sender tag cap other elm timeout extra0".split():
        text, stats = run(exe, case)
        assert stats[:3] == (0, 0, 0) and "SNAP STOP " in text, (case, stats)
        yield (case, 1, 17, text, 0)
        total += 1
    before = (
        "idle repeat wrong lost late_ack runt extra1 extra2 quiet_busy warm_busy refused".split()
    )
    during = "no_echo collision gap".split()
    after = "silent crc source service pid short long early late stuck sof symbol".split()
    for at in (1, 2, 8, 17):
        for case in before + during + after + (["motion"] if at in (1, 8) else []):
            text, stats = run(exe, case, at)
            attempts = at - 1 + int(case not in before)
            pulses = (at - 1) * 25 + (
                0 if case in before else 2 if case == "gap" else 1 if case in during else 25
            )
            assert stats[:2] == (attempts, pulses), (at, case, stats, text[-250:])
            assert "SNAP STOP " in text and "SNAP DONE " not in text
            yield (case, at, 17, text, at if case == "motion" else at - 1)
            total += 1
    print("Native S3 application with stubbed hardware passed", total, "cases. No port access.")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="wl-native-") as d:
        peer = build(Path(d))
        for _ in cases(peer):
            pass
