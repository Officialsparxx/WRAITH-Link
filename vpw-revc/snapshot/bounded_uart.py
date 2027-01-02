# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded ASCII line I/O shared by the two fixed diagnostic profiles."""

import time
from frames import check


class Lines:
    def __init__(self, wire, raw, *, prefix, max_log, clock=time.monotonic):
        self.wire = wire
        self.raw = raw
        self.prefix = prefix
        self.max_log = max_log
        self.clock = clock
        self.byte_count = 0

    def receive(self, deadline):
        while self.clock() < deadline:
            data = self.wire.read_until(b"\n", 194)
            if not data:
                continue
            check(
                data.endswith(b"\n") and len(data) <= 194 and self.clock() < deadline,
                "Short or late record",
            )
            line = data.removesuffix(b"\n").removesuffix(b"\r").decode("ascii")
            check(line.isprintable() and 0 < len(line) <= 192, "Invalid serial characters")
            self.byte_count += len(line) + 1
            check(self.byte_count <= self.max_log, "Input limit")
            self.raw.write(line + "\n")
            self.raw.flush()
            if line.startswith(self.prefix + " STOP "):
                raise ValueError("Controller stopped. " + line)
            return line
        raise TimeoutError("No complete serial record. No retry.")

    def send(self, command, deadline):
        check(
            self.clock() < deadline and not self.wire.in_waiting,
            "Expired or unexpected serial input",
        )
        data = (command + "\r").encode("ascii")
        check(self.wire.write(data) == len(data), "Short USB write. No retry.")
        self.wire.flush()
