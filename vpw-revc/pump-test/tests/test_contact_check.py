# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated two-terminal load comparison. No USB or vehicle access."""
from dataclasses import replace
from itertools import product
from math import inf
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "simulation")]
import contact_check as check
import sim


class ContactCheck(unittest.TestCase):
    def test_only_report_a_control_match_when_readings_are_stable(self):
        open_ = [660, 661, 660]
        local = [427, 428, 427]
        def result(plug, after=open_, reference=local):
            return check.compare(open_, reference, plug, after)
        self.assertIn("match the local load", result([427, 427, 428]))
        self.assertIn("match the unloaded", result(open_))
        for observation in (result([515] * 3), result([427, 660, 427]),
                            result(local, [600] * 3), result(local, reference=open_),
                            result([656] * 3, reference=[656] * 3),
                            result([150] * 3, reference=[150] * 3)):
            self.assertTrue(observation.startswith("inconclusive"), observation)
        for invalid in ([], [427], [427, 427, 0], [427, 1501, 427]):
            with self.assertRaises(ValueError):
                result(invalid)

    def test_invalid_divider_values_rejected(self):
        with self.assertRaises(ValueError):
            check.loaded_mv(3300)
        with self.assertRaises(ValueError):
            check.loaded_mv(650, load=-1)

    @patch.dict(sim.ALT)
    def test_isolated_resistor_at_both_ends_of_the_leads(self):
        def read(case):
            r = sim.run(case, ("t", "rx", "v33"))
            return r["rx"][-1] * 1000

        # Restrict the pull-up to the joint fixture. Neither the real
        # listener nor the default circuit model has this path enabled.
        for pull in (30000, 45000, 80000):
            sim.ALT[str(pull)] = {**sim.PARTS, "Rpullup": ("R", pull, {"1": "RX", "2": "V33"})}

        # In an isolated two-terminal loop both lead resistances are in
        # series. Opening either lead disconnects the external load.
        base = sim.Case("joint", send=False, pump=False, load=1000, cap=60e-12,
                        start=.0001, stop=.03, step=20e-6)
        drops = []
        for pull, rail, k in product((30000, 45000, 80000), (3.2, 3.4), (-.05, .05)):
            c = replace(base, alt=str(pull), v33=rail,
                        over=sim.divider(1+k, 1-k), load=1000*(1+k))
            open_mv = read(replace(c, load=1e10))
            local = read(c)
            far = read(replace(c, lead_ohms=.2))
            broken = read(replace(c, lead_ohms=inf))
            nominal, lo, hi = check.estimate([open_mv])
            self.assertLess(nominal, open_mv)
            self.assertTrue(lo - 1 <= far <= hi + 1, (c, far, lo, hi))
            self.assertAlmostEqual(local, far, delta=1)
            self.assertAlmostEqual(open_mv, broken, delta=1)
            drops.append(open_mv - far)
        print(f"{len(drops)} modeled joints, loaded shift {min(drops):.0f} to {max(drops):.0f} mV")
        # Success at microamp currents is weak evidence about resistance.
        c = replace(base, alt="45000")
        self.assertLess(abs(read(replace(c, lead_ohms=100)) - read(c)), 2)
        for ref in ("R9", "R10"):
            bad = replace(c, fault=(ref, "open"))
            self.assertAlmostEqual(read(bad), read(replace(bad, load=1e10)), delta=1)


if __name__ == "__main__":
    unittest.main()
