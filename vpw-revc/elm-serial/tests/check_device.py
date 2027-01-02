# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the actual Rev C RX UART application with fake timing and pins."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "firmware" / "main"
sys.path.insert(0, str(HERE.parent))
import receiver


def build(tmp):
    main = (SOURCE / "main.c").read_text()
    for include in re.findall(r'#include "([^"]+)"', main):
        if include == "monitor.h":
            continue
        dest = tmp / include
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("/* replaced by forced device_stubs.h */\n")
    for filename in ("main.c", "monitor.h", "elm.h"):
        shutil.copyfile(SOURCE / filename, tmp / filename)
    exe = tmp / ("mock.exe" if os.name == "nt" else "mock")
    cc = [os.environ["ZIG"], "cc"] if os.getenv("ZIG") else [os.getenv("CC", "cc")]
    subprocess.run(
        [
            *cc,
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O2",
            "-include",
            str(HERE / "device_stubs.h"),
            "main.c",
            "-o",
            str(exe),
        ],
        cwd=tmp,
        check=True,
    )
    return exe


def check(exe, case):
    r = subprocess.run([str(exe), case], timeout=4, capture_output=True)
    assert r.returncode == 0, (case, r.stderr, r.stdout)
    lines = r.stdout.replace(b"\r\n", b"\n") if os.name == "nt" else r.stdout
    banner = receiver.BANNER + b"\r>"
    expected = [
        b"UART ATZ\r" + banner if case != "timeout" else b"UART ?\r>",
        b"UART ATI\r" + banner,
        b"UART ATE0\rOK\r>",
    ] + [b"UART OK\r>"] * 4
    if case in ("ok", "timeout"):
        expected += [b"FRAME 48 6B 10 41 00 08 10 80 00 BB\r"]
    stop = b"BUFFER FULL" if case == "full" else b"STOPPED"
    expected += [
        b"UART " + stop + b"\r>",
        b"UART UNABLE TO CONNECT\r>",
        b"UART OK\r>",
        b"UART " + banner,
        b"UART ATI\r" + banner,
    ]
    assert lines == b"\n".join(expected) + b"\n", (case, lines, expected)
    if case == "ok":
        print("Synthetic GPIO10 through main.c with stubbed UART and CPU clock")
        for row in expected:
            print(row.decode().replace("\r", r"\r"))
    print(case, "passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        program = build(Path(folder))
        for case in ("ok", "quiet", "badcrc", "gap", "full", "timeout"):
            check(program, case)
