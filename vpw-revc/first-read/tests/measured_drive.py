# SPDX-License-Identifier: GPL-3.0-or-later
"""Drive only the Rev C model using sampled GPIO9 times. No ECU, stimulus or device I/O."""

from pathlib import Path
from dataclasses import replace
import argparse
import csv
import sys
from unittest.mock import patch
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "simulation")]
from trace_review import load, records
import sim


def run(c, drive):
    # The digital timing is observed. The drive rail, resistance, pump clock,
    # load, switching thresholds and every amplitude are assumptions.
    deck = sim.deck(c)
    pts = [(0.0, c.v33)]
    for i, t in enumerate(drive):
        at = c.start + t * 1e-6
        pts.extend([(at, pts[-1][1]), (at + 5e-8, 0 if i % 2 == 0 else c.v33)])
    tx = "PWL(" + "\n+ ".join(f"{t:.12g} {v:g}" for t, v in pts) + ")"
    expected = sim.seq(c.start, sim.FRAME, 0, c.v33)
    assert deck.count(expected) == 1
    deck = deck.replace(expected, tx)
    for pin in ("PA", "PB"):

        def control(when):
            return f"V{pin}r {pin}r 0 PWL(0 1 {when:.8g} 1 {when + 1e-7:.8g} 0)"

        assert deck.count(control(c.stop)) == 1
        deck = deck.replace(control(c.stop), control(c.start + (drive[-1] + 4) * 1e-6))
    with patch.object(sim, "deck", return_value=deck):
        r = sim.run(c, ("t", "b", "dlc", "rx", "v33"))
    t = (r["t"] - c.start) * 1e6
    focus = (t > -50) & (t < 5100)
    in_mids = (np.array(drive[::2]) + np.array(drive[1::2])) / 2
    active = np.interp(in_mids, t, r["dlc"])
    obs = []
    for up, down in sim.PINS:
        edges = sim.edges(t[focus], (r["rx"][focus] / r["v33"][focus]), up, down)
        obs.append("yes" if sim.matches_frame(edges, records.QUERY) else "no")
    rx = sim.edges(t[focus], r["rx"][focus] / r["v33"][focus], 0.5, 0.49)
    physical = sim.edges(t[focus], r["dlc"][focus])
    delta = rx - drive if len(rx) == len(drive) else None
    return [
        c.name,
        c.load,
        round(c.cap * 1e9, 3),
        round(max(r["b"][focus]), 4),
        round(min(active), 4),
        round(max(active), 4),
        round(max(r["dlc"][focus]), 4),
        sim.matches_frame(physical, records.QUERY),
        " ".join(obs),
        round(float(np.median(delta[::2])), 3) if delta is not None else "",
        round(float(np.median(delta[1::2])), 3) if delta is not None else "",
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("desk", type=Path)
    args = p.parse_args()
    recorded = load(args.desk, "FIXTURE")
    recorded.request()
    drive = recorded.times(1)
    base = sim.Case(
        "unloaded plug",
        load=1e8,
        cap=75e-12,
        lead_ohms=0.1,
        start=0.003,
        stop=0.0083,
        warm=True,
        step=5e-8,
        limit=60,
    )
    sweep = [
        base,
        replace(base, name="open lead", lead_ohms=float("inf")),
        replace(base, name="1k desk load", load=1000),
        replace(base, name="nominal VPW load", load=600, cap=8e-9),
        replace(base, name="heavier load", load=320, cap=16.1e-9),
        replace(
            base, name="weaker driver", load=320, cap=16.1e-9, v33=3.2, vto=1.55, k_sb=0.3, co=24e-6
        ),
        replace(base, name="lighter load", load=1550, cap=3.2e-9),
        replace(
            base, name="stronger driver", load=1550, cap=3.2e-9, v33=3.4, vto=0.7, k_sb=3, co=24e-6
        ),
    ]
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "modeled_case",
            "load_ohm",
            "load_nF",
            "local_data_peak_V",
            "plug_min_mid_V",
            "plug_max_mid_V",
            "plug_peak_V",
            "plug_timing_decodes",
            "local_echo_4_thresholds",
            "median_rise_us_at_50pct",
            "median_fall_us_at_49pct",
        ]
    )
    for case in sweep:
        writer.writerow(run(case, drive))
        sys.stdout.flush()


if __name__ == "__main__":
    main()
