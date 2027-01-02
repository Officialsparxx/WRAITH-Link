# SPDX-License-Identifier: GPL-3.0-or-later
"""Build one ESP32-S3 profile offline with ESP-IDF v5.5.3 and the verified common headers."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import session

ROLES = {"timer": "TIMER", "bench": "FIXTURE", "probe": "PROBE"}


def build(role, output, jobs):
    spec = session.PROFILES[ROLES[role]]
    common = ROOT.parent / "pid00-fixture" / "firmware"
    destination = output / spec.name
    if destination.exists():
        raise FileExistsError(destination)
    idf = Path(os.environ["IDF_PATH"])
    if (idf / "version.txt").read_text().strip().removeprefix("v") != "5.5.3":
        raise ValueError("Requires ESP-IDF 5.5.3")
    env = dict(os.environ, IDF_TARGET="esp32s3", IDF_COMPONENT_MANAGER="0")
    with tempfile.TemporaryDirectory(prefix="wl-read-") as scratch:
        source = Path(scratch) / "src"
        binary = Path(scratch) / "out"
        (source / "main").mkdir(parents=True)
        shutil.copyfile(ROOT / "firmware/CMakeLists.txt", source / "CMakeLists.txt")
        shutil.copyfile(common / "sdkconfig.defaults", source / "sdkconfig.defaults")
        for f in ("board.h", "clocked.h", "run.h", "pid00.h"):
            shutil.copyfile(common / "main" / f, source / "main" / f)
        for f in ("CMakeLists.txt", "first.c", "idle.h", "trace.h", "select_board.h"):
            shutil.copyfile(ROOT / "firmware/main" / f, source / "main" / f)
        subprocess.run(
            [
                "cmake",
                "-G",
                "Ninja",
                "-S",
                source,
                "-B",
                binary,
                "-DPYTHON=" + Path(sys.executable).as_posix(),
                "-DPYTHON_DEPS_CHECKED=1",
                "-DWL_ROLE=" + role,
                "-DESP_PLATFORM=1",
                "-DIDF_TARGET=esp32s3",
            ],
            check=True,
            env=env,
        )
        config = (source / "sdkconfig").read_text(encoding="utf-8").splitlines()
        for option in (
            "APP_BUILD_TYPE_RAM",
            "APP_BUILD_TYPE_PURE_RAM_APP",
            "APP_REPRODUCIBLE_BUILD",
            "FREERTOS_UNICORE",
            "ESP_CONSOLE_UART_DEFAULT",
            "IDF_TARGET_ESP32S3",
        ):
            if "CONFIG_" + option + "=y" not in config:
                raise ValueError("Missing " + option)
        subprocess.run(["cmake", "--build", binary, "--parallel", str(jobs)], env=env, check=True)
        data = (binary / spec.name).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != spec.sha:
        raise ValueError(f"Unrecognized {role} build {digest}. No export.")
    output.mkdir(exist_ok=True, parents=True)
    with destination.open("xb") as f:
        f.write(data)
    print(role, digest, destination)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("role", choices=ROLES)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=5)
    args = p.parse_args()
    if args.jobs < 1:
        p.error("Positive build concurrency required")
    build(args.role, args.output, args.jobs)
