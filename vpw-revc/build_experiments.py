# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline ESP-IDF 5.5.3 build and digest check. No device discovery, loading or flashing."""

import argparse
import ast
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
PROFILES = {
    "rx": ("elm-serial", "link_elm", "receiver.py", []),
    "rx-vbat-sim": ("elm-serial", "link_rx_vbat_sim", "receiver.py", ["-DWRAITH_BENCH_VBAT=ON"]),
    "scope": ("pid00-fixture", "fixture_scope", "scope.py", ["-DWRAITH_SCOPE=ON"]),
    "pulse": ("pid00-fixture", "fixture_pulse", "pulse.py", ["-DWRAITH_PULSE=ON"]),
    "pid00": ("pid00-fixture", "fixture_pid00", "fixture.py", []),
}


def pinned(script, key="IMAGE_SHA256"):
    # Read the literal without executing the launcher or importing serial.
    tree = ast.parse(script.read_text(encoding="utf-8"))
    values = [
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and getattr(node.targets[0], "id", None) == key
    ]
    if len(values) != 1 or len(values[0]) != 64:
        raise ValueError(f"Missing unique digest in {script.name}")
    return values[0]


def compile_profile(profile, destination, jobs):
    directory, name, script, flags = PROFILES[profile]
    project = ROOT / directory
    key = "SIM_VBAT_SHA256" if profile == "rx-vbat-sim" else "IMAGE_SHA256"
    expected = pinned(project / script, key)
    sdk = Path(os.environ["IDF_PATH"])
    if (sdk / "version.txt").read_text().strip() != "5.5.3":
        raise ValueError("This experiment uses ESP-IDF 5.5.3")
    env = dict(os.environ, IDF_TARGET="esp32s3", IDF_COMPONENT_MANAGER="0")
    output = destination / (name + ".bin")
    if output.exists():
        raise FileExistsError(f"Choose a fresh output directory. Already present: {output}")
    with tempfile.TemporaryDirectory(prefix="wl-exp-") as temp:
        src, build = Path(temp) / "src", Path(temp) / "out"
        shutil.copytree(
            project / "firmware",
            src,
            ignore=shutil.ignore_patterns("build", "sdkconfig", "sdkconfig.old"),
        )
        subprocess.run(
            [
                "cmake",
                "-G",
                "Ninja",
                "-S",
                str(src),
                "-B",
                str(build),
                "-DPYTHON=" + Path(sys.executable).as_posix(),
                "-DPYTHON_DEPS_CHECKED=1",
                "-DESP_PLATFORM=1",
                "-DIDF_TARGET=esp32s3",
                *flags,
            ],
            check=True,
            env=env,
        )
        config = (src / "sdkconfig").read_text(encoding="utf-8").splitlines()
        for option in (
            "APP_BUILD_TYPE_RAM",
            "APP_BUILD_TYPE_PURE_RAM_APP",
            "IDF_TARGET_ESP32S3",
            "ESP_CONSOLE_UART_DEFAULT",
            "FREERTOS_UNICORE",
            "APP_REPRODUCIBLE_BUILD",
        ):
            if f"CONFIG_{option}=y" not in config:
                raise ValueError(f"Missing config setting {option}")
        subprocess.run(
            ["cmake", "--build", str(build), "--parallel", str(jobs)], check=True, env=env
        )
        data = (build / (name + ".bin")).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected:
        raise ValueError(f"{profile} built as {digest}, expected {expected}. No image exported.")
    destination.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as f:
        f.write(data)
    print(f"{profile}  {digest}  {output}", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("profile", choices=PROFILES)
    p.add_argument("--output", required=True, type=Path, help="new image output directory")
    p.add_argument("--jobs", type=int, default=5)
    args = p.parse_args()
    if args.jobs < 1:
        p.error("jobs must be positive")
    try:
        compile_profile(args.profile, args.output.resolve(), args.jobs)
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        p.exit(2, f"Build stopped. {exc}\n")
