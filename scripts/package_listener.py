"""Build the offline x64 listener. Does not connect to a serial port."""
from hashlib import sha256
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile
import argparse
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "vpw-revc"
LISTENER = ADAPTER / "car-listen"
APP = "WRAITH-Link-Listener"
PACKAGE = "WRAITH-Link-RevC-0.1.2-windows-x64"
LOCK = ROOT / "requirements-windows.lock"
LAUNCHERS = {
    "01 Check Laptop.cmd": "--check",
    "02 Desk Check.cmd": "--desk",
    "03 Start Listener.cmd": "",
}


def dependencies():
    for requirement in LOCK.read_text(encoding="ascii").splitlines():
        name, version = requirement.split("==")
        dist = distribution(name)
        if dist.version != version:
            raise RuntimeError(f"Need {requirement}, found {dist.version}")
        yield name, dist


def notices(folder):
    target = folder / "licenses"
    shutil.copytree(ROOT / "licenses", target)
    shutil.copyfile(ROOT / "LICENSE", folder / "LICENSE.txt")
    shutil.copyfile(ROOT / "THIRD-PARTY.md", folder / "THIRD-PARTY.md")
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", target / "Python.txt")
    for name, dist in dependencies():
        found = False
        for item in dist.files or []:
            if not item.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")):
                continue
            if not item.parts[0].endswith(".dist-info"):
                continue
            shutil.copyfile(dist.locate_file(item), target / f"{name}-{dist.version}-{item.name}.txt")
            found = True
        # pySerial 3.5 omits its BSD license from the wheel.
        if not found and not (name == "pyserial" and (target / "pySerial-BSD.txt").is_file()):
            raise RuntimeError(f"Missing notice for {name}")


def source_archive(folder):
    # Bundle the listener and loader sources for offline inspection. Keep unrelated
    # bench programs, generated images, local settings and real captures out.
    files = [ROOT / relative for relative in (
        "LICENSE", "THIRD-PARTY.md", "requirements-windows.lock",
        "scripts/package_listener.py", "scripts/START-HERE.txt",
        "wraith_link/__init__.py", "wraith_link/build.py", "wraith_link/ram_loader.py",
        "wraith_link/serial_link.py", "vpw-revc/car-listen/README.md",
        "vpw-revc/car-listen/listen.py", "vpw-revc/car-listen/firmware/CMakeLists.txt",
        "vpw-revc/car-listen/firmware/sdkconfig.defaults",
        "vpw-revc/car-listen/firmware/main/CMakeLists.txt",
        "vpw-revc/car-listen/firmware/main/listen.c",
    )]
    files.extend(sorted((ROOT / "licenses").glob("*.txt")))
    with ZipFile(folder / "sources.zip", "w", ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, "WRAITH-Link/" + path.relative_to(ROOT).as_posix())
        # Include the exact Python sources for the imported GPL esptool library.
        dist = distribution("esptool")
        for path in dist.files:
            if path.parts[0] == "esptool" and path.suffix == ".py":
                archive.write(dist.locate_file(path), f"esptool-{dist.version}/{path.as_posix()}")
        archive.write(folder / "licenses" / f"esptool-{dist.version}-LICENSE.txt",
                      f"esptool-{dist.version}/LICENSE")


def build(temp):
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
        "--console", "--onedir", "--noupx", "--log-level", "WARN",
        "--name", APP, "--specpath", str(temp), "--distpath", str(temp / "dist"),
        "--workpath", str(temp / "work"), "--paths", str(ROOT),
        "--add-data", f"{LISTENER / 'car_listen.bin'}:.",
        "--collect-submodules", "esptool.targets", "--hidden-import", "wraith_link.ram_loader",
        "--exclude-module", "pump_test", "--exclude-module", "serial.tools.list_ports_osx",
        "--exclude-module", "wraith_link.build", str(LISTENER / "listen.py"),
    ], cwd=temp, check=True)
    folder = temp / "dist" / APP
    for filename, flag in LAUNCHERS.items():
        script = ('@echo off\nsetlocal\n'
                  'cd /d "%~dp0" || exit /b 1\n'
                  f'"%~dp0{APP}.exe" {flag}\n'
                  'set "result=%ERRORLEVEL%"\npause\nexit /b %result%\n')
        (folder / filename).write_text(script, encoding="ascii", newline="\r\n")
    shutil.copyfile(ROOT / "scripts/START-HERE.txt", folder / "START-HERE.txt")
    shutil.copyfile(ADAPTER / "obd-plug-picture.png", folder / "Plug-orientation.png")
    notices(folder)
    source_archive(folder)
    images = list(folder.rglob("*.bin"))
    if len(images) != 1 or images[0].read_bytes() != (LISTENER / "car_listen.bin").read_bytes():
        raise RuntimeError("Expected the listener as the only firmware image")
    exe = folder / f"{APP}.exe"
    subprocess.run([exe, "--image"], cwd=temp, check=True, timeout=30)
    quit_test = subprocess.run([exe], cwd=temp, input="q\n", text=True, capture_output=True, timeout=30)
    if quit_test.returncode != 1 or "Q to quit" not in quit_test.stdout or "Loading the listener" in quit_test.stdout:
        raise RuntimeError(f"Cancel test failed: {quit_test.stdout} {quit_test.stderr}")
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    output = parser.parse_args().output.resolve()
    if sys.platform != "win32" or platform.machine().upper() not in {"AMD64", "X86_64"} or sys.maxsize < 2**32:
        parser.error("Use Windows and x64 Python.")
    list(dependencies())  # Fail before starting a build with unexpected versions.
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="wraith-link-") as scratch:
        temp = Path(scratch)
        folder = build(temp)
        package = temp / f"{PACKAGE}.zip"
        with ZipFile(package, "w", ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    archive.write(path, PACKAGE + "/" + path.relative_to(folder).as_posix())
        with ZipFile(package) as archive:
            if archive.testzip():
                raise RuntimeError("Corrupt output")
        digest = sha256(package.read_bytes()).hexdigest()
        shutil.copyfile(package, output / package.name)
        (output / "SHA256SUMS.txt").write_text(f"{digest}  {package.name}\n", encoding="ascii")
        print(output / package.name, digest)


if __name__ == "__main__":
    main()
