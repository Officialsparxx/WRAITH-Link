# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an offline-checked, one-request Windows folder and ZIP in a fresh directory."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from importlib.metadata import distribution
import argparse
import hashlib
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIXTURE = HERE.parent / "pid00-fixture"
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "scripts"), str(FIXTURE)]
from package_listener import notices, dependencies
import read_once
import session
import viewer_id

APP = "WRAITH-Link-First-Read"
SHORTCUTS = {
    "01 Open desk result.cmd": "--desk-record",
    "02 Check kit.cmd": "--check",
    "03 One read after electrical checks.cmd": "--one-read",
}


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def source(folder):
    files = [
        ROOT / "LICENSE",
        ROOT / "THIRD-PARTY.md",
        ROOT / "requirements-windows.lock",
        ROOT / "scripts/package_listener.py",
        ROOT / "wraith_link/__init__.py",
        ROOT / "wraith_link/ram_loader.py",
        HERE.parent / "README.md",
        HERE.parent / "simulation/sim.py",
        HERE.parent / "simulation/wiring.csv",
        FIXTURE / "README.md",
        FIXTURE / "records.py",
        FIXTURE / "firmware/sdkconfig.defaults",
    ]
    files.extend(sorted((ROOT / "licenses").glob("*.txt")))
    files.extend(
        FIXTURE / "firmware/main" / x for x in ("board.h", "clocked.h", "run.h", "pid00.h")
    )
    for path in sorted(HERE.rglob("*")):
        rel = path.relative_to(HERE)
        if (
            path.is_file()
            and (len(rel.parts) == 1 or rel.parts[0] in ("firmware", "tests"))
            and path.suffix in (".c", ".h", ".py", ".md", ".txt")
        ):
            files.append(path)
    with ZipFile(folder / "sources.zip", "x", ZIP_DEFLATED) as bundle:
        for path in files:
            bundle.write(path, "WRAITH-Link/" + path.relative_to(ROOT).as_posix())
        package = distribution("esptool")
        for path in package.files:
            if path.parts[0] == "esptool" and path.suffix == ".py":
                bundle.write(
                    package.locate_file(path), f"esptool-{package.version}/{path.as_posix()}"
                )
        bundle.write(
            folder / "licenses" / f"esptool-{package.version}-LICENSE.txt",
            f"esptool-{package.version}/LICENSE",
        )


