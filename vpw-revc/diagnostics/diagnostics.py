# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline by default. Read one explicit file, rehearse, or supervise a fixed plan."""

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REV = HERE.parent
sys.path[:0] = [
    str(p)
    for p in (
        HERE,
        REV / "snapshot",
        REV / "codes",
        REV / "first-read",
        REV / "pid00-fixture",
        REV.parent,
    )
]
from examples_id import EXAMPLES
import frames
import code_log
import snapshot_log
import image_id
import code_image
import record
import code_reader
from frames import check

FROZEN = getattr(sys, "frozen", False)
ROOT = Path(sys.executable).resolve().parent if FROZEN else HERE
IMAGES = Path(sys._MEIPASS) if FROZEN else HERE / "build"
SAMPLES = {
    "short": "synthetic-native-measured-3.snapshot.tsv",
    "full": "synthetic-native-measured-17.snapshot.tsv",
    "codes": "synthetic-native-two.codes.tsv",
}
METER = """
  Rev C     /     Active vehicle experiment
  Even read-only requests drive the wire. Electrical faults can disturb
  communications or damage hardware. A previous response is insufficient
  to establish safe output levels on this assembly.

  Confirm every item before continuing.

  - Correct, insulated 2/5 plug only. No exposed contacts or pin 16.
    No R12 desk load. R7, R13, transmitter link and boost checked.
  - A separate instrument verified the disconnected plug under load.
    Passive 0 to 1.5 V, active 6.25 to 8 V, transitions within 18 us.
    No overshoot or stuck output. GPIO data cannot establish voltage.
  - Parked, brake set. Engine OFF and ignition OFF. VEHICLE PLUG OUT.
    Stable USB on the known Rev C. Other scan tools and serial apps closed.

  If any item is uncertain, press Enter. No port has been opened.
"""


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(262144), b""):
            digest.update(block)
    return digest.hexdigest()


def viewer(root):
    from review_id import FILES

    folder = root / "WRAITH"
    check(folder.resolve().parent == root.resolve(), "Viewer folder redirected")
    for name, wanted in FILES.items():
        file = folder / name
        check(
            file.resolve(strict=True).parent == folder.resolve() and sha(file) == wanted,
            "Viewer file changed. Use a clean package.",
        )
    return folder / "wraith-desktop.exe"


def local_path(path):
    # Reject network paths and possible device names before touching the filesystem.
    check(not str(path).startswith(("\\\\", "//")), "Choose a local file")
    file = Path(path)
    check(
        file.is_absolute() and file.name.lower().endswith((".snapshot.tsv", ".codes.tsv")),
        "Use one absolute local .snapshot.tsv or .codes.tsv file",
    )
    if os.name == "nt":
        check(
            len(file.drive) == 2
            and ":" not in str(file)[2:]
            and not any(Path(part).is_reserved() for part in file.parts[1:]),
            "Choose an ordinary local file",
        )
    resolved = file.resolve(strict=True)
    check(
        not str(resolved).startswith("\\\\") and resolved.is_file() and resolved.name == file.name,
        "Select the original file",
    )
    return resolved


def args_for(exe, path):
    file = local_path(path)
    flag = "--review-codes" if file.name.lower().endswith(".codes.tsv") else "--review-snapshot"
    return [str(exe), flag, str(file)]


def inspect(path, *, strict=False, show=True):
    path = local_path(path)
    log = path.with_suffix(".log")
    name = path.name.lower()
    example = any(
        x in name
        for x in (
            "synthetic",
            "example",
            "fixture",
            "demo",
            "simulated",
            "rehearsal",
            "mock",
            "practice",
        )
    )
    if not example:
        example = path.stat().st_size <= 2048 and sha(path) in EXAMPLES.values()
    if show:
        print("SYNTHETIC REHEARSAL" if example else "Saved file. Origin unverified.")
    if name.endswith(".codes.tsv"):
        with path.open("rb") as f:
            item = code_log.parse(f.read(257))
        if show:
            print("One Mode 03 fragment. Complete list unknown.")
            print("Codes in this frame", ", ".join(item.codes) or "none")
        if strict or log.exists():
            check(log.is_file() and code_log.verify_pair(log) == item, "Mode 03 trace mismatch")
        count = 1
    else:
        items = frames.load(path)
        if show:
            print(f"{len(items)} of 17 Mode 01 items recorded. Sequential observations.")
            for pair in items:
                print(f"  {pair.channel.pid:02X}   {pair.channel.name:<31} {frames.hx(pair.rx)}")
        if strict or log.exists():
            check(log.is_file(), "Missing digital trace")
            with log.open("rb") as f:
                raw = f.read(snapshot_log.MAX_LOG + 1)
            if raw.rstrip().split(b"\n")[-1].startswith(b"SNAP DONE ") or strict:
                results = snapshot_log.verify_pair(log)
                check(tuple(v.pair for v in results) == items, "Snapshot mismatch")
                if show:
                    print(f"Completed the selected {len(results)}-item plan.")
            else:
                partial = snapshot_log.prefix_only(raw)
                check(partial == items, "Saved prefix does not match the closed trace")
                if show:
                    print("Interrupted session. Only the verified prefix is available.")
        count = len(items)
    if show:
        print("Digital trace checked." if log.exists() else "Summary only. No adjacent trace.")
        print("These files do not measure the voltage at the plug.")
    return count


