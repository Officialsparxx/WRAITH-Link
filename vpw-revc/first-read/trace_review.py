# SPDX-License-Identifier: GPL-3.0-or-later
"""Review a Rev C digital edge capture. Pure file processing, no device access."""

from dataclasses import dataclass
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pid00-fixture"))
import records

TAGS = ("TIMER", "FIXTURE", "PROBE")
UNSIGNED = r"(0|[1-9][0-9]{0,8})"
HEX = r"([0-9A-F]{8})"


def check(ok, why):
    if not ok:
        raise ValueError(why)


def ready(first, kind):
    check(kind in TAGS and first.startswith(kind + " "), "Unexpected session type")
    return records.ready("FIXTURE " + first[len(kind) + 1 :])


def before_drive(text, kind, tag):
    m = re.fullmatch(kind + r" CHECK 1 " + tag + " " + HEX + " " + UNSIGNED, text)
    check(m and int(m[2]) <= 150, "Missing session check or elevated local level")
    return m[1]


def outcome(first, last, kind):
    ready(first, kind)
    check(last.startswith(kind + " RESULT "), "Different result type")
    return records.verify("FIXTURE" + first[len(kind) :], "FIXTURE" + last[len(kind) :])


def transitions(samples, bit, freq):
    old = 0
    selected = []
    for tick, flags in samples:
        if (old ^ flags) & bit:
            selected.append(tick / freq)
        old = flags
    return tuple(selected)


def decode(edges):
    """Decode an entire sequence with one start pulse, without searching inside a frame."""
    check(18 <= len(edges) <= 98 and len(edges) % 8 == 2, "Incomplete frame length")
    widths = [b - a for a, b in zip(edges, edges[1:])]
    check(163 < widths[0] <= 239, "Bad start width")
    value = 0
    for index, duration in enumerate(widths[1:]):
        check(34 < duration <= 163, "Bad symbol width")
        active = bool(index % 2)
        value = value * 2 + int((duration <= 96) == active)
    frame = value.to_bytes((len(edges) - 2) // 8, "big")
    check(records.j1850(frame[:-1]) == frame[-1], "Edge sequence failed CRC")
    return frame


def widths_for_query():
    out = [200]
    for b in records.QUERY:
        for i in range(7, -1, -1):
            high = bool(b & (1 << i))
            out.append(64 if high == (i % 2 == 0) else 128)
    return out


def compare(edges):
    check(len(edges) == 50 and decode(edges) == records.QUERY, "Wrong observed request bits")
    widths = [b - a for a, b in zip(edges, edges[1:])]
    targets = widths_for_query()
    for width, nominal in zip(widths, targets):
        lo, hi = {200: (182, 218), 128: (112, 145), 64: (49, 79)}[nominal]
        check(lo <= width <= hi, "Observed digital interval outside transmit screen")
    return max(abs(u - v) for u, v in zip(widths, targets))


@dataclass(frozen=True)
class Capture:
    kind: str
    first: str
    last: str
    result: records.Outcome
    freq: int
    samples: tuple
    dropped: int

    def times(self, bit):
        return transitions(self.samples, bit, self.freq)

    def request(self):
        """Prove only what the observed digital pins or internal timer reported."""
        check(self.result.code in (2, -7, -8, -9, -10, -12), "No complete request echo")
        check(not self.dropped, "Incomplete edge history")
        if self.kind == "TIMER":
            check(
                self.result.code == -7 and not self.times(1) and not self.times(2),
                "Physical pad activity",
            )
            a = self.times(4)
            err = compare(a)
            return f"Internal timer only. {len(a)} edges. Maximum width error including idle tail {err:.3f} us. No SEND or LISTEN changes."
        pad = self.times(1)
        observed = self.times(2)
        check(
            len(observed) == 50 + int(self.last.split()[8]),
            "Trace contradicts the later edge count",
        )
        echo = observed[:50]
        drive_error = compare(pad)
        echo_error = compare(echo)
        check(pad[0] <= 22 and echo[0] <= 25, "Start inconsistent with request origin")
        check(all(-2 <= y - x <= 24 for x, y in zip(pad, echo)), "Loopback timing is inconsistent")
        check(abs(echo[-1] - int(self.last.split()[7])) <= 3, "Inconsistent release")
        return (
            f"SEND and LISTEN each decoded {records.QUERY.hex(' ').upper()}. "
            f"Max interval errors {drive_error:.3f} / {echo_error:.3f} us. "
            f"Local release {echo[-1]:.3f} us. No plug voltage measurement."
        )

    def matched(self):
        """Require a second decode at the reported start before promoting a full trace."""
        self.request()
        check(self.result.code == 2 and self.kind != "TIMER", "No matching support reply")
        rx = self.times(2)[50:]
        parts = self.last.split()
        start = int(parts[9])
        check(len(rx) == int(parts[8]) and len(rx) >= 82, "Wrong count of later transitions")
        frame = rx[-82:]
        check(frame[-1] + 240 < 124744, "Measured reply does not fit the capture window")
        check(abs(frame[0] - start) <= 3, "Wrong observed response start")
        check(frame[0] - self.times(2)[-83] > 280, "Insufficient independent response gap")
        check(decode(frame) == bytes.fromhex(parts[-1]), "Different reply in edge trace")
        return bytes.fromhex(parts[-1])


def parse(text, kind):
    check(len(text) <= 32768 and text.isascii(), "Oversize or non-ASCII capture")
    lines = text.replace("\r\n", "\n").removesuffix("\n").split("\n")
    check(
        4 <= len(lines) <= 773 and all(x.isprintable() and 0 < len(x) <= 192 for x in lines),
        "Invalid trace lines",
    )
    tag = ready(lines[0], kind)
    at = 1
    if kind != "TIMER":
        before_drive(lines[1], kind, tag)
        at += 1
    status = outcome(lines[0], lines[at], kind)
    head = re.fullmatch(
        kind + " TRACE 1 " + tag + " " + UNSIGNED + " " + UNSIGNED + " " + UNSIGNED, lines[at + 1]
    )
    check(head, "Missing trace header")
    ticks, n, dropped = map(int, head.groups())
    check(
        ticks in (80, 160, 240) and n <= 768 and len(lines) == at + 3 + n,
        "Invalid clock or trace count",
    )
    check(lines[-1] == kind + " END 1 " + tag + " 1", "Missing final inhibit check")
    points = []
    last_tick = -1
    last_state = 0
    for j, row in enumerate(lines[at + 2 : -1]):
        m = re.fullmatch("E " + str(j) + " " + UNSIGNED + r" ([0-7])", row)
        check(m, "Malformed edge sample")
        tick, state = map(int, m.groups())
        check(
            last_tick < tick < ticks * 130000 and state != last_state,
            "Invalid edge time or unchanged state",
        )
        check(state <= 3 if kind != "TIMER" else state in (0, 4), "Unexpected digital state")
        points.append((tick, state))
        last_tick, last_state = tick, state
    check(not dropped or n == 768, "Invalid overflow count")
    return Capture(kind, lines[0], lines[at], status, ticks, tuple(points), dropped)


def load(path, kind):
    with Path(path).open("rb") as stream:
        return parse(stream.read(32769).decode("ascii"), kind)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("role", choices=TAGS)
    p.add_argument("file", type=Path)
    args = p.parse_args()
    c = load(args.file, args.role)
    print(c.last)
    if c.result.code in (2, -7, -8, -9, -10, -12):
        print(c.request())
    if c.result.code == 2:
        print("Matching recorded response from source 10", c.matched().hex(" ").upper())
    elif c.kind != "TIMER":
        print(c.result.message)
