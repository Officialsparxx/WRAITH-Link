# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate explicitly synthetic fragments for reader interoperation checks."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from code_log import Fragment, checked, parse

SAMPLES = {
    "empty": ("000000000000", ()),
    "one": ("030000000000", ("P0300",)),
    "two": ("1234C1230000", ("P1234", "U0123")),
    "three": ("4002A55A0026", ("C0002", "B255A", "P0026")),
}


def export(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, (payload, expected) in SAMPLES.items():
        fragment = Fragment(checked(bytes.fromhex("486B1043" + payload)), 4112, 15823, 7)
        if fragment.codes != expected:
            raise ValueError("Unexpected formatted code")
        path = folder / f"synthetic-{name}.codes.tsv"
        if not path.exists():
            with path.open("xb") as output:
                output.write(fragment.as_bytes())
        if parse(path.read_bytes()) != fragment:
            raise ValueError("Fixture mismatch")
        print(path.name, "synthetic only")


if __name__ == "__main__":
    export(Path(sys.argv[1]))
