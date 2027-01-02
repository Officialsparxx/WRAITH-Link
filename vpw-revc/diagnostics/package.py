# SPDX-License-Identifier: GPL-3.0-or-later
"""Build and verify the portable Windows diagnostic kit. Never opens a serial port."""

from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile
import argparse
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REV = HERE.parent
ROOT = REV.parent
APP = "WRAITH-Link-Diagnostics"
sys.path[:0] = [str(HERE), str(ROOT / "scripts")]
import diagnostics as app
import review_id
from package_listener import dependencies, notices
from examples_id import EXAMPLES


def sources(folder):
    files = {
        ROOT / x
        for x in (
            "LICENSE",
            "THIRD-PARTY.md",
            "requirements-windows.lock",
            "scripts/package_listener.py",
            "wraith_link/__init__.py",
            "wraith_link/ram_loader.py",
        )
    }
    files.update(ROOT.glob("licenses/*.txt"))
    files.update(
        REV / x
        for x in (
            "README.md",
            "first-read/trace_review.py",
            "first-read/firmware/main/idle.h",
            "first-read/firmware/main/trace.h",
            "first-read/README.md",
            "pid00-fixture/records.py",
            "pid00-fixture/firmware/sdkconfig.defaults",
            "pid00-fixture/README.md",
            "pid00-fixture/firmware/main/run.h",
            "pid00-fixture/firmware/main/board.h",
            "pid00-fixture/firmware/main/clocked.h",
        )
    )
    for project in (HERE, REV / "snapshot", REV / "codes"):
        for rel in (
            "*.py",
            "*.txt",
            "*.md",
            "tests/*.py",
            "tests/*.h",
            "firmware/CMakeLists.txt",
            "firmware/main/CMakeLists.txt",
            "firmware/main/*.c",
            "firmware/main/*.h",
        ):
            files.update(project.glob(rel))
    with ZipFile(folder / "sources.zip", "x", ZIP_DEFLATED) as z:
        for file in sorted(files):
            z.write(file, "WRAITH-Link/" + file.relative_to(ROOT).as_posix())
        dep = distribution("esptool")
        for path in dep.files:
            if path.parts[0] == "esptool" and path.suffix == ".py":
                z.write(dep.locate_file(path), f"esptool-{dep.version}/{path.as_posix()}")
        z.write(
            folder / "licenses" / f"esptool-{dep.version}-LICENSE.txt",
            f"esptool-{dep.version}/LICENSE",
        )


def copy_viewer(viewer, folder):
    from distribution_id import SOURCE_MANIFEST

    manifest = viewer / "SHA256SUMS.txt"
    if app.sha(manifest) != SOURCE_MANIFEST:
        raise ValueError("Use the pinned WRAITH release manifest")
    expected = {"SHA256SUMS.txt"}
    for line in manifest.read_text("utf-8-sig").splitlines():
        if not line.strip():
            continue
        sha, name = line.strip().split(None, 1)
        file = (viewer / name).resolve(strict=True)
        if not file.is_relative_to(viewer) or not file.is_file() or app.sha(file) != sha.lower():
            raise ValueError(f"Unverified component {name}")
        expected.add(file.relative_to(viewer).as_posix())
    if expected != {p.relative_to(viewer).as_posix() for p in viewer.rglob("*") if p.is_file()}:
        raise ValueError("Unexpected files in WRAITH folder")
    out = folder / "WRAITH"
    out.mkdir()
    for name in (*review_id.FILES, "LICENSE", "BUILD-TARGET.txt", "THIRD-PARTY-NOTICES.txt"):
        shutil.copyfile(viewer / name, out / name)
    with ZipFile(out / "WRAITH-source.zip", "x", ZIP_DEFLATED) as z:
        for name in sorted(expected):
            if name.startswith(("source/", "mpl-source/")):
                z.write(viewer / name, name)
    (out / "SOURCE.txt").write_text(
        "Extract WRAITH-source.zip to find the source and mpl-source trees.\n"
        "Open saved results from the Link menu for an isolated file review.\n"
        "Starting wraith-desktop.exe directly opens the full application.\n",
        encoding="ascii",
    )
    app.viewer(folder)


def freeze(tmp, firmware):
    app.image_id.verified(firmware / "wl_snapshot.bin")
    app.code_image.verified(firmware / "wl_codes.bin")
    dirs = (ROOT, HERE, REV / "snapshot", REV / "codes", REV / "first-read", REV / "pid00-fixture")
    args = [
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
        tmp,
        "--distpath",
        tmp / "dist",
        "--workpath",
        tmp / "work",
    ]
    for path in dirs:
        args.extend(("--paths", path))
    for name in ("wl_snapshot.bin", "wl_codes.bin"):
        args.extend(("--add-data", str(firmware / name) + ":."))
    args.extend(
        (
            "--collect-submodules",
            "esptool.targets",
            "--hidden-import",
            "wraith_link.ram_loader",
            "--hidden-import",
            "review_id",
            "--exclude-module",
            "serial.tools.list_ports_osx",
            "--exclude-module",
            "wraith_link.build",
            HERE / "diagnostics.py",
        )
    )
    subprocess.run(args, check=True, cwd=tmp)
    folder = tmp / "dist" / APP
    images = sorted(p.name for p in folder.rglob("*.bin") if p.is_file())
    if images != ["wl_codes.bin", "wl_snapshot.bin"]:
        raise ValueError("Unexpected images")
    return folder


