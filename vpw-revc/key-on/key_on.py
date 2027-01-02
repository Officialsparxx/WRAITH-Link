# SPDX-License-Identifier: GPL-3.0-or-later
"""Guided input-only key-on window. No application writes after the two detached RAM loads."""

import argparse
from contextlib import closing
from datetime import datetime
import hashlib
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "pid00-fixture"), str(HERE.parents[1])]
import scope
from wraith_link import ram_loader

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else HERE
IMAGES = Path(getattr(sys, "_MEIPASS", HERE / "images"))
LISTEN = "d3724b7aecb99e5c82b4df19abf2649bbc66820d2411aaf99c0c6d5a71f7cfec"
SCOPE = "da2de680a2c654afa496804ec36033a0789bea0c38b72119b74879a1cb4293df"


def parts(folder):
    if ram_loader.esptool.__version__ != "5.2.0" or ram_loader.serial.VERSION != "3.5":
        raise ValueError("Wrong local runtime")
    out = []
    for name, digest, marker in (
        ("car_listen.bin", LISTEN, b"LISTEN READY 1"),
        ("fixture_scope.bin", SCOPE, b"SCOPE READY 1"),
    ):
        data = (folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest or marker not in data:
            raise ValueError("Unexpected input profile. Nothing loaded.")
        out.append(ram_loader.verified_image(data))
    return out


def find():
    found = [
        (p.device, p.location, p.serial_number)
        for p in ram_loader.list_ports.comports()
        if (p.vid, p.pid) == ram_loader.BRIDGE
    ]
    if len(found) != 1 or not re.fullmatch("COM[1-9][0-9]*", found[0][0]):
        raise ValueError("Need one matching USB bridge. Leave the vehicle unplugged.")
    return found[0]


def open_detached(identity):
    if find() != identity:
        raise ValueError("USB device changed. Leave the vehicle unplugged.")
    serial = ram_loader.serial.Serial(port=None, baudrate=115200, timeout=0.25, write_timeout=0.5)
    serial.port = identity[0]
    serial.dtr = serial.rts = False
    serial.open()
    return serial


def check_idle(wire, note, clock=time.monotonic):
    deadline = clock() + 7
    n = 0
    while clock() < deadline:
        raw = wire.read_until(b"\n", 97)
        if not raw:
            continue
        if len(raw) > 96 or not raw.endswith(b"\n"):
            raise ValueError("Incomplete idle record")
        line = raw[:-1].removesuffix(b"\r").decode("ascii")
        note(line)
        if not n:
            ready = re.fullmatch(r"LISTEN READY 1 (0|[1-9][0-9]{0,3})", line)
            if not ready or int(ready[1]) > 150:
                raise ValueError("Missing or elevated detached GPIO10 idle reading")
        elif line != f"LISTEN TICK {n} 0 0 0":
            raise ValueError("Activity or invalid heartbeat on detached adapter")
        if n == 3:
            return
        n += 1
    raise TimeoutError("Missing isolated heartbeat")


class Recorder:
    def __init__(self, f, serial, note, pause):
        self.f, self.serial, self.note, self.pause = f, serial, note, pause
        self.invited = False
        self.first = True

    def write(self, s):
        self.f.write(s)
        self.f.flush()
        if self.first:
            self.first = False
            m = scope.START.fullmatch(s.removesuffix("\n"))
            if not m or not 1 <= int(m[2]) < 4095:
                raise ValueError("No scope start, keep plug out")
            self.pause(1.5)
            if self.serial.in_waiting:
                raise ValueError("Activity or early stop before connection. Leave the plug out.")
            self.invited = True
            self.note("CAPTURING. With key OFF connect now. Then key ON, engine OFF.")
            self.note("About 28 seconds remaining. Do not start the engine. Wait for KEY OFF.")
        elif s.startswith("SCOPE WINDOW "):
            self.note("An input event was recorded. Saving samples.")

    def flush(self):
        self.f.flush()


def unplug(ask, note):
    note("KEY OFF. Remove the vehicle plug now. Keep USB plugged in.")
    while True:
        try:
            if ask("After the vehicle plug is out, type OUT > ").strip() == "OUT":
                return
        except KeyboardInterrupt:
            note("Key OFF and vehicle plug out first. Keep USB connected.")


def record(
    images,
    identity,
    folder,
    ask=input,
    connect=open_detached,
    load=ram_loader.run_image,
    pause=time.sleep,
):
    folder.mkdir(parents=True, exist_ok=True)
    base = "Riviera-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out = folder / (base + ".scope.txt")
    audit = folder / (base + ".visit.log")
    with audit.open("x", encoding="utf-8") as events:

        def note(s):
            print(s, flush=True)
            print(datetime.now().astimezone().isoformat(), s, file=events, flush=True)

        try:
            note("1/2  USB only. Leave vehicle unplugged during BOTH loads.")
            with closing(connect(identity)) as wire:
                load(wire, images[0])
                check_idle(wire, note)
            note("2/2  Keep the vehicle unplugged. Loading the passive scope.")
            with (
                out.open("x", encoding="ascii", newline="\n") as f,
                closing(connect(identity)) as wire,
            ):
                load(wire, images[1])
                take = Recorder(f, wire, note, pause)
                try:
                    result = scope.capture(wire, take)
                finally:
                    if take.invited:
                        unplug(ask, note)
            note("USB port released. No vehicle requests.")
            note(result.describe())
            note("Saved " + str(out))
            return result
        except (Exception, KeyboardInterrupt) as exc:
            note("Stopped. No automatic retry. " + str(exc))
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--capture", action="store_true")
    choice.add_argument("--check", action="store_true")
    args = parser.parse_args()
    images = parts(IMAGES)
    if not args.capture:
        print("Verified both receive-only RAM profiles. No serial port opened.")
        return
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("Use a local interactive console")
    print("""
RIVIERA   |   RECEIVE ONLY   |   No request can be sent
Park, parking brake set. Key and engine OFF. Laptop on battery.
Start with the vehicle plug OUT. Keep USB connected throughout.
Use only the known insulated Rev C plug. DATA 2 and signal return 5.
No other contacts including 16. No R12 desk load. No loose leads.
If the wiring or board condition is uncertain, cancel. Close all port apps.
Stop for warnings, USB loss or unusual behavior. Key OFF, vehicle plug out.
""")
    identity = find()
    print("CH343 bridge", identity[0], "- confirm this is your Rev C.")
    if (
        input("With vehicle plug OUT type the port name, or Enter to cancel > ").strip().upper()
        != identity[0]
    ):
        raise ValueError("Cancelled before opening")
    record(images, identity, ROOT / "Records")


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:
        print(
            "Stopped.",
            error,
            "No retry. Key OFF, vehicle plug OUT before USB changes.",
            file=sys.stderr,
        )
        sys.exit(2)
