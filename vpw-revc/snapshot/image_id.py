# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify one reviewed release offline without enumerating serial ports."""

from hashlib import sha256
from pathlib import Path
import sys

DIGEST = "202938b02ea96052a893d11cb01d25425b59dade276540b3dd8e06e540ccc0e8"
SIZE = 129120


def verified(path):
    from frames import PLAN, check, request

    file = Path(path)
    check(file.stat().st_size == SIZE, "Unexpected controller size")
    with file.open("rb") as stream:
        image = stream.read(SIZE + 1)
    check(sha256(image).hexdigest() == DIGEST, "Unrecognized controller image")
    check(
        image.count(b"SNAP READY 1") == 1 and image.count(b"RIVIERA SNAP ") == 2,
        "Missing snapshot profile",
    )
    check(
        all(
            x not in image
            for x in (
                b"PROBE READY",
                b"FIXTURE READY",
                b"ONE PID00",
                b"ELM327",
                bytes.fromhex("686AF1010017"),
            )
        ),
        "Mixed controller roles",
    )
    check(all(image.count(request(ch)) == 1 for ch in PLAN), "Missing or duplicated channel")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from wraith_link import ram_loader

    check(
        ram_loader.esptool.__version__ == "5.2.0" and ram_loader.serial.VERSION == "3.5",
        "Unexpected loader versions",
    )
    return ram_loader.verified_image(image), ram_loader
