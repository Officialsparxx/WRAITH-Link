# SPDX-License-Identifier: GPL-3.0-or-later
"""One isolated 200 us stimulus, sampled locally on GPIO10. No vehicle or PCM operations."""

from dataclasses import dataclass
from pathlib import Path
import argparse
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixture

IMAGE_SHA256 = "121cc975eecd11bd9b5238af2c6face6a0e3aea221c26c1e6b143f6eee2dacc3"
N, RATE, STEP_US, TOP = 384, 78125, 12.8, 2900
START = re.compile(r"PULSE READY 1 ([0-9A-F]{8})")
POINT = re.compile(r"PULSE S (0|[1-9][0-9]{0,2}) (0|[1-9][0-9]{0,3}) (0|[1-9][0-9]{0,3})")


@dataclass(frozen=True)
class Pulse:
    pre_mv: int
    raw: tuple[int, ...]
    mv: tuple[int, ...]

    @property
    def overrange(self):
        return max(self.raw) == 4095 or max(self.mv) >= TOP

    def runs(self, threshold_mv):
        result = []
        start = None
        for i, value in enumerate((*self.mv, 0)):
            if value >= threshold_mv and start is None:
                start = i
            if value < threshold_mv and start is not None:
                result.append((start, i))
                start = None
        return result

    @property
    def finding(self):
        runs = self.runs(1620)
        if max(self.mv[128:]) > 150:
            return "Residual or later activity"
        if not runs:
            return (
                "Below the local decision threshold"
                if max(self.mv) > 150
                else "No local pulse seen"
            )
        if len(runs) != 1:
            return "Multiple crossings or noise"
        first, last = runs[0]
        if not 64 <= first <= 80 or not 13 <= last - first <= 18:
            return "Unexpected duration or position"
        return "One local pulse followed by a return to idle"

    def describe(self):
        peak = (
            "Outside calibrated range or clipped"
            if self.overrange
            else f"{max(self.mv)} mV at GPIO10 (sampled)"
        )
        lines = [
            self.finding,
            f"Baseline maximum {self.pre_mv} mV. Peak indication  {peak}.",
            f"Last 256 samples reach {max(self.mv[128:])} mV. Raw maximum {max(self.raw)} of 4095.",
        ]
        runs = self.runs(1620)
        if len(runs) == 1:
            n = runs[0][1] - runs[0][0]
            lines.append(
                f"{n} consecutive samples above 1.62 V, approximately {n * STEP_US:.1f} us at the configured rate."
            )
        lines.append(
            "Local ADC screen only. Peak bus voltage, plug continuity and VPW compliance remain unverified."
        )
        return "\n".join(lines)


def parse(lines):
    if len(lines) != N + 3:
        raise ValueError("Incomplete or duplicate pulse capture")
    m = START.fullmatch(lines[0])
    if not m or lines[-1] != f"PULSE END 1 {m[1]}":
        raise ValueError("Missing or mismatched pulse session")
    header = re.fullmatch(rf"PULSE BEGIN 1 {m[1]} {RATE} {N} (0|[1-9][0-9]{{0,2}})", lines[1])
    if not header or int(header[1]) > 150:
        raise ValueError("Unexpected sampling metadata or idle voltage")
    raw, mv = [], []
    for index, line in enumerate(lines[2:-1]):
        fields = POINT.fullmatch(line)
        if not fields or int(fields[1]) != index or max(int(fields[2]), int(fields[3])) > 4095:
            raise ValueError("Missing, reordered or invalid sample")
        raw.append(int(fields[2]))
        mv.append(int(fields[3]))
    if max(mv[:64]) > int(header[1]):
        raise ValueError("Baseline inconsistent with the reported maximum")
    calibration = {}
    for key, value in zip(raw, mv):
        if calibration.setdefault(key, value) != value:
            raise ValueError("One ADC code mapped to different readings")
    return Pulse(int(header[1]), tuple(raw), tuple(mv))


def exchange(wire, log, clock=time.monotonic):
    deadline = clock() + 8
    lines = []
    while clock() < deadline:
        data = wire.read_until(b"\n", 97)
        if not data:
            continue
        if len(data) > 96 or not data.endswith(b"\n"):
            raise ValueError("Partial or oversized record")
        if not lines and not data.startswith(b"PULSE "):
            if data.startswith((b"FIXTURE ", b"LISTEN ", b"BENCH ", b"PUMP ", b"SCOPE ")):
                raise ValueError("Wrong firmware")
            continue
        line = data.removesuffix(b"\n").removesuffix(b"\r").decode("ascii")
        if not line.isprintable():
            raise ValueError("Damaged record")
        log.write(line + "\n")
        log.flush()
        if line.startswith("PULSE STOP "):
            raise ValueError("Capture aborted. Inspect the STOP record.")
        if not lines:
            m = START.fullmatch(line)
            if not m or wire.in_waiting or clock() >= deadline:
                raise ValueError("Invalid pulse startup")
            command = f"DETACHED PULSE {m[1]}\r".encode("ascii")
            if wire.write(command) != len(command):
                raise OSError("Short arm command. No retry.")
            deadline = clock() + 5
        elif line.startswith("PULSE READY ") or not line.startswith("PULSE "):
            raise ValueError("Restart or unexpected output")
        lines.append(line)
        if line.startswith("PULSE END ") or len(lines) >= N + 3:
            if wire.in_waiting or clock() >= deadline:
                raise ValueError("Late or trailing records")
            return parse(lines)
    raise TimeoutError("No complete pulse result. No retry.")


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--review", type=Path, help="review a saved pulse transcript offline")
    modes.add_argument("--check-image", type=Path, help="verify the RAM image offline")
    modes.add_argument(
        "--detached",
        nargs=2,
        metavar=("IMAGE", "PORT"),
        help="interactive isolated board only, no vehicle",
    )
    args = p.parse_args()
    if args.review:
        with args.review.open("rb") as stream:
            text = stream.read(32769)
        if len(text) > 32768:
            raise ValueError("Log too large")
        result = parse(text.decode("ascii").replace("\r\n", "\n").removesuffix("\n").split("\n"))
    elif args.detached:
        result = fixture.detached(
            Path(args.detached[0]),
            args.detached[1],
            expected=IMAGE_SHA256,
            stem="pulse",
            operation=exchange,
        )
    elif args.check_image:
        fixture.validate_image(args.check_image, IMAGE_SHA256)
        print("Pinned ADC pulse image verified offline. No electrical test.")
        return 0
    else:
        p.print_help()
        return 0
    print(result.describe())
    return 0  # successful processing of a capture, never electrical approval


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError, OSError, ImportError, ValueError, RuntimeError) as exc:
        print("Stopped. No retry.", exc, file=sys.stderr)
        sys.exit(2)
