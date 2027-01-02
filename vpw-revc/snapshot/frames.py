# SPDX-License-Identifier: GPL-3.0-or-later
"""File-only snapshot grammar. This module has no serial imports."""

from dataclasses import dataclass
from pathlib import Path
import re


@dataclass(frozen=True)
class Channel:
    pid: int
    payload: int
    name: str


PLAN = (
    Channel(0x0C, 2, "Engine speed"),
    Channel(0x05, 1, "Coolant temperature"),
    Channel(0x11, 1, "Throttle position"),
    Channel(0x0B, 1, "Manifold absolute pressure"),
    Channel(0x0F, 1, "Intake air temperature"),
    Channel(0x10, 2, "Mass airflow"),
    Channel(0x04, 1, "Calculated load"),
    Channel(0x0D, 1, "Vehicle speed"),
    Channel(0x0E, 1, "Ignition timing advance"),
    Channel(0x06, 1, "Short-term fuel trim, bank 1"),
    Channel(0x07, 1, "Long-term fuel trim, bank 1"),
    Channel(0x03, 2, "Fuel system status"),
    Channel(0x13, 1, "Oxygen sensor locations"),
    Channel(0x14, 2, "Oxygen sensor 1"),
    Channel(0x15, 2, "Oxygen sensor 2"),
    Channel(0x1C, 1, "OBD standard"),
    Channel(0x01, 4, "Monitor status and MIL"),
)
HEADER = "index\tpid\ttx_hex\trx_hex\techo_release_us\treply_start_us\tmax_poll_gap_us\n"
LIMITS = (3, 17)
MAX_TSV = 2048
ROW = re.compile(
    r"([1-9]|1[0-7])\t([0-9A-F]{2})\t([0-9A-F]{12})\t([0-9A-F]{14,20})"
    r"\t([1-9][0-9]{3})\t([1-9][0-9]{3,5})\t([1-9][0-9]?)"
)


def check(ok, why):
    if not ok:
        raise ValueError(why)


def crc(data):
    state = 0xFF
    for byte in data:
        state ^= byte
        for _ in range(8):
            state = ((state << 1) ^ (0x1D if state & 128 else 0)) & 0xFF
    return state ^ 0xFF


def checked(data):
    return data + bytes([crc(data)])


def request(ch):
    return checked(bytes((0x68, 0x6A, 0xF1, 0x01, ch.pid)))


def widths(frame):
    yield 200
    for byte in frame:
        for bit in reversed(range(8)):
            yield 64 if bool(byte & (1 << bit)) == (bit % 2 == 0) else 128


def min_rx(frame):
    return sum({200: 164, 64: 35, 128: 97}[w] for w in widths(frame))


def hx(data):
    return data.hex().upper()


@dataclass(frozen=True)
class Pair:
    index: int
    tx: bytes
    rx: bytes
    release: int
    start: int
    gap: int

    @property
    def channel(self):
        check(1 <= self.index <= len(PLAN), "Unknown position")
        return PLAN[self.index - 1]

    def validate(self):
        ch = self.channel
        check(self.tx == request(ch), "Wrong request or request CRC")
        check(len(self.rx) == ch.payload + 6, "Wrong response length")
        check(
            self.rx[:5] == bytes((0x48, 0x6B, 0x10, 0x41, ch.pid)), "Wrong source, service or PID"
        )
        check(self.rx[-1] == crc(self.rx[:-1]), "Wrong response CRC")
        nominal = sum(widths(self.tx))
        check(nominal <= self.release <= nominal + 22, "Unexpected local release")
        check(self.start >= self.release + 281, "Insufficient response separation")
        check(self.start + min_rx(self.rx) + 240 < nominal + 120000, "Reply outside time window")
        check(1 <= self.gap <= 24, "Polling gap")
        return self

    def line(self):
        self.validate()
        return (
            f"{self.index}\t{self.channel.pid:02X}\t{hx(self.tx)}\t{hx(self.rx)}\t"
            f"{self.release}\t{self.start}\t{self.gap}\n"
        )


def parse(data):
    check(0 < len(data) <= MAX_TSV, "Empty or oversized file")
    text = data.decode("ascii")
    check(text.endswith("\n") and text.startswith(HEADER), "Missing final LF or wrong header")
    rows = text[len(HEADER) : -1].split("\n")
    check(1 <= len(rows) <= len(PLAN), "Expected a nonempty prefix")
    result = []
    for i, line in enumerate(rows, 1):
        match = ROW.fullmatch(line)
        check(match, f"Malformed row {i}")
        num, pid, tx, rx, release, start, gap = match.groups()
        check(int(num) == i and int(pid, 16) == PLAN[i - 1].pid, f"Wrong order at {i}")
        pair = Pair(i, bytes.fromhex(tx), bytes.fromhex(rx), int(release), int(start), int(gap))
        check(pair.line() == line + "\n", f"Noncanonical row {i}")
        result.append(pair)
    return tuple(result)


def load(path):
    file = Path(path)
    check(file.name.lower().endswith(".snapshot.tsv"), "Expected .snapshot.tsv")
    with file.open("rb") as stream:
        return parse(stream.read(MAX_TSV + 1))
