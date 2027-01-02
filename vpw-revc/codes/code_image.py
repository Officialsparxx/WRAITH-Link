# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify one reviewed release offline without enumerating serial ports."""

from hashlib import sha256
from pathlib import Path
import sys

DIGEST = "497dc754ebf3ad0dc8a27088fe07f75066ce7e684749a834407f9c16293b3993"
SIZE = 128016


def verified(path):
    from code_log import QUERY, check, checked

    file = Path(path)
    check(file.stat().st_size == SIZE, "Unexpected controller size")
    with file.open("rb") as stream:
        image = stream.read(SIZE + 1)
    check(sha256(image).hexdigest() == DIGEST, "Unrecognized controller image")
    check(
        image.count(b"CODES READY 1") == 1
        and image.count(b"RIVIERA CODES ") == 1
        and image.count(b"ONE MODE03 ") == 1
        and image.count(QUERY) == 1,
        "Wrong code reader role",
    )
    check(
        all(
            x not in image
            for x in (
                b"PROBE READY",
                b"FIXTURE READY",
                b"ONE PID00",
                b"SNAP READY",
                b"ELM327",
                checked(bytes.fromhex("686AF104")),
            )
        ),
        "Mixed controller roles",
    )
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from wraith_link import ram_loader

    check(
        ram_loader.esptool.__version__ == "5.2.0" and ram_loader.serial.VERSION == "3.5",
        "Unexpected loader versions",
    )
    return ram_loader.verified_image(image), ram_loader
