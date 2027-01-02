# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline RAM image build. The host only accepts the reviewed digest."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
FIRST = HERE.parent / "first-read/firmware/main"
FIXTURE = HERE.parent / "pid00-fixture/firmware"


def stage(src, *, stub=None):
    """Use the first-read pin sampler and scheduler unchanged in the new profile."""
    main = src / "main"
    main.mkdir(parents=True, exist_ok=False)
    for f in ("CMakeLists.txt", "main/CMakeLists.txt", "main/snapshot.c"):
        shutil.copyfile(HERE / "firmware" / f, src / f)
    # run.h includes "pid00.h". Bind that dependency only in this temporary
    # tree. The original PID00-only protocol and images stay untouched.
    shutil.copyfile(HERE / "firmware/main/packet.h", main / "pid00.h")
    shutil.copyfile(FIXTURE / "main/run.h", main / "run.h")
    shutil.copyfile(FIRST / "trace.h", main / "trace.h")
    if stub is not None:
        shutil.copyfile(stub, main / "board.h")
        (main / "idle.h").write_text("/* The stub implements idle_mv. */\n", encoding="ascii")
    else:
        shutil.copyfile(FIRST / "idle.h", main / "idle.h")
        for name in ("board.h", "clocked.h"):
            shutil.copyfile(FIXTURE / "main" / name, main / name)
        shutil.copyfile(FIXTURE / "sdkconfig.defaults", src / "sdkconfig.defaults")


def compile_image(scratch, jobs):
    env = dict(os.environ, IDF_TARGET="esp32s3", IDF_COMPONENT_MANAGER="0")
    if (Path(env["IDF_PATH"]) / "version.txt").read_text().strip().removeprefix("v") != "5.5.3":
        raise ValueError("Requires ESP-IDF 5.5.3")
    source, out = scratch / "src", scratch / "out"
    stage(source)
    subprocess.run(
        [
            "cmake",
            "-G",
            "Ninja",
            "-S",
            source,
            "-B",
            out,
            "-DPYTHON=" + Path(sys.executable).as_posix(),
            "-DPYTHON_DEPS_CHECKED=1",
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
        if f"CONFIG_{option}=y" not in config:
            raise ValueError("Missing build option " + option)
    subprocess.run(["cmake", "--build", out, "--parallel", str(jobs)], check=True, env=env)
    return (out / "wl_snapshot.bin").read_bytes()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--jobs", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("Positive concurrency required")
    sys.path.insert(0, str(HERE))
    from image_id import DIGEST

    with TemporaryDirectory(prefix="wl-snap-") as tmp:
        content = compile_image(Path(tmp), args.jobs)
    digest = sha256(content).hexdigest()
    if digest != DIGEST:
        raise ValueError(f"Unrecognized snapshot image {digest}. No export.")
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "wl_snapshot.bin").open("xb") as f:
        f.write(content)
    print("Verified ESP32-S3 snapshot", digest)
