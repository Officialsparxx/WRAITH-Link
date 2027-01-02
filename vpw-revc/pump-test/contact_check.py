# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare existing pump-off CHECK ground readings in mV. No serial or hardware access.

Only for an isolated two-wire harness. The only external load in either
loaded group is the same 1 kΩ resistor. The plug group includes both leads.
"""
import argparse
from itertools import product
from statistics import median


def loaded_mv(baseline, *, rail=3300, top=14700, bottom=10680, load=1000):
    """Ideal divider, eliminating the unknown internal pull-up using the open reading."""
    if not 0 < baseline < rail or min(top, bottom, load) <= 0:
        raise ValueError("Invalid voltage or resistance for the isolated divider.")
    # Rth is the lower leg in parallel with the inferred pull-up. A resistor
    # across DATA and GND adds a second path to ground through R9 and R10.
    rth = bottom * (1 - baseline / rail)
    return baseline / (1 + rth / (top + load))


def estimate(open_mv):
    """Sensitivity to component and rail assumptions. No ADC error model."""
    corners = [loaded_mv(mv, rail=v, top=14700 * u, bottom=10680 * d, load=1000 * r)
               for mv, v, u, d, r in product((min(open_mv), max(open_mv)),
                                            (3200, 3400), *[(.95, 1.05)] * 3)]
    return loaded_mv(median(open_mv)), min(corners), max(corners)


def compare(before, local, plug, after):
    """Compare measured groups, vetoing controls outside the modeled range."""
    groups = (before, local, plug, after)
    if any(len(g) < 3 or not all(150 <= mv <= 1500 for mv in g) for g in groups):
        raise ValueError("Expected at least three CHECK ground ok readings per group in mV.")
    # Allow one mV of rounding at the boundaries. An unstable control
    # or a response split across both controls must never earn a match.
    if max(min(before), min(after)) > min(max(before), max(after)) + 1:
        return "inconclusive: the unloaded reading did not return"
    unloaded = [*before, *after]
    low, high = max(local), min(unloaded)
    if high - low <= max(max(g) - min(g) for g in groups) + 2:
        return "inconclusive: controls are insufficiently separated or readings vary"
    # The measured reference must be plausible for this resistor. A small
    # drift or an excessive drop is inconclusive even if both loads agree.
    # ADC error outside the model can also produce an inconclusive result.
    _, expected_min, expected_max = estimate(unloaded)
    if min(local) < expected_min - 1 or low > expected_max + 1:
        return "inconclusive: the local control did not produce the expected change"
    for reference, label in ((unloaded, "unloaded"), (local, "local load")):
        if min(reference) - 1 <= min(plug) and max(plug) <= max(reference) + 1:
            return f"plug readings match the {label} readings"
    return "inconclusive: plug readings differ from both controls"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("open", "local", "plug", "reopen"):
        parser.add_argument(f"--{name}-mv", nargs="+", type=int, required=name == "open")
    args = parser.parse_args()
    if len(args.open_mv) < 3 or not all(150 <= v <= 1500 for v in args.open_mv):
        parser.error("Expected three or more unloaded CHECK ground ok values in mV.")
    other = (args.local_mv, args.plug_mv, args.reopen_mv)
    if any(other) and not all(other):
        parser.error("Comparison requires local, plug and reopened controls together.")
    nominal, lo, hi = estimate(args.open_mv)
    print(f"Reported baseline median {median(args.open_mv):g} mV (assumed unloaded)")
    print(f"Model only, 1 kohm load {nominal:.0f} mV "
          f"({lo:.0f} to {hi:.0f} mV for +/-5% parts and 3.2 to 3.4 V, excluding ADC error)")
    if all(other):
        try:
            print(compare(args.open_mv, *other))
        except ValueError as error:
            parser.error(str(error))
    else:
        print("No loaded measurements. The external path remains unknown.")
    print("This comparison cannot establish pin polarity, low contact resistance or VPW reception.")


if __name__ == "__main__":
    main()
