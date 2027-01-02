# SPDX-License-Identifier: GPL-3.0-or-later
"""Input-only Rev C ADC window. Offline by default. No connection to WRAITH or ELM."""

from dataclasses import dataclass
from pathlib import Path
import argparse
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixture
from records import j1850

IMAGE_SHA256 = "da2de680a2c654afa496804ec36033a0789bea0c38b72119b74879a1cb4293df"
RATE, WAIT, N, PRE, LIMIT = 78125, 2343750, 2048, 128, 65536
MARK, DECISION = 800, 1620  # local GPIO10 millivolts, not bus volts
START = re.compile(r"SCOPE READY 1 ([0-9A-F]{8}) 78125 ([1-9][0-9]{0,3}) 2343750")
UINT = r" (0|[1-9][0-9]{0,6})"
POINT = re.compile("SCOPE S" + UINT * 3)


def runs(mv, threshold):
    """Half-open sample-index runs. Report whether the signal begins high."""
    out, a = [], 0
    for i in range(1, len(mv) + 1):
        state = mv[a] >= threshold
        if i == len(mv) or state != (mv[i] >= threshold):
            out.append((a, i, state))
            a = i
    return out


def candidates(mv):
    """Only complete, CRC-consistent candidates. Never remove spikes or repair bits.

    Nominal sample period 12.8 us. Each measured width can be off by up to
    one period before any analog error. Require the entire +/- one sample
    interval to fit one J1850 RX bin. 4..6 short, 9..11 long, 14..17 SOF.
    Data begins with a passive symbol. 23+ low samples qualify IFS, 20+ EOF.
    """
    spans = runs(mv, DECISION)
    for j, (start, end, high) in enumerate(spans):
        if not high or not j or not 14 <= end - start <= 17 or start - spans[j - 1][0] < 23:
            continue
        data, byte, count = bytearray(), 0, 0
        for a, b, active in spans[j + 1 :]:
            width = b - a
            if not active and width >= 20:
                if count % 8 == 0 and 2 <= len(data) <= 12 and j1850(data[:-1]) == data[-1]:
                    yield (start, bytes(data))
                break
            if count == 96 or not (4 <= width <= 6 or 9 <= width <= 11):
                break
            bit = (width <= 6) == active
            byte = ((byte << 1) | bit) & 255
            count += 1
            if count % 8 == 0:
                data.append(byte)


@dataclass(frozen=True)
class Scope:
    count: int
    trigger: int | None
    raw: tuple[int, ...]
    mv: tuple[int, ...]

    @property
    def overrange(self):
        return max(self.raw) == 4095 or max(self.mv) >= 2900

    @property
    def frames(self):
        return tuple(candidates(self.mv)) if self.trigger is not None else ()

    def describe(self):
        peak = "outside characterized range or clipped" if self.overrange else f"{max(self.mv)} mV"
        if self.trigger is None:
            summary = "No qualifying pair after the 128-sample history filled during 30 s."
            if max(self.mv) >= MARK:
                summary += " Excursions were present during initial history or as isolated samples."
            lines = [summary, f"Maximum sampled GPIO10 indication {peak}."]
        else:
            lines = [
                f"Local trigger at sample {self.trigger}. Window peak {peak}.",
                "The first of two readings at or above 800 mV is at index 128 or earlier if already high.",
            ]
            for threshold in (MARK, DECISION):
                intervals = runs(self.mv, threshold)
                lines.append(
                    f"{len(intervals) - 1} crossings at {threshold} mV. "
                    f"Input starts {'high' if intervals[0][2] else 'low'}."
                )
            if self.frames:
                for position, data in self.frames:
                    lines.append(
                        f"CRC-consistent candidate at window index {position}  {data.hex(' ').upper()}"
                    )
            else:
                lines.append("No unambiguous complete CRC-consistent VPW candidate at 1.62 V.")
        lines.append(
            "Input-only GPIO10 ADC evidence. No plug voltage, source identity or communication verified."
        )
        return "\n".join(lines)


