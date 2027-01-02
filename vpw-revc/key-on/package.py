# SPDX-License-Identifier: GPL-3.0-or-later
"""Create the Windows key-on recorder. Does not open a port, load an ESP or package any active image."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCOPE = HERE.parent / "pid00-fixture"
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "scripts"), str(SCOPE)]
from package_listener import dependencies, notices
import key_on

APP = "WRAITH-Key-On"
LAUNCH = "1 - Record key-on - receive only.cmd"


def source(folder):
    notices(folder)
    files = [
        ROOT / p
        for p in (
            "LICENSE",
            "THIRD-PARTY.md",
            "requirements-windows.lock",
            "wraith_link/__init__.py",
            "wraith_link/ram_loader.py",
            "scripts/package_listener.py",
            "vpw-revc/build_experiments.py",
        )
    ]
    files += [HERE / p for p in ("RIVIERA.txt", "key_on.py", "package.py", LAUNCH)]
    files += [
        HERE.parent / "car-listen" / p
        for p in (
            "listen.py",
            "firmware/CMakeLists.txt",
            "firmware/sdkconfig.defaults",
            "firmware/main/CMakeLists.txt",
            "firmware/main/listen.c",
        )
    ]
    files += [
        SCOPE / p
        for p in (
            "scope.py",
            "fixture.py",
            "records.py",
            "firmware/CMakeLists.txt",
            "firmware/sdkconfig.defaults",
            "firmware/main/CMakeLists.txt",
            "firmware/main/board.h",
            "firmware/main/sampler.h",
            "firmware/main/scope.c",
        )
    ]
    files += list((ROOT / "licenses").glob("*.txt"))
    from importlib.metadata import distribution

    tool = distribution("esptool")
    with ZipFile(folder / "key-on-sources.zip", "x", compression=ZIP_DEFLATED) as z:
        for f in sorted(files):
            z.write(f, "WRAITH-Link/" + f.relative_to(ROOT).as_posix())
        for f in tool.files:
            if f.parts[0] == "esptool" and f.suffix == ".py":
                z.write(tool.locate_file(f), f"esptool-{tool.version}/" + f.as_posix())
        z.write(
            folder / "licenses" / f"esptool-{tool.version}-LICENSE.txt",
            f"esptool-{tool.version}/LICENSE",
        )


def check(folder):
    images = key_on.parts(folder / "_internal")
    if len(images) != 2 or len(list((folder / "_internal").rglob("*.bin"))) != 2:
        raise ValueError("Only the two input images may be in the key-on runtime")
    for args, rc, text in (
        ([], 0, "No serial port opened"),
        (["--check"], 0, "No serial port opened"),
        (["--capture"], 2, "interactive console"),
    ):
        result = subprocess.run(
            [folder / (APP + ".exe"), *args],
            cwd=folder,
            input="",
            text=True,
            capture_output=True,
            timeout=30,
        )
        if result.returncode != rc or text not in result.stdout + result.stderr:
            raise ValueError(result.stdout + result.stderr)
    print(
        "Both image pins and RAM segments verified. Offline checks and redirected-start refusal passed."
    )


def build(output, listener, scope):
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise ValueError("Use 64-bit Windows")
    list(dependencies())
    if (output / APP).exists():
        raise FileExistsError("Choose an empty destination")
    with TemporaryDirectory(prefix="wl-passive-") as tmp:
        base = Path(tmp)
        for src, name in ((listener, "car_listen.bin"), (scope, "fixture_scope.bin")):
            shutil.copyfile(src, base / name)
        key_on.parts(base)
        subprocess.run(
            [
                sys.executable,
                "-IB",
                "-m",
                "PyInstaller",
                "--noconfirm",
                "--console",
                "--onedir",
                "--clean",
                "--noupx",
                "--log-level",
                "WARN",
                "--name",
                APP,
                "--specpath",
                base,
                "--workpath",
                base / "build",
                "--distpath",
                base / "out",
                "--paths",
                ROOT,
                "--paths",
                SCOPE,
                "--add-data",
                str(base / "car_listen.bin") + ":.",
                "--add-data",
                str(base / "fixture_scope.bin") + ":.",
                "--collect-submodules",
                "esptool.targets",
                "--hidden-import",
                "wraith_link.ram_loader",
                "--exclude-module",
                "serial.tools.list_ports_osx",
                "--exclude-module",
                "wraith_link.build",
                HERE / "key_on.py",
            ],
            cwd=base,
            check=True,
        )
        folder = base / "out" / APP
        shutil.copyfile(HERE / LAUNCH, folder / LAUNCH)
        shutil.copyfile(HERE / "RIVIERA.txt", folder / "START HERE.txt")
        (folder / "Records").mkdir()
        docs = folder / "Tools/Key On"
        docs.mkdir(parents=True)
        source(docs)
        check(folder)
        manifest = "".join(
            f"{sha256(p.read_bytes()).hexdigest()}  {p.relative_to(folder).as_posix()}\n"
            for p in sorted(folder.rglob("*"))
            if p.is_file()
        )
        (folder / "SHA256SUMS.txt").write_text(manifest, encoding="ascii")
        shutil.copytree(folder, output / APP)
        print(output / APP)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "listener", "scope"):
        cli.add_argument("--" + name, required=True, type=Path)
    p = cli.parse_args()
    build(p.output.resolve(), p.listener.resolve(), p.scope.resolve())
