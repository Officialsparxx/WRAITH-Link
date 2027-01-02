# SPDX-License-Identifier: GPL-3.0-or-later
"""No serial imports needed for the active-path decisions. Mock all USB access."""

import argparse
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import diagnostics as app


def reject(call):
    try:
        call()
    except (ValueError, OSError):
        return
    raise AssertionError("Expected rejection")


def selection(root, answers, expect=None):
    events = []
    ident = ("COM4", 0x1A86, 0x55D3, "loc", None)
    chosen = iter(answers)

    def ask(_):
        return next(chosen)

    def image(path):
        events.append(path.name)
        return b"memory", None

    def record(*args):
        events.append("session")
        if len(args) == 7:
            events.append(args[3])
            result = root / app.SAMPLES["short" if args[3] == 3 else "full"]
        else:
            events.append("CODES")
            result = root / app.SAMPLES["codes"]
        events.append("closed")
        return result

    with (
        patch.object(app, "checks", lambda *args: None),
        patch.object(app.image_id, "verified", image),
        patch.object(app.code_image, "verified", image),
        patch.object(app.record, "bridge", lambda _: ident),
        patch.object(app.record, "new_record", record),
        patch.object(app.code_reader, "new_record", record),
        patch.object(app, "launch", lambda *a: events.append("viewer")),
        patch.object(sys.stdin, "isatty", return_value=True),
        patch.object(sys.stdout, "isatty", return_value=True),
    ):
        if expect is None:
            reject(lambda: app.active(root, root, ask))
            assert "session" not in events and "viewer" not in events
        else:
            app.active(root, root, ask)
            image_name = "wl_codes.bin" if expect == "CODES" else "wl_snapshot.bin"
            assert events == [image_name, "session", expect, "closed", "viewer"], events


def main(examples):
    with TemporaryDirectory(prefix="wl folder ü ") as tmp:
        root = Path(tmp).resolve()
        for file, digest in app.EXAMPLES.items():
            check = examples / file
            assert app.sha(check) == digest
            shutil.copyfile(check, root / file)
        with redirect_stdout(StringIO()):
            for key, name in app.SAMPLES.items():
                path = root / name
                count = app.inspect(path, strict=True)
                assert count == {"short": 3, "full": 17, "codes": 1}[key]
                args = app.args_for(root / "viewer.exe", path)
                assert args == [
                    str(root / "viewer.exe"),
                    "--review-" + ("codes" if key == "codes" else "snapshot"),
                    str(path),
                ]
                log = path.with_suffix(".log")
                modified = log.read_bytes()
                try:
                    log.write_bytes(modified.replace(b"E 0 ", b"E 4 ", 1))
                    reject(lambda: app.inspect(path))
                finally:
                    log.write_bytes(modified)
                copy = root / ("copy" + "".join(path.suffixes))
                copy.write_bytes(path.read_bytes())
                reject(lambda: app.inspect(copy, strict=True))
                assert app.inspect(copy) == count
            for selection_text, expected in (("3", 3), ("17", 17), ("CODES", "CODES")):
                selection(root, [selection_text, "CHECKED", "COM4"], expected)
                selection(root, [selection_text, ""])
                selection(root, [selection_text, "CHECKED", "COM5"])
            for entry in ("", "0", "C", "03", "017", "20", "NEXT", "ATZ", "0100"):
                selection(root, [entry])
            for item in (
                "x.codes.tsv",
                "relative.snapshot.tsv",
                "//server/share/a.codes.tsv",
                str(root / "other.txt"),
                str(root / "missing.snapshot.tsv"),
            ):
                reject(lambda: app.local_path(item))
            with patch.object(sys.stdin, "isatty", return_value=False):
                reject(lambda: app.active(root, root, lambda _: "17"))
            with patch.object(app, "active", side_effect=AssertionError):
                app.menu(lambda _: "")
                reject(lambda: app.menu(lambda _: "GO"))
    print("Kit tests passed. Role pins, example and trace checks, operator gates, local selection,")
    print("all three fixed choices and review only after port closure. Mock operation only.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Assertions required")
    p = argparse.ArgumentParser()
    p.add_argument("--examples", type=Path, required=True)
    main(p.parse_args().examples)