def populate(tmp, firmware, examples, viewer):
    folder = freeze(tmp, firmware)
    copy_viewer(viewer, folder)
    dest = folder / "Examples"
    dest.mkdir()
    for name, pin in EXAMPLES.items():
        src = examples / name
        if app.sha(src) != pin or not name.startswith("synthetic-"):
            raise ValueError("Use pinned synthetic samples only")
        shutil.copyfile(src, dest / name)
    app.checks(folder, firmware)
    notices(folder)
    sources(folder)
    for file in ("START-HERE.txt", "README.md"):
        shutil.copyfile(HERE / file, folder / file)
    commands = {"01 Open WRAITH Link.cmd": "--menu", "02 Check offline.cmd": "--check"}
    for name, flag in commands.items():
        body = (
            '@echo off\nsetlocal\ncd /d "%~dp0" || exit /b 1\n'
            f'"%~dp0{APP}.exe" {flag}\nset "rc=%ERRORLEVEL%"\n'
            "pause\nexit /b %rc%\n"
        )
        (folder / name).write_text(body, encoding="ascii", newline="\r\n")
    digest = "".join(
        f"{app.sha(p)}  {p.relative_to(folder).as_posix()}\n"
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    )
    (folder / "SHA256SUMS.txt").write_text(digest, encoding="utf-8", newline="\n")
    return folder


def smoke(folder):
    exe = folder / (APP + ".exe")

    def run(args, code, keyword, stdin=""):
        result = subprocess.run(
            [exe, *args], input=stdin, text=True, capture_output=True, cwd=folder.parent, timeout=45
        )
        if result.returncode != code or keyword not in result.stdout + result.stderr:
            raise RuntimeError((args, result.returncode, result.stdout, result.stderr))

    run([], 0, "Offline checks passed")
    run(["--check"], 0, "Offline checks passed")
    for file in app.SAMPLES.values():
        run(["--verify", folder / "Examples" / file], 0, "Digital trace checked")
    run(["--menu"], 0, "Offline checks passed", "4\n")
    run(["--vehicle"], 2, "interactive console")
    run(["--menu"], 2, "interactive console", "V\n17\nCHECKED\n")
    run(["--review", folder / "START-HERE.txt"], 2, ".snapshot.tsv")
    if (folder / "Records").exists():
        raise RuntimeError("Unexpected operator activity")
    compare_manifest(folder)
    print("Offline default, three digital replays, menu, input refusal and package checks passed")


def compare_manifest(folder):
    listed = {"SHA256SUMS.txt"}
    for line in (folder / "SHA256SUMS.txt").read_text("utf-8").splitlines():
        digest, name = line.split("  ", 1)
        file = (folder / name).resolve(strict=True)
        if not file.is_relative_to(folder) or app.sha(file) != digest:
            raise ValueError(f"Integrity error {name}")
        listed.add(name)
    if listed != {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}:
        raise ValueError("Unexpected package member")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("firmware", "examples", "viewer", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise ValueError("Windows x64 required")
    list(dependencies())
    output = args.output.resolve()
    archive = output / (APP + ".zip")
    if any(p.exists() for p in (output / APP, archive, archive.with_suffix(".zip.sha256"))):
        raise FileExistsError("Select an unused output directory")
    with TemporaryDirectory(prefix="wl-diag-") as work:
        tmp = Path(work)
        folder = populate(
            tmp, args.firmware.resolve(), args.examples.resolve(), args.viewer.resolve()
        )
        smoke(folder)
        with ZipFile(tmp / archive.name, "x", ZIP_DEFLATED) as z:
            for file in sorted(folder.rglob("*")):
                if file.is_file():
                    z.write(file, APP + "/" + file.relative_to(folder).as_posix())
        with ZipFile(tmp / archive.name) as z:
            if z.testzip() is not None:
                raise ValueError("Bad archive")
            z.extractall(tmp / "fresh install")
        extracted = tmp / "fresh install" / APP
        smoke(extracted)
        output.mkdir(exist_ok=True, parents=True)
        shutil.copytree(extracted, output / APP)
        shutil.copyfile(tmp / archive.name, archive)
        archive.with_suffix(".zip.sha256").write_text(
            app.sha(archive) + "  " + archive.name + "\n", encoding="ascii"
        )
        print(app.sha(archive), archive)


if __name__ == "__main__":
    main()