def build(temp, viewer, firmware, evidence):
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise ValueError("Windows x64 required")
    list(dependencies())
    if firmware.name != session.PROFILES["PROBE"].name:
        raise ValueError("Expected the field profile")
    session.image(firmware, "PROBE")
    # Validate the actual fixed desk pair before shipping it as the example.
    kind, summary, raw = read_once.inspect(read_once.desk_pair(evidence))
    if (
        kind != "FIXTURE"
        or summary.code != -7
        or raw.split()[4:10] != ["-7", "25", "50", "4749", "0", "0"]
    ):
        raise ValueError("Expected the documented detached capture")
    subprocess.run(
        [
            sys.executable,
            "-IB",
            "-m",
            "PyInstaller",
            "--clean",
            "--noconfirm",
            "--console",
            "--onedir",
            "--noupx",
            "--log-level",
            "WARN",
            "--name",
            APP,
            "--specpath",
            temp,
            "--distpath",
            temp / "dist",
            "--workpath",
            temp / "work",
            "--paths",
            ROOT,
            "--paths",
            HERE,
            "--paths",
            FIXTURE,
            "--add-data",
            str(firmware) + ":.",
            "--collect-submodules",
            "esptool.targets",
            "--hidden-import",
            "wraith_link.ram_loader",
            "--exclude-module",
            "serial.tools.list_ports_osx",
            "--exclude-module",
            "wraith_link.build",
            HERE / "read_once.py",
        ],
        cwd=temp,
        check=True,
    )
    folder = temp / "dist" / APP
    # Verify the original desktop distribution before including the viewer and its sources.
    if sha(viewer / "SHA256SUMS.txt") != viewer_id.SOURCE_MANIFEST:
        raise ValueError("Choose the pinned WRAITH Windows x64 build")
    listed = {"SHA256SUMS.txt"}
    with (viewer / "SHA256SUMS.txt").open(encoding="utf-8-sig") as manifest:
        for line in manifest:
            if not line.strip():
                continue
            expected, name = line.strip().split(None, 1)
            file = (viewer / name).resolve(strict=True)
            if not file.is_relative_to(viewer) or sha(file) != expected.lower():
                raise ValueError(f"Unverified WRAITH component {name}")
            listed.add(file.relative_to(viewer).as_posix())
    if listed != {p.relative_to(viewer).as_posix() for p in viewer.rglob("*") if p.is_file()}:
        raise ValueError("The viewer contains unexpected local files")
    # Leave unrelated port tools, example captures and other entry points out of the kit.
    view = folder / "WRAITH"
    view.mkdir()
    for name in (*viewer_id.FILES, "LICENSE", "BUILD-TARGET.txt", "THIRD-PARTY-NOTICES.txt"):
        shutil.copyfile(viewer / name, view / name)
    with ZipFile(view / "WRAITH-source.zip", "x", ZIP_DEFLATED) as sources:
        for name in sorted(listed):
            if name.startswith(("source/", "mpl-source/")):
                sources.write(viewer / name, name)
    (view / "SOURCE.txt").write_text(
        "Extract WRAITH-source.zip for the source/ and mpl-source/ directories "
        "listed in THIRD-PARTY-NOTICES.txt.\n"
        "For file review, use the first shortcut in the parent folder. "
        "Opening the desktop executable by itself starts the full WRAITH application.\n",
        encoding="ascii",
    )
    read_once.desktop(folder)
    (folder / "Evidence").mkdir()
    for ext in (".txt", ".log"):
        shutil.copyfile(
            evidence.with_suffix(ext), folder / "Evidence" / ("Rev-C-USB.fixture" + ext)
        )
    shutil.copyfile(HERE / "START-HERE.txt", folder / "START-HERE.txt")
    # In the operator copy, link code references to the archive containing the files.
    readme = (HERE / "README.md").read_text(encoding="utf-8")
    readme = re.sub(r"\]\((?!https?://|START-HERE\.txt\))[^)\n]+\)", "](sources.zip)", readme)
    readme += (
        "\nSource links open [sources.zip](sources.zip). Extract the archive to browse "
        "the project under WRAITH-Link/vpw-revc/first-read.\n"
    )
    (folder / "README.md").write_text(readme, encoding="utf-8")
    for name, cmd in SHORTCUTS.items():
        body = (
            '@echo off\nsetlocal\ncd /d "%~dp0" || exit /b 1\n'
            f'"%~dp0{APP}.exe" {cmd}\nset "result=%ERRORLEVEL%"\n'
            'if not "%result%"=="0" pause\nexit /b %result%\n'
        )
        if cmd != "--desk-record":
            body = body.replace('if not "%result%"=="0" pause', "pause")
        (folder / name).write_text(body, encoding="ascii", newline="\r\n")
    notices(folder)
    source(folder)
    # WRAITH includes its own small example data files named *.bin.
    images = [
        p for p in folder.rglob("*.bin") if p.is_file() and not p.is_relative_to(folder / "WRAITH")
    ]
    if len(images) != 1 or sha(images[0]) != sha(firmware):
        raise ValueError("Unexpected firmware in portable kit")
    exe = folder / (APP + ".exe")
    for cmd in ([], ["--check"]):
        result = subprocess.run(
            [exe, *cmd], input="", text=True, capture_output=True, cwd=temp, timeout=35
        )
        if result.returncode or "Offline checks passed" not in result.stdout:
            raise ValueError(result.stdout + result.stderr)
    fail = subprocess.run(
        [exe, "--one-read"],
        input="",
        text=True,
        capture_output=True,
        cwd=temp,
        timeout=25,
    )
    if fail.returncode != 2 or "interactive console" not in fail.stderr:
        raise ValueError("Unexpected redirected input behavior")
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    (folder / "SHA256SUMS.txt").write_text(
        "".join(f"{sha(p)}  {p.relative_to(folder).as_posix()}\n" for p in files), encoding="utf-8"
    )
    return folder


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for item in ("viewer", "firmware", "evidence", "output"):
        p.add_argument("--" + item, type=Path, required=True)
    args = p.parse_args()
    output = args.output.resolve()
    package = output / (APP + ".zip")
    if (output / APP).exists() or package.exists():
        raise FileExistsError("Choose an empty output path")
    with TemporaryDirectory(prefix="wl-portable-") as tmp:
        temp = Path(tmp)
        folder = build(
            temp, args.viewer.resolve(), args.firmware.resolve(), args.evidence.resolve()
        )
        with ZipFile(temp / package.name, "x", ZIP_DEFLATED, compresslevel=9) as z:
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    z.write(f, APP + "/" + f.relative_to(folder).as_posix())
        with ZipFile(temp / package.name) as z:
            if z.testzip() is not None:
                raise ValueError("ZIP validation failed")
        output.mkdir(parents=True, exist_ok=True)
        shutil.copytree(folder, output / APP)
        shutil.copyfile(temp / package.name, package)
        print(sha(package), package)


if __name__ == "__main__":
    main()
