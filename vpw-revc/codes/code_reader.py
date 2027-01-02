# SPDX-License-Identifier: GPL-3.0-or-later
"""Supervised single Mode 03 operation. This module never starts a session on import."""

from pathlib import Path
import sys
import time
from datetime import datetime

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import code_log as log
from bounded_uart import Lines
from frames import check
from record import bridge, ask_out, sync


class CodeSession(Lines):
    def __init__(self, wire, raw, clock=time.monotonic):
        super().__init__(wire, raw, prefix="CODES", max_log=log.MAX_LOG, clock=clock)
        self.tag = None
        self.started = False
        self.used = False
        self.attempted = False
        self.block = []

    def take(self, deadline):
        line = self.receive(deadline)
        self.block.append(line)
        return line

    def begin(self):
        check(not self.started and not self.used, "Fresh startup required")
        self.started = True
        first = self.take(self.clock() + 5)
        tag = log.ready(first)
        check(not self.wire.in_waiting, "Unexpected startup data")
        self.expires = self.clock() + 165
        self.tag = tag
        return first

    def finish(self):
        check(self.tag and not self.used, "Session already spent or never started")
        self.used = True
        tag = self.tag
        self.send(f"RIVIERA CODES {tag}", self.expires)
        deadline = self.clock() + 1.25
        nonce = log.check_idle(tag, self.take(deadline))
        self.attempted = True
        self.send(f"ONE MODE03 {tag} {nonce}", deadline)
        deadline = self.clock() + 5
        self.take(deadline)
        _, count = log.trace_header(tag, self.take(deadline))
        for _ in range(count + 1):
            self.take(deadline)
        check(not self.wire.in_waiting, "Unexpected trailing bytes")
        return log.review(("\n".join(self.block) + "\n").encode("ascii"))


def operate(loader, image, identity, path, note, ask=input, *, get_bridge=bridge):
    check(
        path.name.endswith(".codes.log") and "synthetic" not in path.name.lower(),
        "Expected a new code reader path",
    )
    tsv = path.with_suffix(".tsv")
    check(not tsv.exists() and not path.exists(), "Recording already exists")
    check(identity == get_bridge(loader), "USB bridge changed before load")
    wire = loader.serial.Serial(port=None, baudrate=115200, timeout=0.2, write_timeout=0.5)
    wire.port = identity[0]
    wire.dtr = wire.rts = False
    possible = finished = False
    with path.open("x", encoding="ascii", newline="\n") as raw:
        session = CodeSession(wire, raw)
        try:
            wire.open()
            loader.run_image(wire, image)
            startup = session.begin()
            sync(raw)
            note(startup + ". Inhibited. Waiting for operator.")
            possible = True
            print(startup, flush=True)
            print(
                "One Mode 03 stored-code request. No clear, no retry. First response fragment only."
            )
            print("Parked with brake set. Connect with key OFF, then key ON, engine OFF.")
            print("Let the dash settle. No starting or driving. Enter cancels. 165 seconds.")
            check(
                ask("Type READ CODES when ready > ").strip() == "READ CODES",
                "Cancelled before request",
            )
            note("Operator confirmed parked, ignition on, engine off. One request.")
            print("Recording. Keep the vehicle and USB connected until stopped.", flush=True)
            fragment = session.finish()
            sync(raw)
            with tsv.open("xb") as out:
                out.write(fragment.as_bytes())
                sync(out)
            check(log.verify_pair(path) == fragment, "Code data failed readback")
            finished = True
            note("Verified one matching response " + fragment.rx.hex().upper())
            print("Codes in this one frame", ", ".join(fragment.codes) or "none", flush=True)
            print("Any later frames are outside this reader. No clearing performed.")
            print("Saved", tsv, flush=True)
        except (Exception, KeyboardInterrupt) as exc:
            print(
                f"Stopped. Request may have been sent={session.attempted}. No retry. {exc}",
                flush=True,
            )
            raise
        finally:
            try:
                if possible:
                    ask_out(ask)
            finally:
                wire.close()
                print(identity[0], "closed.", flush=True)
            note(
                f"Closed {identity[0]}. Operator OUT required={possible}. Complete={finished}. "
                f"Attempted={session.attempted}. No retry."
            )
    return tsv


def new_record(loader, image, identity, folder, approval, ask=input, *, get_bridge=bridge):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"Riviera-{datetime.now():%Y%m%d-%H%M%S-%f}.codes.log"
    print("Trace", path, flush=True)
    with path.with_suffix(".session.txt").open("x", encoding="utf-8", newline="\n") as journal:

        def note(message):
            journal.write(f"{datetime.now().astimezone().isoformat()} {message}\n")
            sync(journal)

        note(approval)
        note(f"{identity[0]}. One Mode 03 request only. No retry.")
        try:
            return operate(loader, image, identity, path, note, ask, get_bridge=get_bridge)
        except (Exception, KeyboardInterrupt) as exc:
            note(f"Stopped {type(exc).__name__} {exc}")
            raise
