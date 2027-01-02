# SPDX-License-Identifier: GPL-3.0-or-later
"""Rev C, single support query. Defaults to offline readiness. No automatic retries."""

from datetime import datetime
from pathlib import Path
import argparse
import hashlib
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import session
import trace_review as review

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else HERE
FIRMWARE = Path(getattr(sys, "_MEIPASS", HERE / "build")) / "wl_probe.bin"
SAMPLE = ROOT / "Evidence" / "Rev-C-USB.fixture.txt"
DESKTOP = "wraith-desktop.exe"
DESK = {
    ".txt": "3f252c376a76dddbd5e94769f1249ddb66265d30df60af485d96ebbd538c1d39",
    ".log": "085537bba8ad9756f57b2d2a506017ed2e4c14b608de03b6c0dfdf6296eaf1a9",
}


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def desk_pair(path):
    """The packaged example must be the original pair, including the exact trace."""
    for ext, digest in DESK.items():
        part = path.with_suffix(ext)
        if part.stat().st_size > 32768 or fingerprint(part) != digest:
            raise ValueError(f"The recorded USB example changed: {part.name}")
    return path


def desktop(root=ROOT):
    """Call only the packaged, pinned file-review application and loader."""
    from viewer_id import FILES

    folder = root / "WRAITH"
    for name, expected in FILES.items():
        local = folder / name
        if local.resolve().parent != folder.resolve() or fingerprint(local) != expected:
            raise ValueError(f"Viewer component changed: {name}")
    return folder / DESKTOP


def viewer_args(exe, path):
    path = path.resolve(strict=True)
    if not path.name.lower().endswith((".probe.txt", ".fixture.txt")) or not path.is_file():
        raise ValueError("Select an original .probe.txt or .fixture.txt file")
    if str(path).startswith("\\\\"):
        raise ValueError("Local files only")
    return [str(exe), "--review-pid00", str(path)]


def inspect(path):
    role = "PROBE" if path.name.lower().endswith(".probe.txt") else "FIXTURE"
    with path.open("rb") as handle:
        text = handle.read(513).decode("ascii")
    clean = text.replace("\r\n", "\n").removesuffix("\n")
    if (
        len(text) > 512
        or not path.name.lower().endswith("." + role.lower() + ".txt")
        or clean.count("\n") != 1
    ):
        raise ValueError("Expected a two-line PID 00 file")
    first, last = clean.split("\n")
    summary = review.outcome(first, last, role)
    trace = path.with_suffix(".log")
    if trace.exists():
        cap = review.load(trace, role)
        if (cap.first, cap.last) != (first, last):
            raise ValueError("Summary and trace do not agree")
        if summary.code == 2:
            cap.matched()
        elif summary.code == -7:
            cap.request()
    return role, summary, last


def explain(kind, summary, raw):
    print("Isolated fixture." if kind == "FIXTURE" else "One request. File origin unverified.")
    print(raw)
    if summary.code == 2:
        print("Matching PID 00 reply. Header source 10 hex. Mask", raw.split()[-1][10:18])
        print("Advertised PIDs (hex)", ", ".join(summary.pids) or "none")
    else:
        print(summary.message)
        if summary.code == -7:
            print("The board heard itself. There is no later reply in this capture.")
        print("This outcome does not diagnose a failed PCM. Keep both files.")


def show(path, open_viewer=True):
    explain(*inspect(path))
    if open_viewer:
        exe = desktop()
        subprocess.Popen(viewer_args(exe, path), cwd=exe.parent, close_fds=True)


def check_kit():
    session.image(FIRMWARE, "PROBE")
    exe = desktop()
    kind, result, _ = inspect(desk_pair(SAMPLE))
    cap = review.load(SAMPLE.with_suffix(".log"), "FIXTURE")
    review.check(kind == "FIXTURE" and result.code == -7, "Unexpected example")
    print(cap.request())
    print("Offline checks passed for the RAM program, recorded bench result and", exe.name)
    print("No serial access. Connector voltage, wiring and vehicle readiness remain unverified.")


def bridge(loader):
    from serial.tools.list_ports import comports

    found = [
        (p.device, p.vid, p.pid, p.location, p.serial_number)
        for p in comports()
        if (p.vid, p.pid) == loader.BRIDGE
    ]
    if len(found) != 1 or not re.fullmatch(r"COM[1-9][0-9]*", found[0][0]):
        raise ValueError("Expected one Rev C CH343 USB bridge. No port opened.")
    return found[0]


def confirm(text, expected, ask):
    if ask(text).strip() != expected:
        raise ValueError("Cancelled. No repeat.")


