"""Build the RAM image offline with the installed PlatformIO ESP-IDF 5.5 toolchain."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

PIO = Path(os.environ.get("PLATFORMIO_CORE_DIR", Path.home() / ".platformio"))
PACKAGES = PIO / "packages"
IDF = PACKAGES / "framework-espidf"


def build(project_dir, target):
    """Build a named ESP32-S3 RAM project, keeping its sources and binary together."""
    version = (IDF / "version.txt").read_text().strip()
    venv = PIO / "penv" / f".espidf-{version}"
    python = venv / "Scripts" / "python.exe"
    bins = [python.parent, PACKAGES / "tool-cmake/bin", PACKAGES / "tool-ninja",
            PACKAGES / "toolchain-xtensa-esp-elf/bin", PACKAGES / "toolchain-esp32ulp/bin"]
    env = dict(os.environ, IDF_PATH=str(IDF), IDF_PYTHON_ENV_PATH=str(venv),
               ESP_ROM_ELF_DIR=str(PACKAGES / "tool-esp-rom-elfs"),
               IDF_COMPONENT_MANAGER="0", IDF_TARGET="esp32s3",
               PATH=os.pathsep.join([*map(str, bins), os.environ["PATH"]]))
    cmake = str(bins[1] / "cmake.exe")
    # A short private build path avoids the ESP-IDF tools' limits on Windows.
    with tempfile.TemporaryDirectory(prefix="wlram-") as temp:
        src = Path(temp) / "src"
        out = Path(temp) / "out"
        shutil.copytree(project_dir / "firmware", src,
                        ignore=shutil.ignore_patterns("build", "sdkconfig", "sdkconfig.old"))
        subprocess.run([cmake, "-G", "Ninja", "-S", str(src), "-B", str(out),
                        f"-DPYTHON={python.as_posix()}", "-DPYTHON_DEPS_CHECKED=1",
                        "-DESP_PLATFORM=1", "-DIDF_TARGET=esp32s3"], env=env, check=True)
        config = (src / "sdkconfig").read_text(encoding="utf-8").splitlines()
        for flag in ["CONFIG_APP_BUILD_TYPE_RAM=y", "CONFIG_APP_BUILD_TYPE_PURE_RAM_APP=y",
                     "CONFIG_IDF_TARGET_ESP32S3=y", "CONFIG_ESP_CONSOLE_UART_DEFAULT=y"]:
            if flag not in config:
                raise RuntimeError(f"Missing build setting {flag}")
        subprocess.run([cmake, "--build", str(out), "--parallel", "5"], env=env, check=True)
        image = out / (target + ".bin")
        subprocess.run([str(python), "-m", "esptool", "--chip", "esp32s3", "image-info",
                        str(image)], env=env, check=True)
        shutil.copyfile(image, project_dir / image.name)
