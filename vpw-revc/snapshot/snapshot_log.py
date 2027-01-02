# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded SNAP v1 file decoder. Each row needs an independently decoded pin trace."""

from dataclasses import dataclass
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from frames import HEADER, PLAN, Pair, check, hx, request, widths

sys.path.insert(0, str(HERE.parent / "first-read"))
from trace_review import decode, transitions

HEX = r"([0-9A-F]{8})"
DEC = r"(0|[1-9][0-9]{0,8})"
MAX_LOG = 524288
LIMIT = 768


def match(pattern, line, label):
    hit = re.fullmatch(pattern, line)
    check(hit, f"Unexpected {label}")
    return hit.groups()


def startup(line):
    tag, mv = match(r"SNAP READY 1 " + HEX + " " + DEC, line, "startup")
    check(int(mv) <= 150, "Elevated startup level")
    return tag


def prefix(tag, i):
    check(1 <= i <= len(PLAN), "Slot outside plan")
    return f"{tag} {i} {PLAN[i - 1].pid:02X}"


def challenge(tag, i, line):
    nonce, mv = match("SNAP CHECK 1 " + prefix(tag, i) + " " + HEX + " " + DEC, line, "idle check")
    check(int(mv) <= 150, "Local level too high")
    return nonce


def trace_header(tag, i, line):
    clock, n, dropped = map(
        int, match(f"SNAP TRACE 1 {tag} {i}" + (" " + DEC) * 3, line, "trace header")
    )
    check(
        clock in (80, 160, 240) and n <= LIMIT and not dropped, "Invalid clock or incomplete trace"
    )
    return clock, n


def pad_widths(times, frame):
    check(len(times) == 50 and decode(times) == frame, "Request waveform disagrees with PID")
    for a, b, w in zip(times, times[1:], widths(frame)):
        lo, hi = {200: (182, 218), 64: (49, 79), 128: (112, 145)}[w]
        check(lo <= b - a <= hi, "Transmit width outside range")


@dataclass(frozen=True)
class Reading:
    pair: Pair
    tx: tuple
    echo: tuple
    reply: tuple

    def stop_for_motion(self):
        return self.pair.channel.pid in (0x0C, 0x0D) and any(self.pair.rx[5:-1])


def review(tag, i, lines):
    check(3 <= len(lines) <= LIMIT + 3, "Invalid block size")
    values = match(
        "SNAP RESULT 1 "
        + prefix(tag, i)
        + r" (2|-[1-9]|-1[0-2])"
        + (" " + DEC) * 8
        + r" (-|[0-9A-F]{14,20})",
        lines[0],
        "result",
    )
    code, fired, echo_count, release, edges, start, discarded, bad, gap = map(int, values[:-1])
    clock, n = trace_header(tag, i, lines[1])
    check(len(lines) == n + 3, "Incomplete trace")
    check(lines[-1] == f"SNAP END 1 {tag} {i} 1", "Missing pin inhibit")
    if code != 2:
        from records import ERRORS

        raise ValueError(f"Slot {i} stopped ({code}). {ERRORS[code]}")
    check((fired, echo_count, discarded, bad) == (25, 50, 0, 0), "Incomplete or dirty response")
    ch = PLAN[i - 1]
    check(
        len(values[-1]) == 2 * (ch.payload + 6) and edges == 8 * (ch.payload + 6) + 2,
        "Wrong number of bytes or edges",
    )
    pair = Pair(i, request(ch), bytes.fromhex(values[-1]), release, start, gap).validate()
    samples = []
    last_tick, last_flags = -1, 0
    for j, row in enumerate(lines[2:-1]):
        tick, flags = map(int, match(f"E {j} " + DEC + " ([0-3])", row, "edge"))
        check(
            last_tick < tick < clock * 130000 and last_flags != flags,
            "Nonmonotonic or unchanged edge",
        )
        samples.append((tick, flags))
        last_tick, last_flags = tick, flags
    check(last_flags == 0, "Pins still active at end")
    tx = transitions(samples, 1, clock)
    listen = transitions(samples, 2, clock)
    check(len(listen) == 50 + edges and len(tx) == 50, "Digital count mismatch")
    echo, reply = listen[:50], listen[50:]
    pad_widths(tx, pair.tx)
    pad_widths(echo, pair.tx)
    check(tx[0] <= 22 and echo[0] <= 25, "Late first edge")
    check(all(-2 <= b - a <= 24 for a, b in zip(tx, echo)), "Wrong echo alignment")
    check(abs(echo[-1] - release) <= 3 and abs(reply[0] - start) <= 3, "Summary timing mismatch")
    check(reply[0] - echo[-1] > 280 and tx[-1] < reply[0], "Overlapping frames")
    check(reply[-1] + 240 < sum(widths(pair.tx)) + 120000, "Reply extends beyond window")
    check(decode(reply) == pair.rx, "Different response in digital trace")
    return Reading(pair, tx, echo, reply)


