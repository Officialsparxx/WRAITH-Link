# SPDX-License-Identifier: GPL-3.0-or-later
"""One attached port from detached RAM load through operator-confirmed disconnection."""

from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
import os
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from frames import HEADER, LIMITS, check, hx
from snapshot_log import verify_pair
from transport import Snapshot


def bridge(loader):
    found = [
        (p.device, p.vid, p.pid, p.location, p.serial_number)
        for p in loader.list_ports.comports()
        if (p.vid, p.pid) == loader.BRIDGE
    ]
    check(
        len(found) == 1 and re.fullmatch(r"COM[1-9][0-9]*", found[0][0]),
        "Expected exactly one CH343 USB bridge. Nothing opened.",
    )
    return found[0]


def sync(stream):
    stream.flush()
    os.fsync(stream.fileno())


def ask_out(ask):
    print("Key OFF. Disconnect the vehicle plug first. Leave USB powered.", flush=True)
    while True:
        try:
            if ask("After the vehicle plug is out, type OUT > ").strip() == "OUT":
                return
        except KeyboardInterrupt:
            print("Keep USB connected until the vehicle plug is out.", flush=True)


def operate(loader, image, identity, cap, path, note, ask=input, *, get_bridge=bridge):
    """The caller owns the physical setup checks. No second port open or auto-retry."""
    check(type(cap) is int and cap in LIMITS, "Unexpected selection")
    check(
        path.name.endswith(".snapshot.log") and "synthetic" not in path.name.lower(),
        "Expected a new recorder file",
    )
    tsv = path.with_suffix(".tsv")
    check(not tsv.exists() and not path.exists(), "Already recorded")
    check(identity == get_bridge(loader), "USB bridge changed before load")
    wire = loader.serial.Serial(port=None, baudrate=115200, timeout=0.20, write_timeout=0.5)
    wire.port = identity[0]
    wire.dtr = wire.rts = False
    possible = False
    finished = False
    with ExitStack() as stack:
        raw = stack.enter_context(path.open("x", encoding="ascii", newline="\n"))
        output = None

        def save(item):
            nonlocal output
            if output is None:
                output = stack.enter_context(tsv.open("x", encoding="ascii", newline="\n"))
                output.write(HEADER)
            pair = item.pair
            sync(raw)
            output.write(pair.line())
            sync(output)
            print(
                f"{pair.index:2d}/{cap}  01 {pair.channel.pid:02X}  {pair.channel.name}  "
                f"{hx(pair.rx)}  gap {item.reply[0] - item.echo[-1]:.1f} us",
                flush=True,
            )
            note(f"Confirmed {pair.index}/{cap} {hx(pair.tx)} {hx(pair.rx)}")

        session = Snapshot(wire, raw, save)
        try:
            wire.open()
            loader.run_image(wire, image)
            ready = session.begin()
            sync(raw)
            note(ready + ". Controller waiting with transmitter inhibited.")
            possible = True
            print(ready, flush=True)
            print(f"Selected {cap} read-only items, one attempt each. No retries.", flush=True)
            print("While parked with brake set, connect with ignition OFF. Key ON, engine OFF.")
            print("Wait for dash to settle. No starting or driving. Enter cancels. 165 seconds.")
            check(
                ask(f"Type READ {cap} when ready > ").strip() == f"READ {cap}",
                "Cancelled before request",
            )
            note(f"Operator confirmed parked, key on and engine off. Limit {cap}.")
            print("Recording. Leave everything connected through the stop message.", flush=True)
            confirmed = session.finish(cap)
            sync(raw)
            check(len(confirmed) == cap, "Incomplete results")
            check(verify_pair(path) == confirmed, "Saved evidence readback failed")
            finished = True
            print("Verified", len(confirmed), "of", cap, "saved pairs.", tsv, flush=True)
        except (Exception, KeyboardInterrupt) as exc:
            print(
                f"Stopped. {len(session.confirmed)} confirmed, up to {session.attempted} attempted. "
                f"No retry. {type(exc).__name__} {exc}",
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
                f"Closed {identity[0]}. Operator OUT required={possible}. "
                f"Complete={finished}. Attempts at most {session.attempted}. "
                f"Confirmed {len(session.confirmed)}. No automatic retry."
            )
    return tsv


def new_record(loader, image, identity, cap, folder, approval, ask=input, *, get_bridge=bridge):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"Riviera-{datetime.now():%Y%m%d-%H%M%S-%f}.snapshot.log"
    memo = path.with_suffix(".session.txt")
    print("Trace", path, flush=True)
    with memo.open("x", encoding="utf-8", newline="\n") as journal:

        def note(message):
            journal.write(f"{datetime.now().astimezone().isoformat()} {message}\n")
            sync(journal)

        note(approval)
        note(f"{identity[0]}. Limit {cap}. Fixed Mode 01 RAM snapshot. No retries.")
        try:
            return operate(loader, image, identity, cap, path, note, ask, get_bridge=get_bridge)
        except (Exception, KeyboardInterrupt) as exc:
            note(f"Stopped {type(exc).__name__} {exc}")
            raise
