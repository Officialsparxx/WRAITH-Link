# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicitly synthetic, in-memory examples for reader tests."""

from pathlib import Path
import argparse
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frames import HEADER, PLAN, Pair, checked, load, request, widths

# Values chosen for decoder coverage. No real vehicle data is used.
DATA = "0000 3D 17 63 3C 0000 00 00 80 7D 83 0100 03 5AFF 58FF 01 00076500".split()


def sample(i, data):
    channel = PLAN[i - 1]
    tx = request(channel)
    rx = checked(bytes((0x48, 0x6B, 0x10, 0x41, channel.pid)) + bytes.fromhex(data))
    release = sum(widths(tx)) + 6
    return Pair(i, tx, rx, release, release + 12800 + i * 8, 7).validate()


def examples():
    for name, payloads in (
        ("short", DATA[:3]),
        ("all", DATA),
        ("status", DATA[:13] + ["2B80", "C4A0", "02", "8207E520"]),
    ):
        pairs = tuple(sample(i, data) for i, data in enumerate(payloads, 1))
        yield "synthetic-" + name + ".snapshot.tsv", pairs


def export(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, pairs in examples():
        path = directory / name
        raw = (HEADER + "".join(pair.line() for pair in pairs)).encode("ascii")
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(raw)
        if load(path) != pairs:
            raise ValueError("Example already exists with different content")
        print("Synthetic only", path.name, len(pairs))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    export(p.parse_args().directory)
