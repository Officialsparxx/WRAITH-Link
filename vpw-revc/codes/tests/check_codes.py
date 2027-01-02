# SPDX-License-Identifier: GPL-3.0-or-later
"""Compiled stub-transport and negative tests for a one-request stored-code reader."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from contextlib import redirect_stdout
from io import StringIO
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from build_codes import stage
import code_log as log
import code_reader as host


class Wire:
    in_waiting = 0

    def __init__(self, text):
        self.lines = text.splitlines()
        self.writes = []
        self.events = []

    def open(self):
        assert self.port == "COM4" and not self.dtr and not self.rts
        self.events.append("open")

    def close(self):
        self.events.append("close")

    def read_until(self, end, length):
        assert end == b"\n" and length == 194
        if not self.lines:
            raise OSError("Disconnected")
        return (self.lines.pop(0) + "\r\n").encode("ascii")

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def flush(self):
        pass


def denied(call):
    try:
        call()
    except (ValueError, OSError, RuntimeError, KeyboardInterrupt):
        return
    raise AssertionError("Unexpected success")


def mock(text, folder, answer, matched):
    wire = Wire(text)
    identity = ("COM4", 0x1A86, 0x55D3, "port", None)
    loader = NS(
        serial=NS(Serial=lambda **kw: wire), run_image=lambda w, b: wire.events.append("load")
    )
    replies = iter([answer, "WAIT", "OUT"])

    def ask(prompt):
        assert "close" not in wire.events
        if "Type READ" in prompt:
            assert not wire.writes
        val = next(replies)
        wire.events.append(val)
        if val == "^C":
            raise KeyboardInterrupt
        return val

    def go():
        return host.new_record(
            loader, b"", identity, folder, "Synthetic only", ask, get_bridge=lambda _: identity
        )

    with redirect_stdout(StringIO()):
        if matched:
            p = go()
            assert log.verify_pair(p.with_suffix(".log")).codes == ("P0300",)
        else:
            denied(go)
    assert wire.events == ["open", "load", answer, "WAIT", "OUT", "close"]
    assert len(wire.writes) == (2 if answer == "READ CODES" else 0)


def build(folder):
    stage(folder, stub=HERE / "board_stub.h")
    exe = folder / ("codes.exe" if os.name == "nt" else "codes")
    cc = [os.environ["ZIG"], "cc"] if os.getenv("ZIG") else [os.environ.get("CC", "cc")]
    subprocess.run(
        [*cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "codes.c", "-o", str(exe)],
        cwd=folder / "main",
        check=True,
    )
    return exe


def run(exe, name, pulses):
    result = subprocess.run([exe, name, str(pulses)], capture_output=True, text=True, timeout=5)
    assert result.returncode == 0, (name, result.stderr, result.stdout[-180:])
    return result.stdout


def play(text, expected=None):
    peer = Wire(text)
    raw = StringIO()
    session = host.CodeSession(peer, raw)

    def go():
        session.begin()
        return session.finish()

    value = None
    if expected is not None:
        value = go()
        assert value.codes == expected and value == log.review(raw.getvalue().encode())
        assert not peer.lines and len(peer.writes) == 2 and raw.getvalue() == text
        assert peer.writes == [
            f"RIVIERA CODES {session.tag}\r".encode(),
            f"ONE MODE03 {session.tag} {text.splitlines()[1].split()[4]}\r".encode(),
        ]
        assert log.parse(value.as_bytes()) == value
    else:
        denied(go)
    size = len(peer.writes)
    denied(session.finish)
    denied(session.begin)
    assert len(peer.writes) == size <= 2
    return value


def test(folder, samples):
    exe = build(folder)
    before = "startup tick clock timer high sender tag timeout short1 short2 other app pid wrong repeat blank extra1 extra2 slow idle".split()
    for case in before:
        text = run(exe, case, 0)
        assert "CODES STOP" in text
        play(text)
    fail = "quiet_busy warm_busy refused no_echo collision quiet source service negative crc stuck early late short long duplicate hole symbol sof".split()
    for case in fail:
        n = 0 if case in fail[:3] else 1 if case in fail[3:5] else 21
        text = run(exe, case, n)
        assert "CODES RESULT" in text and "CODES END" in text
        play(text)
    print(
        "Passed",
        len(before),
        "pre-arm stops and",
        len(fail),
        "faults including duplicate and padded-hole frames.",
    )
    for case, expected in [
        ("empty", ()),
        ("one", ("P0300",)),
        ("two", ("P0300", "U0123")),
        ("three", ("P0300", "C0001", "B255A")),
    ]:
        text = run(exe, case, 21)
        verified = play(text, expected)
        if samples:
            samples.mkdir(parents=True, exist_ok=True)
            file = samples / f"synthetic-native-{case}.codes.log"
            for path, content in (
                (file, text.encode()),
                (file.with_suffix(".tsv"), verified.as_bytes()),
            ):
                if not path.exists():
                    with path.open("xb") as stream:
                        stream.write(content)
                assert path.read_bytes() == content
            assert verified == log.verify_pair(file)
    print("Four valid native traces. Zero through three code slots and four families verified.")
    valid = run(exe, "one", 21)
    for i in range(len(valid.splitlines())):
        play("\n".join(valid.splitlines()[:i]))
    for marker in (
        "CODES READY",
        "CODES CHECK",
        "CODES TRACE",
        "CODES END",
        "CODES RESULT",
        "E 35 ",
        "E 120 ",
    ):
        play(valid.replace(marker, "x", 1))
    for field in range(2, 14):
        lines = valid.splitlines()
        result = lines[2].split()
        result[field] = "99999999" if result[field] != "1" else "x"
        lines[2] = " ".join(result)
        play("\n".join(lines))
    # Consecutive mock sessions can share a Windows wall-clock tick. Isolate
    # each run and test exclusive creation separately, without sleeping.
    for index, msg in enumerate(("", "READ 17", "03", "CLEAR", "^C", "READ CODES")):
        mock(valid, folder / f"operator-{index}", msg, msg == "READ CODES")
    mock(run(exe, "crc", 21), folder / "operator-fault", "READ CODES", False)
    from unittest.mock import patch
    from datetime import datetime

    collision = folder / "same-tick"
    with patch.object(host, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2027, 1, 2, 4, 0, 0)
        mock(valid, collision, "READ CODES", True)
        before = {p.name: p.read_bytes() for p in collision.iterdir()}
        try:
            host.new_record(None, b"", ("COM4",), collision, "Synthetic collision")
        except FileExistsError:
            pass
        else:
            raise AssertionError("Overwrote existing session")
        assert before == {p.name: p.read_bytes() for p in collision.iterdir()}
    print("Same-tick collision stopped before the port, original files unchanged.")
    for method in ("expired", "extra", "short"):
        t = [0]
        peer = Wire(valid)
        active = host.CodeSession(peer, StringIO(), clock=lambda: t[0])
        active.begin()
        if method == "expired":
            t[0] = 165
        if method == "extra":
            peer.in_waiting = 1
        if method == "short":
            peer.write = lambda data: 0
        denied(active.finish)
        denied(active.finish)
        assert not active.attempted
    print(
        "All line truncations, mutations, cancellations, stale input, disconnect handling and no retry passed."
    )
    for n in range(65536):
        pair = n.to_bytes(2, "big")
        frame = log.checked(bytes.fromhex("486B1043") + pair + bytes(4))
        actual = log.decode_slots(frame)
        label = "PCBU"[n // 16384] + f"{n % 16384:04X}"
        assert actual == ((label,) if n else ())
    print("All 65,536 single-pair values and padding checked. No hardware.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=Path)
    if not __debug__:
        raise RuntimeError("Assertions required")
    with TemporaryDirectory(prefix="wl-code-") as tmp:
        test(Path(tmp), parser.parse_args().samples)
