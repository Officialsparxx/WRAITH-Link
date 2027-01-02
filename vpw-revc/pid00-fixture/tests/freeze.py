# SPDX-License-Identifier: GPL-3.0-or-later
"""Same Rev C circuit and frozen pump state, varying how long SEND stays low.
These are prescribed fault waveforms. No claim about physical RMT operation.
"""

from pathlib import Path
import sys
from unittest.mock import patch
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "simulation"))
import sim
from break_every_part import FZ, LIGHT, SET


def response(state, duration):
    args = dict(FZ, step=2e-6, stop=0.0156 if not duration else 0.0016)
    c = sim.Case("stall", freeze=state, send=False, vset=SET, **args, **LIGHT)
    deck = sim.deck(c)
    row = next(r for r in deck.splitlines() if r.startswith("VTXs TXs 0 "))
    if duration:
        t = c.start + duration / 1e6
        assert row.endswith(" 0)")
        deck = deck.replace(row, row[:-1] + f" {t:.9g} 0 {t + 1e-7:.9g} {c.v33:g})")
    with patch.object(sim, "deck", return_value=deck):
        r = sim.run(c, ("t", "b"))
    x = (r["t"] - c.start) * 1e6
    b = r["b"]

    def last(v):
        (idx,) = np.nonzero((x >= 0) & (b >= v))
        assert len(idx) and idx[-1] < len(x) - 1
        j = idx[-1]
        return x[j] + (x[j + 1] - x[j]) * (v - b[j]) / (b[j + 1] - b[j])

    return last(3.5), last(1.5) if duration else None


if __name__ == "__main__":
    print("Pump pins,planned SEND pulse us,last above 3.5 V us,last above 1.5 V us")
    for pins in ("010", "100", "000", "110"):
        for pulse in (0, 200, 128, 64):
            above, low = response(pins, pulse)
            print(
                f"{pins[:2]},{pulse or 'stalled low'},{above:.2f}," + (f"{low:.2f}" if low else "")
            )
            assert (pulse < above < low < pulse + 30) if pulse else above > 500