def parse(lines):
    if len(lines) not in (3, N + 3):
        raise ValueError("Missing samples or multiple windows")
    m = START.fullmatch(lines[0])
    if not m or int(m[2]) >= 4095 or lines[-1] != f"SCOPE END 1 {m[1]}":
        raise ValueError("Invalid rate, threshold or scope session")
    tag, threshold = m[1], int(m[2])
    calibration = {}

    def check(code, mv):
        if (
            max(code, mv) > 4095
            or (code >= threshold) != (mv >= MARK)
            or calibration.setdefault(code, mv) != mv
        ):
            raise ValueError("Invalid or inconsistent ADC readings")

    if len(lines) == 3:
        quiet = re.fullmatch(f"SCOPE QUIET 1 {tag} {WAIT}" + UINT * 2, lines[1])
        if not quiet:
            raise ValueError("Missing explicit timeout summary")
        code, mv = map(int, quiet.groups())
        check(code, mv)
        return Scope(WAIT, None, (code,), (mv,))
    window = re.fullmatch(f"SCOPE WINDOW 1 {tag}" + UINT * 2 + f" {N}", lines[1])
    if not window:
        raise ValueError("Invalid window header")
    trigger, total = map(int, window.groups())
    if not PRE <= trigger <= WAIT - 2 or total != trigger + N - PRE:
        raise ValueError("Impossible trigger time or window length")
    raw, mv = [], []
    for i, line in enumerate(lines[2:-1]):
        point = POINT.fullmatch(line)
        if not point or int(point[1]) != i:
            raise ValueError("Missing, malformed or reordered point")
        code, value = int(point[2]), int(point[3])
        check(code, value)
        raw.append(code)
        mv.append(value)
    if min(raw[PRE : PRE + 2]) < threshold:
        raise ValueError("Missing trigger")
    for i in range(max(0, 2 * PRE - trigger), PRE):
        if min(raw[i : i + 2]) >= threshold:
            raise ValueError("Earlier trigger in saved history")
    return Scope(total, trigger, tuple(raw), tuple(mv))


def capture(wire, log, clock=time.monotonic):
    """Read only. The RAM image has no command parser, re-arm or SEND control."""
    deadline, lines = clock() + 8, []
    while clock() < deadline:
        data = wire.read_until(b"\n", 97)
        if not data:
            continue
        if len(data) > 96 or not data.endswith(b"\n"):
            raise ValueError("Partial or oversized line")
        if not lines and not data.startswith(b"SCOPE "):
            if data.startswith((b"FIXTURE ", b"LISTEN ", b"PULSE ", b"BENCH ", b"PUMP ")):
                raise ValueError("Unexpected firmware")
            continue
        line = data.removesuffix(b"\n").removesuffix(b"\r").decode("ascii")
        if not line.isprintable() or not line.startswith("SCOPE "):
            raise ValueError("Damaged record")
        log.write(line + "\n")
        if line.startswith("SCOPE STOP "):
            raise ValueError("Scope stopped before a complete result")
        if not lines:
            if not START.fullmatch(line) or clock() >= deadline:
                raise ValueError("Invalid scope startup")
            deadline = clock() + 41
        elif line.startswith("SCOPE READY "):
            raise ValueError("Restarted")
        lines.append(line)
        if line.startswith("SCOPE END ") or len(lines) >= N + 3:
            if wire.in_waiting or clock() >= deadline:
                raise ValueError("Late or trailing data")
            return parse(lines)
    raise TimeoutError("Missing ADC result. No retry.")


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--review", type=Path, help="review one *.scope.txt file offline")
    modes.add_argument("--check-image", type=Path, help="verify image offline")
    modes.add_argument(
        "--detached", nargs=2, metavar=("IMAGE", "PORT"), help="isolated input-only bench capture"
    )
    args = p.parse_args()
    if args.review:
        with args.review.open("rb") as f:
            data = f.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("File too large")
        result = parse(data.decode("ascii").replace("\r\n", "\n").removesuffix("\n").split("\n"))
    elif args.check_image:
        fixture.validate_image(args.check_image, IMAGE_SHA256)
        print("Pinned passive ADC image verified offline. No electrical test.")
        return 0
    elif args.detached:
        result = fixture.detached(
            Path(args.detached[0]),
            args.detached[1],
            expected=IMAGE_SHA256,
            stem="scope",
            operation=capture,
        )
    else:
        p.print_help()
        return 0
    print(result.describe())
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError, ImportError, ValueError, OSError, RuntimeError) as exc:
        print("Stopped. No retry.", exc, file=sys.stderr)
        sys.exit(2)