def replay(data):
    check(0 < len(data) <= MAX_LOG and data.endswith(b"\n"), "Missing or oversized snapshot log")
    lines = data.decode("ascii").split("\n")[:-1]
    check(all(s.isprintable() and 0 < len(s) <= 192 for s in lines), "Unexpected trace character")
    check(len(lines) >= 3, "Incomplete startup")
    tag = startup(lines[0])
    cap = int(match(f"SNAP PLAN 1 {tag} (3|17)", lines[1], "plan")[0])
    rows = []
    at = 2
    for i in range(1, cap + 1):
        check(at + 2 < len(lines), "Missing slot")
        challenge(tag, i, lines[at])
        _, n = trace_header(tag, i, lines[at + 2])
        item = review(tag, i, lines[at + 1 : at + n + 4])
        check(not item.stop_for_motion(), "Engine speed or vehicle speed above zero")
        rows.append(item)
        at += n + 4
    check(lines[at:] == [f"SNAP DONE 1 {tag} {cap} 1"], "Missing final inhibit or trailing content")
    return tuple(rows)


def prefix_only(data):
    """Return the complete sequence before a stop or a truncated last block."""
    check(0 < len(data) <= MAX_LOG, "Missing or oversized log")
    lines = data.decode("ascii").split("\n")
    if lines[-1]:
        check(len(lines[-1]) <= 192, "Malformed last record")
    lines = lines[:-1]
    check(
        len(lines) >= 3 and all(s.isprintable() and 0 < len(s) <= 192 for s in lines),
        "Incomplete log or malformed records",
    )
    check(not any(s.startswith("SNAP DONE") for s in lines), "Use complete verification")
    tag = startup(lines[0])
    cap = int(match(f"SNAP PLAN 1 {tag} (3|17)", lines[1], "plan")[0])
    pairs = []
    at = 2
    for i in range(1, cap + 1):
        if at == len(lines) or lines[at].startswith("SNAP STOP "):
            break
        challenge(tag, i, lines[at])
        if at + 2 >= len(lines) or lines[at + 1].startswith("SNAP STOP "):
            break
        _, n = trace_header(tag, i, lines[at + 2])
        end = at + n + 4
        if end > len(lines):
            break
        if not lines[at + 1].startswith(f"SNAP RESULT 1 {prefix(tag, i)} 2 "):
            check(
                re.fullmatch(
                    f"SNAP RESULT 1 {prefix(tag, i)} " + r"-(?:[1-9]|1[0-2]) .+", lines[at + 1]
                ),
                "Invalid stop result",
            )
            check(lines[end - 1] == f"SNAP END 1 {tag} {i} 1", "Missing stop inhibit")
            at = end
            break
        item = review(tag, i, lines[at + 1 : end])
        pairs.append(item.pair)
        at = end
        if item.stop_for_motion():
            break
    check(pairs and len(pairs) < cap, "No partial prefix or missing final confirmation")
    check(
        not any(s.startswith(("SNAP END", "SNAP READY", "SNAP PLAN")) for s in lines[at:]),
        "Extra record after the verified prefix",
    )
    return tuple(pairs)


def verify_pair(path):
    path = Path(path)
    check(path.name.lower().endswith(".snapshot.log"), "Expected .snapshot.log")
    with path.open("rb") as f:
        readings = replay(f.read(MAX_LOG + 1))
    tsv = (HEADER + "".join(item.pair.line() for item in readings)).encode("ascii")
    with path.with_suffix(".tsv").open("rb") as f:
        check(f.read(len(tsv) + 1) == tsv, "The summary and trace disagree")
    return readings


if __name__ == "__main__":
    for item in verify_pair(sys.argv[1]):
        pair = item.pair
        print(
            f"{pair.index:02d}  {pair.channel.pid:02X}  {hx(pair.tx)}  {hx(pair.rx)}  "
            f"post-echo gap {item.reply[0] - item.echo[-1]:.2f} us"
        )
