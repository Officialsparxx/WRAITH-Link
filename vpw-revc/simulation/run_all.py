"""Run the complete model offline. Fail on missing results or a stale wiring table."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def main():
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    from break_every_part import CONDS, faults
    from sim import NG, FRAME, PINS

    if not NG:
        sys.exit("Install ngspice on PATH or set NGSPICE to its absolute executable path.")
    with TemporaryDirectory(prefix="vpw-cases-") as tmp:
        def run(script, *args):
            subprocess.run([sys.executable, "-B", HERE / script, *args], cwd=tmp, check=True)

        run("cold_start.py")
        if (Path(tmp) / "wiring.csv").read_text() != (HERE / "wiring.csv").read_text():
            sys.exit("The model and wiring.csv disagree. Review the circuit before redrawing.")
        run("screw_setting.py")
        run("tolerances.py")
        run("break_every_part.py", "0", "1", str(min(6, os.cpu_count() or 1)))
        results = json.loads((Path(tmp) / "fm_0.json").read_text())
        expected = {(fault, mode) for fault in faults() for mode in CONDS}
        actual = {(tuple(f), mode) for f, mode, _ in results}
        if actual != expected or len(results) != len(expected):
            sys.exit("Missing, unexpected or duplicate cases in the fault sweep.")
        errors = [row for row in results if "error" in row[2]]
        if errors:
            sys.exit(f"{len(errors)} incomplete simulations. First failure {errors[0]}")
        # The same bus waveform can reach or miss GPIO10. Never let a bus
        # timing pass count as digital reception, even on an unpowered board.
        for fault, mode, result in results:
            if mode == "car, no USB" and result["receiver"] is not None:
                sys.exit(f"Unpowered digital reception reported for {fault}")
            if mode != "car, idle":
                continue
            rx = result["receiver"]
            if tuple((p["up"], p["down"]) for p in rx) != PINS:
                sys.exit(f"Missing or duplicated input thresholds for {fault}")
            if not fault and (not result["bus_ok"] or
                              not all(p["matched"] and p["edges"] == 8 * len(FRAME) + 2 for p in rx)):
                sys.exit("Healthy reference failed the bus or GPIO10 check.")
            if fault == ["R9", "open"] and (not result["bus_ok"] or
                                            any(p["matched"] or p["edges"] for p in rx)):
                sys.exit("Open R9 must preserve bus timing and interrupt the GPIO10 path.")
        run("summary.py")


if __name__ == "__main__":
    main()