def physical_gate(ask):
    print("""
This is an active, experimental Rev C read. A read-only command drives the bus.
The included echo does not verify output voltage. Unknown means STOP.

Continue only with all of the following independently checked on this unit.
  * Insulated keyed plug. DATA on 2, signal return on 5. No other contacts.
    R12 removed. R13 and D5 link installed. No contact with pin 16.
  * Stable USB, boost setting and wiring checked on the disconnected board.
  * Actual pulse at the disconnected plug under representative VPW load
    has been checked independently, including release. Passive 0 to 1.5 V,
    active 6.25 to 8 V, transitions within 18 us. No overvoltage.
    A software echo, an idle reading or simulated 12.6V cannot verify this.
  * Parked, parking brake set. Engine and key OFF. Vehicle lead UNPLUGGED.
    Close other serial applications. Keep USB powered through disconnection.
""")
    confirm("Only if all are verified, type CHECKED. Enter cancels > ", "CHECKED", ask)


def wait_unplug(ask):
    print("Turn the key OFF. Disconnect the vehicle plug first. Keep USB connected.")
    while True:
        try:
            if ask("After the vehicle plug is out, type OUT > ").strip() == "OUT":
                return
        except KeyboardInterrupt:
            print("\nKeep USB connected until the vehicle plug is out.")


def operate(
    loader, raw, identity, log, path, ask=input, *, get_bridge=bridge, clock=time.monotonic
):
    """Single open handle. ROM access ends before any invitation to connect."""
    if identity != get_bridge(loader):
        raise ValueError("USB bridge changed. Cancelled before opening.")
    wire = loader.serial.Serial(port=None, baudrate=115200, timeout=0.25, write_timeout=0.5)
    wire.port = identity[0]
    wire.dtr = wire.rts = False
    capture = session.Session("PROBE", wire, log, clock=clock)
    connected_possible = False
    result = None
    try:
        wire.open()
        loader.run_image(wire, raw)
        print(capture.begin())
        print("Controller idle. One 01 00 only, no automatic repetition.")
        connected_possible = True
        print("With key OFF, connect the verified plug. Turn key ON, engine OFF.")
        print("Allow any startup activity to settle. Keep the vehicle stationary.")
        print("You have 165 seconds. An empty line cancels. Nothing sends on timeout.")
        confirm("Type READ once to request supported PIDs > ", "READ", ask)
        print("Checking local idle level and bus activity. Do not unplug.")
        result = capture.finish()
        session.publish(result, path)
        explain("PROBE", result.result, result.last)
        print("Saved", path)
    finally:
        if capture.attempted and result is None:
            print("The request may have been sent. No automatic retry. Retain the trace.")
        try:
            if connected_possible:
                wait_unplug(ask)
        finally:
            wire.close()
    return result


def active(ask=input):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("A local, interactive console is required. Nothing opened.")
    raw, loader = session.image(FIRMWARE, "PROBE")
    physical_gate(ask)
    identity = bridge(loader)
    print("Selected", identity[0], "by bridge identity. USB IDs do not identify the circuit.")
    confirm(f"Confirm Rev C with the vehicle unplugged. Type {identity[0]} > ", identity[0], ask)
    folder = ROOT / "Logs"
    folder.mkdir(exist_ok=True)
    path = folder / f"Riviera-{datetime.now():%Y%m%d-%H%M%S-%f}.probe.txt"
    trace = path.with_suffix(".log")
    with trace.open("x", encoding="ascii", newline="\n") as log:
        print("Local digital edge record", trace)
        result = operate(loader, raw, identity, log, path, ask)
    print("COM port released. This image cannot send again. USB may now be removed.")
    try:
        exe = desktop()
        subprocess.Popen(viewer_args(exe, path), cwd=exe.parent, close_fds=True)
    except (OSError, ValueError, ImportError) as exc:
        print("Review file manually in WRAITH. Viewer unavailable.", exc)
    return 0 if result.result.code == 2 else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    options = parser.add_mutually_exclusive_group()
    options.add_argument(
        "--check", action="store_true", help="offline integrity and saved desk capture"
    )
    options.add_argument(
        "--desk-record", action="store_true", help="open prior evidence in the bundled file viewer"
    )
    options.add_argument(
        "--review", type=Path, help="open a saved two-line result in the file viewer"
    )
    options.add_argument(
        "--one-read", action="store_true", help="operator-led single read after electrical checks"
    )
    args = parser.parse_args()
    if args.one_read:
        return active()
    if args.desk_record or args.review:
        show(args.review or desk_pair(SAMPLE))
    else:
        check_kit()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError, OSError, ValueError, RuntimeError, ImportError) as exc:
        print("Stopped. No automatic retry.", exc, file=sys.stderr)
        sys.exit(2)
