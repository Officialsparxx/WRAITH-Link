# SPDX-License-Identifier: GPL-3.0-or-later
"""One-use RAM profiles and a bounded serial session. No port access on import."""

from pathlib import Path
import hashlib
import sys
import time
from dataclasses import dataclass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import trace_review as review


@dataclass(frozen=True)
class Profile:
    name: str
    sha: str
    select: str


PROFILES = {
    "TIMER": Profile(
        "wl_timer.bin", "5858d737347503f08f45f99f3a26c5945f61c82ff8d95386824fdaeff90e238f", ""
    ),
    "FIXTURE": Profile(
        "wl_bench.bin",
        "82e3241c3c80b006c8e153b49901fe33d34f826005042b2e487b8a32092019f0",
        "DETACHED TRACE",
    ),
    "PROBE": Profile(
        "wl_probe.bin",
        "3c15a94d55aa419c947ff42013c10e1d06b88842a60bc2c44fa7c9405aacdba1",
        "RIVIERA READ",
    ),
}


def image(path, kind):
    profile = PROFILES[kind]
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != profile.sha:
        raise ValueError("Unrecognized image for the selected role. Nothing loaded.")
    if any(((name + " READY 1").encode() in raw) != (name == kind) for name in PROFILES):
        raise ValueError("Unrecognized role markers")
    for name, p in PROFILES.items():
        if p.select and (p.select.encode() in raw) != (name == kind):
            raise ValueError("Unexpected arm command")
    if (b"ONE PID00" in raw) != (kind != "TIMER"):
        raise ValueError("Unexpected controller type")
    sys.path.insert(0, str(HERE.parents[1]))
    from wraith_link import ram_loader

    if ram_loader.esptool.__version__ != "5.2.0" or ram_loader.serial.VERSION != "3.5":
        raise ValueError("Requires esptool 5.2.0 and pySerial 3.5")
    return ram_loader.verified_image(raw), ram_loader


class Session:
    def __init__(self, kind, wire, log, *, clock=time.monotonic):
        self.profile = PROFILES[kind]
        self.kind = kind
        self.wire = wire
        self.log = log
        self.clock = clock
        self.used = False
        self.attempted = False
        self.tag = None
        self.lines = []

    def read(self, deadline):
        while self.clock() < deadline:
            raw = self.wire.read_until(b"\n", 194)
            if not raw:
                continue
            if len(raw) > 193 or not raw.endswith(b"\n") or self.clock() >= deadline:
                raise ValueError("Incomplete or late record")
            s = raw[:-1].removesuffix(b"\r").decode("ascii")
            if not s.isprintable() or not s or len(s) > 192 or len(self.lines) >= 773:
                raise ValueError("Unexpected input")
            self.log.write(s + "\n")
            self.log.flush()
            self.lines.append(s)
            if s.startswith(self.kind + " STOP "):
                raise ValueError(f"{s}. No retry.")
            return s
        raise TimeoutError("No complete record. No retry.")

    def send(self, cmd, deadline):
        if self.clock() >= deadline or self.wire.in_waiting:
            raise ValueError("Stale session or unexpected pending data")
        data = (cmd + "\r").encode("ascii")
        if self.wire.write(data) != len(data):
            raise OSError("Short serial write. No retry.")
        self.wire.flush()

    def begin(self):
        if self.lines or self.used:
            raise RuntimeError("Already started")
        first = self.read(self.clock() + 5)
        self.tag = review.ready(first, self.kind)
        self.expires = self.clock() + 165
        if self.kind != "TIMER" and self.wire.in_waiting:
            raise ValueError("Unexpected input after startup")
        return first

    def finish(self):
        if not self.tag or self.used:
            raise RuntimeError("Fresh session required")
        self.used = True
        if self.kind != "TIMER":
            self.send(f"{self.profile.select} {self.tag}", self.expires)
            deadline = self.clock() + 1.25
            challenge = review.before_drive(self.read(deadline), self.kind, self.tag)
            self.attempted = True
            self.send(f"ONE PID00 {self.tag} {challenge}", deadline)
        deadline = self.clock() + 5
        last = self.read(deadline)
        review.outcome(self.lines[0], last, self.kind)
        while not self.read(deadline).startswith(self.kind + " END "):
            pass
        if self.wire.in_waiting:
            raise ValueError("Unexpected trailing data")
        return review.parse("\n".join(self.lines), self.kind)


def publish(result, target):
    """Save the two canonical summary lines only after checking the full trace."""
    if result.kind not in ("FIXTURE", "PROBE") or not target.name.lower().endswith(
        "." + result.kind.lower() + ".txt"
    ):
        raise ValueError("Wrong output extension")
    if result.result.code == 2:
        result.matched()
    elif result.result.code == -7:
        result.request()
    with target.open("x", encoding="ascii", newline="\n") as output:
        output.write(result.first + "\n" + result.last + "\n")
