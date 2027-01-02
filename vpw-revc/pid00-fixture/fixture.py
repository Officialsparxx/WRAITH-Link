# SPDX-License-Identifier: GPL-3.0-or-later
"""Rev C single-frame test for a disconnected, instrumented fixture. Offline by default."""

import argparse
from datetime import datetime
import hashlib
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from records import ready, review, verify

IMAGE_SHA256 = "c1f8ffd8e92c76f45ac8fd717246204f9b6d6d4403de60d0d73bf7244db6eff6"


def exchange(wire, log, clock=time.monotonic):
    """Consume one versioned session. No re-arm even if UART or the ESP resets."""
    first = None
    deadline = clock() + 8
    while clock() < deadline:
        data = wire.read_until(b"\n", 194)
        if not data:
            continue
        if len(data) > 192 or not data.endswith(b"\n"):
            raise ValueError("Partial or oversized serial line")
        if first is None and not data.startswith(b"FIXTURE "):
            if data.startswith((b"LISTEN ", b"BENCH ", b"PUMP ", b"PULSE ", b"SCOPE ")):
                raise ValueError("Different firmware is active")
            continue
        line = data.removesuffix(b"\n").removesuffix(b"\r").decode("ascii")
        if "\r" in line or "\n" in line or not line.isprintable():
            raise ValueError("Invalid serial line")
        log.write(line + "\n")
        log.flush()
        if line.startswith("FIXTURE STOP "):
            raise ValueError("Firmware stopped without a completed exchange")
        if first is None:
            tag = ready(line)
            if wire.in_waiting or clock() >= deadline:
                raise ValueError("Unexpected pending records or late startup")
            first = line
            command = f"DETACHED PID00 {tag}\r".encode("ascii")
            if wire.write(command) != len(command):
                raise OSError("Incomplete command. No retry.")
            deadline = clock() + 3
        else:
            outcome = verify(first, line)
            if wire.in_waiting or clock() >= deadline:
                raise ValueError("Unexpected pending records or late result")
            return outcome
    raise TimeoutError("No complete result. No retry.")


def validate_image(path, expected=IMAGE_SHA256):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Unexpected image digest. No port opened.")
    sys.path.insert(0, str(HERE.parents[1]))
    from wraith_link import ram_loader as loader

    if loader.esptool.__version__ != "5.2.0" or loader.serial.VERSION != "3.5":
        raise ValueError("Host requires esptool 5.2.0 and pySerial 3.5")
    loader.verified_image(data)
    return data, loader


def detached(path, port, *, expected=IMAGE_SHA256, stem="fixture", operation=exchange):
    if not sys.stdin.isatty():
        raise ValueError("An interactive terminal is required")
    image, loader = validate_image(path, expected)
    if loader.ports() != [port]:
        raise ValueError("Expected the single specified CH343 bridge")
    if stem == "scope":
        print("Detached, input-only ADC experiment. Resets the S3 and listens once.")
        print("No vehicle. Requires verified Rev C wiring, power, R13 and input levels.")
    else:
        print("Detached fixture only. Resets the S3 and actively drives DATA.")
        print("Never attach to a vehicle. Only for an insulated, instrumented bench setup with")
        print("the Rev C power, wiring, idle, R13 and boost checks already verified.")
    if stem == "fixture":
        print("A passive load cannot answer. A matched frame requires an independent peer.")
    elif stem == "pulse":
        print("One 200 us pulse for the local ADC. This does not request any data.")
    if (
        input(f"Confirm isolated setup on {port} by typing DETACHED FIXTURE > ")
        != "DETACHED FIXTURE"
    ):
        raise ValueError("Cancelled before opening the port")
    root = HERE / "logs"
    root.mkdir(exist_ok=True)
    dest = root / f"{stem}-{datetime.now():%Y%m%d-%H%M%S-%f}.{stem}.txt"
    if loader.ports() != [port]:
        raise ValueError("Device list changed")
    with dest.open("x", encoding="ascii", newline="\n") as log:
        print("Local record", dest)
        wire = loader.serial.Serial(port=None, baudrate=115200, timeout=0.25, write_timeout=0.5)
        wire.port = port
        wire.dtr = wire.rts = False
        try:
            wire.open()
            loader.run_image(wire, image)
            return operation(wire, log)
        finally:
            wire.close()


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    choice = p.add_mutually_exclusive_group()
    choice.add_argument("--review", type=Path, help="review one fixture transcript offline")
    choice.add_argument(
        "--check-image", type=Path, help="verify the RAM image without opening a port"
    )
    choice.add_argument(
        "--detached",
        nargs=2,
        metavar=("IMAGE", "PORT"),
        help="interactive detached bench only, no vehicle",
    )
    args = p.parse_args()
    if args.detached:
        result = detached(Path(args.detached[0]), args.detached[1])
    elif args.review:
        with args.review.open("rb") as stream:
            result = review(stream.read(513).decode("ascii"))
    elif args.check_image:
        validate_image(args.check_image)
        print("Pinned S3 RAM image verified offline. No electrical test.")
        return 0
    else:
        p.print_help()
        return 0
    print("Isolated fixture only.", result.message)
    if result.code == 2:
        print("Advertised PIDs", ", ".join(result.pids) or "none")
        return 0
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError, OSError, ImportError, ValueError, RuntimeError) as exc:
        print("Stopped. No retry.", exc, file=sys.stderr)
        sys.exit(2)
