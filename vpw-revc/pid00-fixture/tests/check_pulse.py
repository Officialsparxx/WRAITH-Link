# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile pulse.c unmodified against host stubs, then parse its actual output."""

from pathlib import Path
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import pulse


def build(tmp, program="pulse"):
    # Quoted includes search the source directory first. Use a private copy.
    source = program + ".c"
    shutil.copyfile(HERE.parent / "firmware/main" / source, tmp / source)
    shutil.copyfile(HERE / (program + "_board.h"), tmp / "board.h")
    (tmp / "sampler.h").write_text("/* stubs in board.h */\n")
    exe = tmp / ("capture.exe" if sys.platform == "win32" else "capture")
    compiler = [os.environ["ZIG"], "cc"] if os.getenv("ZIG") else [os.environ.get("CC", "cc")]
    subprocess.run(
        [*compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", source, "-o", str(exe)],
        cwd=tmp,
        check=True,
    )
    return exe


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sample", type=Path, help="optional new file for a synthetic capture")
    args = p.parse_args()
    before = (
        "tick clock mux send cal tag truncated unarmed flush extra rate no_adc not_idle "
        "baseline warm overflow late warm_send unit channel short fire"
    ).split()
    after = "hung early release postoverflow postlost stall".split()
    captured = dict(
        normal="One local", clip="One local", missing="No local", weak="Below", residual="Residual"
    )
    with tempfile.TemporaryDirectory() as folder:
        exe = build(Path(folder))
        for case in [*before, *after, *captured]:
            result = subprocess.run(
                [str(exe), case, str(int(case not in before))],
                timeout=3,
                capture_output=True,
                text=True,
            )
            lines = result.stdout.splitlines()
            if result.returncode:
                raise AssertionError((case, result.returncode, lines[-2:], result.stderr))
            if case in captured:
                sample = pulse.parse(lines)
                assert sample.finding.startswith(captured[case]), (case, sample.finding)
                assert sample.overrange == (case == "clip")
                if case == "normal":
                    assert len(sample.runs(1620)) == 1
                    a, b = sample.runs(1620)[0]
                    assert b - a in (15, 16)
                    if args.sample:
                        with args.sample.open("x", encoding="ascii", newline="\n") as out:
                            out.write(result.stdout)
            else:
                assert lines[-1].startswith("PULSE STOP "), (case, lines[-2:])
                assert not any(s.startswith(("PULSE BEGIN", "PULSE END")) for s in lines)
    print(
        f"pulse.c host replay passed {len(before)} no-fire, {len(after)} aborted after one "
        f"start and {len(captured)} complete synthetic recordings."
    )


if __name__ == "__main__":
    main()
