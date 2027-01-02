# SPDX-License-Identifier: GPL-3.0-or-later
"""Run unmodified ELMduino 3.5.0 against the command parser via an in-memory Stream.

Argument: local ELMduino src directory, revision 6e8b4e17e852a949222355c5d84c344ebd907fa4.
Uses Zig 0.13.0. No downloads, ports, device access or USB libraries.
"""

from pathlib import Path
import argparse
import hashlib
import os
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
CLIENT = {
    "ELMduino.cpp": "67fb434fde212d729f7ebf946f1aebd3988b0ed647f096a29cb02f63ae7b4e35",
    "ELMduino.h": "be13db7b4aeec83df9eee6671e1087b90dfc999463fe36d9a45045a7933eeb4d",
}


def replay(source: Path, directory: Path):
    # Normalize line endings and isolate the two upstream files from Arduino
    # platform headers. Neither the library nor the bridge sees a real serial API.
    for filename, expected in CLIENT.items():
        data = (source / filename).read_text(encoding="utf-8").rstrip("\n").encode("utf-8")
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Unrecognized client source {filename}")
        (directory / filename).write_bytes(data + b"\n")
    zig = os.environ.get("ZIG", "zig")

    def build(*args):
        subprocess.run([zig, *args], check=True, cwd=directory, timeout=120)

    flags = [
        "c++",
        "-std=c++17",
        "-O2",
        "-fno-rtti",
        "-fno-exceptions",
        "-I",
        HERE,
        "-I",
        directory,
        "-c",
    ]
    # The upstream 16-bit overflow guard is always false on a 64-bit host.
    build(
        *flags, "-Wno-tautological-constant-out-of-range-compare", "ELMduino.cpp", "-o", "client.o"
    )
    build(*flags, HERE / "drive.cpp", "-o", "drive.o")
    for name in ("rx", "rx-vbat", "sim", "sim-vbat"):
        options = []
        if name.startswith("sim"):
            options.append("-DWL_TEST_PEER=1")
        if name.endswith("-vbat"):
            options.append("-DWL_BENCH_VBAT=1")
        build(
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O2",
            "-I",
            HERE.parent,
            *options,
            "-c",
            HERE / "bridge.c",
            "-o",
            f"{name}.o",
        )
        exe = directory / (name + (".exe" if os.name == "nt" else ""))
        build("cc", f"{name}.o", "client.o", "drive.o", "-o", exe)
        subprocess.run([exe], cwd=directory, check=True, timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="wl-elmduino-") as scratch:
        replay(args.source, Path(scratch))
