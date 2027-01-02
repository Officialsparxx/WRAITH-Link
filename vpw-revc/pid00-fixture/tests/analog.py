# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the exact PID00 pattern across the Rev C model and replay transitions
through the C scheduler and Python validator. No device I/O or PCM model.
Usage: python -IB tests/analog.py PATH_TO_HOST_TRACE_EXE [--cold] [--fine]
"""

from pathlib import Path
import argparse
import csv
import sys
from dataclasses import replace
from subprocess import run
from unittest.mock import patch
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "simulation")]
import sim
import records

ANSWER = bytes.fromhex("48 6B 10 41 00 08 10 80 00 BB")
W = np.array(sim.widths(records.QUERY))
CHANGE = np.cumsum(np.r_[0, W])
assert len(CHANGE) == 50 and CHANGE[-1] == 4744


def waveform(c):
    # Ideal prescribed schedule. If firmware rejected a trace early, only
    # the prefix through rejection corresponds to a possible transmission.
    release = c.start + 4744e-6
    peer = release + 1200e-6
    with patch.object(sim, "FRAME", records.QUERY):
        deck = sim.deck(c)
    for pin in ("PA", "PB"):

        def gate(at):
            return f"V{pin}r {pin}r 0 PWL(0 1 {at:.8g} 1 {at + 1e-7:.8g} 0)"

        assert deck.count(gate(c.stop)) == 1
        deck = deck.replace(gate(c.stop), gate(release))
    if c.car:

        def external(at):
            return "Vcar K0 0 " + sim.seq(at, c.car_frame, c.car_hi, c.car_lo, 6e-6)

        assert deck.count(external(c.start)) == 1
        deck = deck.replace(external(c.start), external(peer))
    with patch.object(sim, "deck", return_value=deck):
        return sim.run(c, ("t", "dlc", "rx", "v33", "b"))


def inspect(c, exe):
    r = waveform(c)
    t = (r["t"] - c.start) * 1e6
    pre = (t > -100) & (t < -0.05)
    ask = (t >= -20) & (t < 5600)
    bus = r["dlc"]
    transitions = sim.edges(t[ask], bus[ask])
    ok = sim.matches_frame(transitions, records.QUERY)
    if ok:
        measured = np.diff(transitions)
        tx_windows = bool(
            182 <= measured[0] <= 218
            and np.all((49 <= measured[W == 64]) & (measured[W == 64] <= 79))
            and np.all((112 <= measured[W == 128]) & (measured[W == 128] <= 145))
        )
    else:
        tx_windows = False
    middle = np.interp((CHANGE[:-1] + W / 2), t, bus)
    # J1850 9.3.3 Table 6. A missing crossing is a failed check, not zero slew.
    wide = sim.edges(t[ask], bus[ask], 1.5, 1.5)
    narrow = sim.edges(t[ask], bus[ask], 6.25, 6.25)
    transition = None
    if len(wide) == len(narrow) == 50:
        transition = float(np.max(np.abs(wide - narrow)))
    peak = float(np.max(bus[ask]))
    final = np.flatnonzero(ask & (bus > 1.5))
    checks = []
    for up, down in sim.PINS:
        edges = sim.rx_edges(r, c, up, down) - c.start * 1e6
        if len(edges) and edges[0] < 0:
            raise RuntimeError("Observed activity before the query")
        data = "".join(f"{x:.7f}\n" for x in edges)
        line = run(
            [str(exe)], input=data, text=True, capture_output=True, check=True, timeout=5
        ).stdout.rstrip()
        result = records.verify("FIXTURE READY 1 1234ABCD 0", line)
        checks.append(result.code)
    return dict(
        case=c.name,
        load_ohm=c.load,
        cap_nF=round(c.cap * 1e9, 2),
        pre_V=round(float(np.max(bus[pre])), 4),
        active_mid_min_V=round(float(min(middle[::2])), 4),
        active_mid_max_V=round(float(max(middle[::2])), 4),
        peak_V=round(peak, 4),
        passive_mid_max_V=round(float(max(middle[1::2])), 4),
        final_above_1v5_us=round(float(t[final[-1]] - 4744), 2) if len(final) else "",
        query_matches=bool(ok),
        tx_widths=tx_windows,
        max_transition_us="" if transition is None else round(transition, 3),
        electrical_screen=bool(
            tx_windows
            and transition is not None
            and transition <= 18
            and min(middle[::2]) >= 6.25
            and peak <= 8.0
            and max(middle[1::2]) <= 1.5
        ),
        rx_peak_V=round(float(np.max(r["rx"][ask])), 4),
        high_input_headroom_V=round(float(np.min(r["v33"][ask] + 0.3 - r["rx"][ask])), 4),
        codes=" ".join(map(str, checks)),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trace", type=Path)
    p.add_argument("--cold", action="store_true")
    p.add_argument("--fine", action="store_true")
    args = p.parse_args()
    begin = 0.061 if args.cold else 0.003
    step = 0.1e-6 if args.fine else 0.5e-6
    case = sim.Case(
        "nominal fixture",
        load=600,
        cap=8e-9,
        car=True,
        car_frame=ANSWER,
        lead_ohms=0.1,
        start=begin,
        stop=begin + 0.016,
        step=step,
        limit=90,
        warm=not args.cold,
    )
    jobs = [
        case,
        replace(case, name="same load no peer", car=False),
        replace(case, name="open lead", lead_ohms=float("inf")),
        replace(case, name="one kilohm only", load=1000, cap=0.1e-9, car=False),
        # Legacy MC33390 test loads for comparison with earlier results.
        replace(case, name="NXP heavy test", load=257, cap=20.2e-9),
        replace(case, name="NXP light test", load=1380, cap=3.6e-9),
        replace(
            case,
            name="NXP heavy weak drive",
            load=257,
            cap=20.2e-9,
            v33=3.2,
            vto=1.55,
            k_sb=0.3,
            co=24e-6,
        ),
        replace(
            case,
            name="NXP light strong drive",
            load=1380,
            cap=3.6e-9,
            v33=3.4,
            vto=0.7,
            k_sb=3,
            co=24e-6,
        ),
        # The 25.38 kOhm board path is in parallel with the external load.
        # 320 || 25380 = 316 Ohm. Allow margin for the input capacitance.
        replace(case, name="SAE range heavy", load=320, cap=16.1e-9),
        replace(case, name="SAE range light", load=1550, cap=3.2e-9),
        replace(
            case,
            name="SAE range weak drive",
            load=320,
            cap=16.1e-9,
            v33=3.2,
            vto=1.55,
            k_sb=0.3,
            co=24e-6,
        ),
        replace(
            case,
            name="SAE range strong drive",
            load=1550,
            cap=3.2e-9,
            v33=3.4,
            vto=0.7,
            k_sb=3,
            co=24e-6,
        ),
        replace(
            case,
            name="opposed resistors low divider",
            v33=3.4,
            car_hi=7.27,
            over=sim.divider(1.05, 0.95),
        ),
        replace(case, name="peer wrong CRC", car_frame=ANSWER[:-1] + bytes([ANSWER[-1] ^ 1])),
        replace(case, name="R9 open", fault=("R9", "open")),
    ]
    writer = None
    rows = []
    for c in jobs:
        row = inspect(c, args.trace.resolve())
        if writer is None:
            writer = csv.DictWriter(sys.stdout, fieldnames=row.keys(), lineterminator="\n")
            writer.writeheader()
        writer.writerow(row)
        sys.stdout.flush()
        rows.append(row)
    assert rows[0]["codes"] == "2 2 2 2"
    assert rows[1]["codes"] == rows[2]["codes"] == "-7 -7 -7 -7"
    assert rows[1]["query_matches"] and not rows[2]["query_matches"]
    assert rows[-2]["codes"] == "-9 -9 -9 -9"
    assert rows[-1]["codes"] == "-2 -2 -2 -2"


if __name__ == "__main__":
    main()
