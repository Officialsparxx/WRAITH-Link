# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure file review for a single confirmed-code response fragment. Does not open ports."""

from pathlib import Path
from dataclasses import dataclass
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "snapshot"))
from frames import check, checked, hx, min_rx, widths
from snapshot_log import HEX, DEC, LIMIT, match
from trace_review import decode, transitions

QUERY = checked(bytes.fromhex("68 6A F1 03"))
NOMINAL = sum(widths(QUERY))
HEADER = "index\ttx_hex\trx_hex\techo_release_us\treply_start_us\tmax_poll_gap_us\n"
MAX_LOG = 32768


def ready(line):
    tag, mv = match("CODES READY 1 " + HEX + " " + DEC, line, "code reader startup")
    check(int(mv) <= 150, "Elevated startup")
    return tag


def check_idle(tag, line):
    challenge, mv = match("CODES CHECK 1 " + tag + " " + HEX + " " + DEC, line, "code reader check")
    check(int(mv) <= 150, "Elevated idle")
    return challenge


def trace_header(tag, line):
    freq, n, lost = map(int, match(f"CODES TRACE 1 {tag}" + (" " + DEC) * 3, line, "trace header"))
    check(freq in (80, 160, 240) and n <= LIMIT and not lost, "Bad clock or dropped edges")
    return freq, n


def decode_slots(frame):
    check(
        len(frame) == 11 and frame[:4] == bytes.fromhex("48 6B 10 43"),
        "Need 3 slots from source 10",
    )
    check(frame == checked(frame[:-1]), "Bad response CRC")
    result = []
    for j in (4, 6, 8):
        value = int.from_bytes(frame[j : j + 2], "big")
        if not value:
            check(not any(frame[j:10]), "Nonzero code after padding")
            break
        code = f"{'PCBU'[value >> 14]}{value & 0x3FFF:04X}"
        check(code not in result, "Duplicate code")
        result.append(code)
    return tuple(result)


@dataclass(frozen=True)
class Fragment:
    rx: bytes
    release: int
    start: int
    gap: int

    @property
    def codes(self):
        return decode_slots(self.rx)

    def validate(self):
        check(QUERY == bytes.fromhex("686AF103CD") and NOMINAL == 4104, "Unexpected query")
        decode_slots(self.rx)
        check(
            NOMINAL <= self.release <= NOMINAL + 22 and self.start >= self.release + 281,
            "Bad release or response gap",
        )
        check(self.start + min_rx(self.rx) + 240 < NOMINAL + 120000, "Reply outside receive window")
        check(1 <= self.gap <= 24, "Polling gap too large")
        return self

    def line(self):
        self.validate()
        return f"1\t{hx(QUERY)}\t{hx(self.rx)}\t{self.release}\t{self.start}\t{self.gap}\n"

    def as_bytes(self):
        return (HEADER + self.line()).encode("ascii")


def parse(data):
    check(
        0 < len(data) <= 256 and data.startswith(HEADER.encode("ascii")), "Wrong code result header"
    )
    pattern = r"1\t686AF103CD\t([0-9A-F]{22})\t([1-9][0-9]{3})\t([1-9][0-9]{3,5})\t([1-9][0-9]?)\n"
    rx, release, start, gap = match(
        pattern, data[len(HEADER) :].decode("ascii"), "single Mode 03 row"
    )
    return Fragment(bytes.fromhex(rx), int(release), int(start), int(gap)).validate()


def review(data):
    check(0 < len(data) <= MAX_LOG and data.endswith(b"\n"), "Missing or oversized log")
    lines = data.decode("ascii").split("\n")[:-1]
    check(
        5 <= len(lines) <= LIMIT + 5 and all(x.isprintable() and 0 < len(x) <= 192 for x in lines),
        "Malformed log",
    )
    tag = ready(lines[0])
    check_idle(tag, lines[1])
    fields = match(
        f"CODES RESULT 1 {tag} " + r"(2|-[1-9]|-1[0-2])" + (" " + DEC) * 8 + r" (-|[0-9A-F]{22})",
        lines[2],
        "code result",
    )
    code, fired, local, release, later, start, discarded, crc_errors, gap = map(int, fields[:-1])
    freq, n = trace_header(tag, lines[3])
    check(
        len(lines) == 5 + n and lines[-1] == f"CODES END 1 {tag} 1",
        "Wrong length or missing inhibit",
    )
    if code != 2:
        from records import ERRORS

        raise ValueError(f"Code read stopped ({code}). {ERRORS[code]}")
    check((fired, local, later, discarded, crc_errors) == (21, 42, 90, 0, 0), "Unexpected counters")
    result = Fragment(bytes.fromhex(fields[-1]), release, start, gap).validate()
    ticks = []
    prev_time, prev_state = -1, 0
    for j, line in enumerate(lines[4:-1]):
        t, state = map(int, match(f"E {j} " + DEC + " ([0-3])", line, "edge"))
        check(prev_time < t < freq * 130000 and prev_state != state, "Duplicate or late sample")
        ticks.append((t, state))
        prev_time, prev_state = t, state
    check(prev_state == 0, "Final pins active")
    tx = transitions(ticks, 1, freq)
    listen = transitions(ticks, 2, freq)
    check(len(tx) == 42 and len(listen) == 132, "Wrong number of digital transitions")
    echo, reply = listen[:42], listen[42:]
    for side in (tx, echo):
        check(decode(side) == QUERY, "Request bytes disagree")
        for a, b, width in zip(side, side[1:], widths(QUERY)):
            lo, hi = {200: (182, 218), 64: (49, 79), 128: (112, 145)}[width]
            check(lo <= b - a <= hi, "Bad local pulse width")
    check(
        tx[0] <= 22 and echo[0] <= 25 and all(-2 <= b - a <= 24 for a, b in zip(tx, echo)),
        "Echo misaligned",
    )
    check(abs(echo[-1] - release) <= 3 and abs(reply[0] - start) <= 3, "Wrong timestamps")
    check(
        reply[0] - echo[-1] > 280 and reply[-1] + 240 < NOMINAL + 120000,
        "Overlapping or late frame",
    )
    check(decode(reply) == result.rx, "Digital response disagrees with summary")
    return result


def verify_pair(path):
    path = Path(path)
    check(path.name.lower().endswith(".codes.log"), "Expected .codes.log")
    with path.open("rb") as f:
        fragment = review(f.read(MAX_LOG + 1))
    with path.with_suffix(".tsv").open("rb") as f:
        check(parse(f.read(257)) == fragment, "Saved fragment mismatch")
    return fragment


if __name__ == "__main__":
    fragment = verify_pair(sys.argv[1])
    print("Mode 03. One stored-code response from source 10 hex. File origin unverified.")
    print(hx(QUERY), hx(fragment.rx))
    print("Codes in this frame", ", ".join(fragment.codes) or "none")
