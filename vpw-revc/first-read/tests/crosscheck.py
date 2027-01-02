# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline comparison with python-OBD 0.7.3. Never calls obd.OBD or opens a serial port."""

from pathlib import Path
import argparse
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from trace_review import load, records
import obd
from obd.protocols.protocol_legacy import SAE_J1850_VPW


def independent(frame):
    if obd.__version__ != "0.7.3":
        raise ValueError("Requires python-OBD 0.7.3")
    if (
        len(frame) != 10
        or frame[:5] != bytes.fromhex("48 6B 10 41 00")
        or records.j1850(frame[:-1]) != frame[-1]
    ):
        raise ValueError("Not an intact support reply")
    lines = [frame.hex(" ").upper()]
    protocol = SAE_J1850_VPW(lines)
    decoded = obd.commands.PIDS_A(protocol(lines))
    if decoded.is_null() or len(list(decoded.value)) != 32:
        raise ValueError("No four-byte support mask from python-OBD")
    return tuple(f"{i:02X}" for i, value in enumerate(decoded.value, 1) if value)


def verify(path):
    name = path.name.lower()
    if not name.endswith((".probe.log", ".fixture.log")):
        raise ValueError("Select one full .probe.log or .fixture.log, never a two-line summary")
    kind = "PROBE" if name.endswith(".probe.log") else "FIXTURE"
    capture = load(path, kind)
    if capture.result.code != 2:
        print(path.name, "No validated PID support reply. No data passed to the client.")
        return
    frame = capture.matched()
    supported = independent(frame)
    if supported != capture.result.pids:
        raise ValueError("Support masks disagree")
    print(path.name, "python-OBD agrees with the saved response", " ".join(supported) or "empty")


def selftest():
    for mask in [0, 0xFFFFFFFF, 0x08108000] + [1 << i for i in range(32)]:
        expected = tuple(f"{i:02X}" for i in range(1, 33) if (mask >> (32 - i)) & 1)
        frame = bytes.fromhex("486B104100") + mask.to_bytes(4, "big")
        frame += bytes([records.j1850(frame)])
        if independent(frame) != expected:
            raise ValueError(f"Mask mismatch {mask:08X}")
    print("python-OBD VPW decoder passed 35 independent mask checks. Synthetic data only.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("paths", type=Path, nargs="*")
    args = p.parse_args()
    selftest()
    for path in args.paths:
        verify(path)
