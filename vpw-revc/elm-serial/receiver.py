# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a pinned ELM-style VPW receiver image. Offline unless --detached is explicit."""

import argparse
import hashlib
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
IMAGE_SHA256 = "f552b17d5b6f413d87c1a9097d75f43ed2bc649acaca428e434f102c0f595b5f"
SIM_VBAT_SHA256 = "43a2ad750f864bfe4c1ecc38ebfe6e12c7000445e795d05aa217b4749dc557de"
BANNER = b"ELM327-compatible WRAITH-Link RX"
SIM_VBAT_BANNER = BANNER + b" VBAT-SIM"
BAUD = 38400


def validate(path, simulated_voltage=False):
    image = path.read_bytes()
    digest = SIM_VBAT_SHA256 if simulated_voltage else IMAGE_SHA256
    banner = SIM_VBAT_BANNER if simulated_voltage else BANNER
    if hashlib.sha256(image).hexdigest() != digest:
        raise ValueError("Unrecognized receiver image. No port opened.")
    if (
        banner + b"\0" not in image
        or b"WRAITH-Link SIM" in image
        or b"ATMA" not in image
        or (b"12.6V\0" in image) != simulated_voltage
    ):
        raise ValueError("Wrong application profile")
    sys.path.insert(0, str(ROOT))
    from wraith_link import ram_loader as loader

    if loader.esptool.__version__ != "5.2.0" or loader.serial.VERSION != "3.5":
        raise ValueError("Host requires esptool 5.2.0 and pySerial 3.5")
    loader.verified_image(image)
    return image, loader


def identify(wire, simulated_voltage=False):
    """Same handle from ROM load to identification. No vehicle-level commands."""
    wire.baudrate = BAUD
    wire.timeout = 1
    wire.reset_input_buffer()
    banner = SIM_VBAT_BANNER if simulated_voltage else BANNER
    commands = [(b"ATZ\r", banner), (b"ATI\r", banner)]
    if simulated_voltage:
        commands.append((b"AT RV\r", b"12.6V"))
    for command, expected in commands:
        if wire.in_waiting or wire.write(command) != len(command):
            raise OSError("Unexpected serial data or incomplete write")
        wire.flush()
        reply = wire.read_until(b">", 96)
        # Another client may have disabled echo. ATZ restores it for ATI.
        allowed = {command + expected + b"\r>"}
        if command == b"ATZ\r":
            allowed.add(expected + b"\r>")
        if reply not in allowed or wire.in_waiting:
            raise ValueError("Missing, damaged or unexpected receiver identity")


def detached(image, loader, port, simulated_voltage=False):
    if not sys.stdin.isatty() or loader.ports() != [port]:
        raise ValueError("Requires a terminal and exactly the specified CH343")
    print("Disconnected Rev C only. A USB bridge reset and RAM load will occur.")
    print("This profile inhibits SEND and the pump. Keep vehicle leads disconnected.")
    confirm = "DETACHED RX"
    if simulated_voltage:
        print("VBAT-SIM returns a fixed fictional 12.6V to third-party apps.")
        print("Never use this as a battery reading or a power safeguard.")
        confirm = "DETACHED VBAT-SIM"
    if input(f"Type {confirm} for {port} > ") != confirm:
        raise ValueError("Cancelled before opening any port")
    if loader.ports() != [port]:
        raise ValueError("Bridge selection changed")
    wire = loader.serial.Serial(port=None, baudrate=115200, timeout=0.25, write_timeout=0.5)
    wire.port = port
    wire.dtr = wire.rts = False
    try:
        wire.open()
        loader.run_image(wire, image)
        time.sleep(0.6)
        identify(wire, simulated_voltage)
    finally:
        wire.close()
    if simulated_voltage:
        print("VBAT-SIM identity and fictional 12.6V response verified. Port released.")
    else:
        print("RX identity verified on the loader handle. Port released.")
    print("38400 8N1. Reset or power loss clears the RAM profile.")
    print("A new client must identify the adapter independently. No vehicle communication tested.")


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument(
        "--simulate-voltage",
        action="store_true",
        help="require the separate VBAT-SIM lab image, with fictional 12.6V",
    )
    opt = p.add_mutually_exclusive_group()
    opt.add_argument("--check-image", type=Path, help="verify the S3 RAM image offline")
    opt.add_argument(
        "--detached", nargs=2, metavar=("IMAGE", "PORT"), help="isolated RX profile only"
    )
    args = p.parse_args()
    if args.check_image:
        validate(args.check_image, args.simulate_voltage)
        name = "RX VBAT-SIM (fictional voltage)" if args.simulate_voltage else "RX"
        print(f"Pinned S3 {name} image verified offline. No hardware accessed.")
    elif args.detached:
        image, loader = validate(Path(args.detached[0]), args.simulate_voltage)
        detached(image, loader, args.detached[1], args.simulate_voltage)
    else:
        p.print_help()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError, ValueError, ImportError, OSError, RuntimeError) as exc:
        print("Stopped. No retry.", exc, file=sys.stderr)
        sys.exit(2)
