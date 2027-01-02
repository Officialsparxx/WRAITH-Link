# SPDX-License-Identifier: GPL-3.0-or-later
"""One bounded session. The transport can be an in-memory test peer."""

from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import snapshot_log as log
from frames import LIMITS, check


from bounded_uart import Lines


class Snapshot(Lines):
    def __init__(self, wire, raw, publish, *, clock=time.monotonic):
        super().__init__(wire, raw, prefix="SNAP", max_log=log.MAX_LOG, clock=clock)
        self.publish = publish
        self.started = False
        self.used = False
        self.tag = None
        self.attempted = 0
        self.confirmed = []

    def begin(self):
        check(not self.started and not self.used, "Fresh session required")
        self.started = True
        line = self.receive(self.clock() + 5)
        tag = log.startup(line)
        check(not self.wire.in_waiting, "Unexpected startup data")
        self.expires = self.clock() + 165
        self.tag = tag
        return line

    def finish(self, cap):
        check(self.tag and not self.used, "Already used or no fresh startup")
        self.used = True
        check(type(cap) is int and cap in LIMITS, "Invalid plan size")
        tag = self.tag
        self.send(f"RIVIERA SNAP {tag} {cap:02d}", self.expires)
        deadline = self.clock() + 1.25
        check(self.receive(deadline) == f"SNAP PLAN 1 {tag} {cap}", "Wrong plan acknowledgment")
        wall = self.clock() + 60
        for i in range(1, cap + 1):
            self.send(f"CHECK {tag} {i}", min(deadline, wall))
            deadline = min(self.clock() + 1.25, wall)
            nonce = log.challenge(tag, i, self.receive(deadline))
            # Count an attempt before writing. A missing response never authorizes a repeat.
            self.attempted = i
            self.send(f"READ {tag} {i} {nonce}", deadline)
            deadline = min(self.clock() + 4.5, wall)
            block = [self.receive(deadline), self.receive(deadline)]
            _, count = log.trace_header(tag, i, block[1])
            for _ in range(count + 1):
                block.append(self.receive(deadline))
            deadline = min(self.clock() + 3.5, wall)
            item = log.review(tag, i, block)
            # Validate, persist and confirm output before requesting the next slot.
            self.publish(item)
            self.confirmed.append(item)
            if item.stop_for_motion():
                check(
                    self.receive(deadline) == "SNAP STOP motion", "Unexpected motion-stop message"
                )
                raise ValueError("Nonzero engine or vehicle speed. Session stopped.")
        check(self.receive(deadline) == f"SNAP DONE 1 {tag} {cap} 1", "Final inhibit missing")
        check(not self.wire.in_waiting, "Trailing serial input")
        return tuple(self.confirmed)
