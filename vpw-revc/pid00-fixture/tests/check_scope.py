# SPDX-License-Identifier: GPL-3.0-or-later
"""Check actual scope.c records for acquisition faults, bounded windows and optional circuit inputs."""

import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
from dataclasses import replace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from check_pulse import build
import scope

ANSWER = bytes.fromhex("48 6B 10 41 00 08 10 80 00 BB")


def run(exe, codes=(), offset=3000, fault="ok", dest=None):
    r = subprocess.run(
        [str(exe), fault, str(offset)],
        input=" ".join(map(str, codes)) + "\n",
        text=True,
        capture_output=True,
        timeout=5,
    )
    assert not r.returncode, (fault, r.returncode, r.stderr)
    lines = r.stdout.splitlines()
    if fault != "ok":
        assert lines[-1].startswith("SCOPE STOP ") and not any(" END " in s for s in lines), (
            fault,
            lines[-1],
        )
        return
    data = scope.parse(lines)
    if dest:
        with dest.open("x", encoding="ascii", newline="\n") as f:
            f.write(r.stdout)
    return data


def check(exe, folder):
    def dest(name):
        return folder / (name + ".scope.txt") if folder else None

    faults = (
        "clock send mux cal channel unit late_send overflow timeout stall wrong_rate bad_frame "
        "short no_callback"
    ).split()
    for fault in faults:
        run(exe, [3600] * 16, 750, fault)
    for offset in (0, 127, 128, 129, 191, 255, 256, 15360, 2017, 2312345, scope.WAIT - 2):
        data = run(exe, [3100] * 16, offset)
        if offset == 0:
            assert data.trigger is None and data.raw == (3100,)
            continue
        assert data.trigger == max(128, offset), (offset, data.trigger)
        assert data.raw[128] == data.raw[129] == 3100
        assert not data.frames and len(data.raw) == scope.N
    quiet = run(exe, dest=dest("synthetic-quiet"))
    assert quiet.trigger is None and quiet.raw == (28,) and not quiet.frames
    for offset in (4000, scope.WAIT - 1):
        isolated = run(exe, [4095], offset)
        assert isolated.trigger is None and isolated.overrange
        assert "Excursions" in isolated.describe()
    echo = run(exe, [4095] * 3, 2064, dest=dest("synthetic-clipped"))
    assert echo.overrange and echo.trigger == 2064 and not echo.frames
    high = run(exe, [2350] * 3000, 0, dest=dest("synthetic-high"))
    assert high.trigger == 128 and high.mv[0] > scope.DECISION and not high.frames
    weak = run(exe, [2000] * 15, 2010)
    assert not weak.frames and "0 crossings at 1620" in weak.describe()
    print(
        f"scope.c passed {len(faults)} abort conditions, 11 trigger placements and 6 quiet/high/weak cases."
    )


def analog(exe, folder):
    import numpy as np

    sys.path.insert(0, str(HERE.parents[1] / "simulation"))
    import sim
    from receiver_cases import SOURCE

    weak = replace(
        SOURCE,
        name="low divider",
        direct=True,
        v33=3.4,
        car_hi=6.25 * (1 + 5 / SOURCE.load),
        over=sim.divider(1.05, 0.95),
    )
    cases = [
        (SOURCE, True),
        (weak, True),
        (replace(SOURCE, name="open lead", lead_ohms=float("inf")), False),
        (replace(SOURCE, name="CRC fault", car_frame=ANSWER[:-1] + bytes([ANSWER[-1] ^ 1])), False),
        (replace(SOURCE, name="resistive lead", lead_ohms=100000), False),
    ]
    print("Synthetic analog replay. ADC model = interpolation, fixed offsets and saturation only.")
    for case, valid in cases:
        r = sim.run(case, ("t", "dlc", "b", "rx", "v33"))
        digital = [len(sim.rx_edges(r, case, *levels)) for levels in sim.PINS]
        total = triggers = matches = clipped = 0
        for p in range(16):
            times = (np.arange(1024) + p / 16) / scope.RATE
            mv = np.interp(times, r["t"], r["rx"]) * 1000
            for offset in (-50, 0, 50):
                code = np.clip(np.rint((mv + offset) * 4 / 3), 0, 4095).astype(int)
                export = None
                if (
                    folder
                    and p == 0
                    and offset == 0
                    and case.name in ("low divider", "CRC fault", "external")
                ):
                    export = folder / (
                        "synthetic-" + case.name.lower().replace(" ", "-") + ".scope.txt"
                    )
                result = run(exe, code, dest=export)
                total += 1
                triggers += result.trigger is not None
                clipped += result.overrange
                matched = tuple(data for _, data in result.frames)
                matches += matched == (ANSWER,)
                assert matched == ((ANSWER,) if valid else ()), (
                    case.name,
                    p,
                    offset,
                    result.describe(),
                )
        print(
            f"{case.name:18} GPIO10 peak {1000 * max(r['rx']):.0f} mV  digital edges {digital}  "
            f"triggers {triggers}/{total}  CRC matches {matches}/{total}  range flags {clipped}/{total}"
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--analog", action="store_true", help="needs the repo simulation, ngspice and NumPy"
    )
    p.add_argument("--samples", type=Path, help="directory for new synthetic *.scope.txt files")
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        exe = build(Path(tmp), "scope")
        check(exe, args.samples)
        if args.analog:
            analog(exe, args.samples)


if __name__ == "__main__":
    main()
