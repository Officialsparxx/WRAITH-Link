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
    from sim import NG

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
        run("summary.py")


if __name__ == "__main__":
    main()
