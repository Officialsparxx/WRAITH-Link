# SPDX-License-Identifier: GPL-3.0-or-later
"""Strict PID00 fixture v1 output parsing. No serial imports or device access."""

from dataclasses import dataclass
import re

ERRORS = {
    -1: "Observed activity, stopped",
    -2: "No initial electrical echo",
    -3: "Unexpected transition or failed release",
    -4: "Echo width out of bounds",
    -5: "Missed polling deadline",
    -6: "Timer or SEND check failed",
    -7: "Local echo only, no later transitions",
    -8: "Later activity without a matching reply",
    -9: "No matching reply, checksum error observed",
    -10: "Incomplete frame at deadline",
    -11: "One-shot or request check failed",
    -12: "Receive input held high",
}
QUERY = bytes.fromhex("68 6A F1 01 00 17")
READY = re.compile(r"FIXTURE READY 1 ([0-9A-F]{8}) (0|[1-9][0-9]{0,2})")
FIELD = r" (0|[1-9][0-9]{0,5})"
RESULT = re.compile(
    r"FIXTURE RESULT 1 ([0-9A-F]{8}) (2|-[1-9]|-1[0-2])" + FIELD * 8 + r" (-|[0-9A-F]{20})"
)


def j1850(data):
    value = 255
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = ((value << 1) ^ (0x1D if value & 0x80 else 0)) & 255
    return value ^ 255


@dataclass(frozen=True)
class Outcome:
    code: int
    message: str
    pids: tuple[str, ...] = ()


def ready(line):
    match = READY.fullmatch(line)
    if not match or int(match[2]) > 150:
        raise ValueError("Missing, invalid or elevated fixture startup record")
    return match[1]


def verify(first, last):
    """Validate a detached fixture result. No result authorizes a vehicle connection."""
    tag = ready(first)
    m = RESULT.fullmatch(last)
    if not m or m[1] != tag:
        raise ValueError("Missing, malformed or mismatched fixture result")
    code, count, echo, released, edges, started, discarded, bad, gap = map(int, m.groups()[1:10])
    raw = m[11]
    if (
        count > 25
        or echo > 2 * count
        or released > 4766
        or edges > 124744
        or started >= 124744
        or bad > discarded
        or discarded > edges
        or (not echo and released)
        or (started and not edges)
    ):
        raise ValueError("Inconsistent fixture counters")
    if code in (2, -7, -8, -9, -10, -12):
        if count != 25 or echo != 50 or not 4744 <= released <= 4766 or not 1 <= gap <= 24:
            raise ValueError("Missing complete, timely echo and release")
    if code != 2:
        if (
            raw != "-"
            or (code == -7 and (edges or started or discarded or bad))
            or (code in (-8, -9, -10, -12) and not edges)
            or (code == -9 and not bad)
        ):
            raise ValueError("Inconsistent failure record")
        return Outcome(code, ERRORS[code])
    if raw == "-" or edges < 82 or started < released + 281:
        raise ValueError("Missing or early independent frame")
    frame = bytes.fromhex(raw)
    if frame[:5] != bytes.fromhex("48 6B 10 41 00") or j1850(frame[:-1]) != frame[-1]:
        raise ValueError("Wrong response header, service, PID or checksum")
    # Even the shortest pulses decoding to the supplied bits must fit before
    # the receive deadline, including the minimum final quiet interval.
    minimum = 164 + 240
    for byte in frame:
        for i in range(7, -1, -1):
            short = bool(byte & (1 << i)) == (i % 2 == 0)
            minimum += 35 if short else 97
    if started + minimum >= 124744:
        raise ValueError("Frame cannot have finished within the capture window")
    mask = int.from_bytes(frame[5:9], "big")
    pids = tuple(f"{i:02X}" for i in range(1, 33) if mask & (1 << (32 - i)))
    return Outcome(2, "Matching PID 00 frame from source 10 on isolated fixture", pids)


def review(text):
    if len(text) > 512 or not text.isascii():
        raise ValueError("Invalid fixture transcript size or encoding")
    lines = text.replace("\r\n", "\n").removesuffix("\n").split("\n")
    if len(lines) != 2 or any("\r" in x for x in lines):
        raise ValueError("Expected exactly one READY and one RESULT")
    return verify(*lines)