def launch(root, path):
    exe = viewer(root)
    args = args_for(exe, path)
    subprocess.Popen(args, cwd=exe.parent, close_fds=True)


def checks(root=ROOT, images=IMAGES):
    image_id.verified(images / "wl_snapshot.bin")
    code_image.verified(images / "wl_codes.bin")
    viewer(root)
    for name, expected in EXAMPLES.items():
        path = root / "Examples" / name
        check(sha(path) == expected, "Rehearsal files changed")
    for item, n in zip(("short", "full", "codes"), (3, 17, 1)):
        check(
            inspect(root / "Examples" / SAMPLES[item], strict=True, show=False) == n,
            "Example mismatch",
        )
    print("Offline checks passed. Two RAM images, WRAITH and three synthetic pairs.")
    print("No serial port opened. Physical conditions remain unknown.")


def choose(root, path):
    inspect(path)
    launch(root, path)


def active(root, images, ask=input):
    check(sys.stdin.isatty() and sys.stdout.isatty(), "An interactive console is required")
    print("\nSelect one operation. Enter cancels.")
    print("  3       Engine speed, coolant temperature and throttle position")
    print("  17      All advertised items once, including monitor status")
    print("  CODES   One stored-code request, first response frame only")
    selection = ask("Selection > ").strip()
    check(selection in ("3", "17", "CODES"), "Cancelled before opening a port")
    checks(root, images)
    spec = code_image if selection == "CODES" else image_id
    name = "wl_codes.bin" if selection == "CODES" else "wl_snapshot.bin"
    image, loader = spec.verified(images / name)
    folder = root / "Records"
    folder.mkdir(exist_ok=True)
    check(folder.resolve().parent == root.resolve(), "Redirected Records directory")
    with tempfile.TemporaryFile(dir=folder) as probe:
        probe.write(b"test")
        record.sync(probe)
        probe.seek(0)
        check(probe.read() == b"test", "Cannot write recordings")
    print(METER)
    check(
        ask("Only after independent verification type CHECKED > ").strip() == "CHECKED",
        "Stopped before opening a port.",
    )
    identity = record.bridge(loader)
    print("USB bridge found at", identity[0], ". Its name cannot identify the adapter.")
    check(
        ask("If this is Rev C, USB only and car unplugged, type that port > ").strip()
        == identity[0],
        "Cancelled before load.",
    )
    note = (
        "Operator attested to independent plug checks, detached USB load and parked setup. RAM "
        + spec.DIGEST
    )
    if selection == "CODES":
        saved = code_reader.new_record(loader, image, identity, folder, note, ask)
    else:
        saved = record.new_record(loader, image, identity, int(selection), folder, note, ask)
    print("The port is closed. WRAITH will review the saved file only.")
    inspect(saved, strict=True)
    launch(root, saved)


def menu(ask=input):
    print("""
    W R A I T H   /   L I N K                           Rev C   VPW
    ----------------------------------------------------------------
    1   Practice with 17 readings    Synthetic data, no hardware
    2   Practice with stored codes   Synthetic fragment, no hardware
    3   Open a local result          Drop a saved TSV at the prompt
    4   Check this kit               Offline verification only

    V   Vehicle setup                For independently checked hardware
    ----------------------------------------------------------------
    Choose once. Press Enter to close. No requests on startup.
    """)
    action = ask("Choice > ").strip().upper()
    if not action:
        return
    if action in ("1", "2"):
        key = "full" if action == "1" else "codes"
        checks()
        choose(ROOT, ROOT / "Examples" / SAMPLES[key])
    elif action == "3":
        choose(
            ROOT, ask("Drop one local .snapshot.tsv or .codes.tsv file here > ").strip().strip('"')
        )
    elif action == "4":
        checks()
    elif action == "V":
        active(ROOT, IMAGES, ask)
    else:
        raise ValueError("Unknown choice. Nothing started.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--menu", action="store_true")
    modes.add_argument("--verify", type=Path)
    modes.add_argument("--review", type=Path)
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--vehicle", action="store_true")
    modes.add_argument("--example", choices=tuple(SAMPLES))
    args = parser.parse_args()
    if args.menu:
        menu()
    elif args.vehicle:
        active(ROOT, IMAGES)
    elif args.review:
        choose(ROOT, args.review)
    elif args.verify:
        inspect(args.verify)
    elif args.example:
        checks()
        choose(ROOT, ROOT / "Examples" / SAMPLES[args.example])
    else:
        checks()


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as e:
        print(
            f"Stopped. {type(e).__name__} {e}\nKeep any saved logs. No automatic retry.",
            file=sys.stderr,
        )
        sys.exit(2)
