# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the production C controller and Python session with no ports or hardware."""

from pathlib import Path
from tempfile import TemporaryDirectory
from io import StringIO
import argparse
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import native
from frames import HEADER, parse
from snapshot_log import prefix_only, replay, verify_pair
from transport import Snapshot
from examples import examples


class Wire:
    def __init__(self, text):
        self.records = text.splitlines()
        self.writes = []
        self.in_waiting = 0
        self.reads = 0

    def read_until(self, end, length):
        assert end == b"\n" and length == 194
        if not self.records:
            raise OSError("Detached USB")
        self.reads += 1
        return (self.records.pop(0) + "\r\n").encode()

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def flush(self):
        pass


def failure(call):
    try:
        call()
    except (OSError, ValueError, RuntimeError):
        return
    raise AssertionError("Unexpected success")


def play(text, cap, count, good, wire=None):
    raw, saved = StringIO(), []
    if wire is None:
        wire = Wire(text)
    session = Snapshot(wire, raw, saved.append)

    def go():
        session.begin()
        return session.finish(cap)

    if good:
        out = go()
        assert len(out) == cap and not wire.records and raw.getvalue() == text
        assert out == replay(text.encode("ascii"))
    else:
        failure(go)
    size = len(wire.writes)
    assert len(saved) == count, (len(saved), count)
    assert size <= 1 + 2 * min(cap, count + 1), (size, count)
    failure(lambda: session.finish(cap))
    failure(session.begin)
    assert len(wire.writes) == size
    for j, cmd in enumerate(wire.writes):
        if j == 0:
            assert cmd == f"RIVIERA SNAP FFFE4747 {cap:02d}\r".encode()
        elif j % 2:
            assert cmd == f"CHECK FFFE4747 {(j + 1) // 2}\r".encode()
        else:
            assert cmd.startswith(f"READ FFFE4747 {j // 2} ".encode())
            assert cmd.endswith(b"\r")
    return saved


def verify(temp, dest):
    exe = native.build(temp)
    examples_by_name = dict(examples())
    for name, at, cap, text, n in native.cases(exe):
        good = name in ("valid", "measured")
        rows = play(text, cap, n, good)
        if not good:
            if rows:
                assert prefix_only(text.encode()) == tuple(r.pair for r in rows), (name, at)
            else:
                failure(lambda: prefix_only(text.encode()))
            continue
        failure(lambda: prefix_only(text.encode()))
        data = (HEADER + "".join(row.pair.line() for row in rows)).encode()
        expected = examples_by_name["synthetic-all.snapshot.tsv"]
        for a, b in zip(parse(data), expected):
            assert (a.tx, a.rx) == (b.tx, b.rx)
        if dest:
            dest.mkdir(parents=True, exist_ok=True)
            log = dest / f"synthetic-native-{name}-{cap}.snapshot.log"
            for path, content in ((log, text.encode()), (log.with_suffix(".tsv"), data)):
                if not path.exists():
                    path.write_bytes(content)
                assert path.read_bytes() == content
            assert tuple(rows) == verify_pair(log)
    print("Python session stopped at all fault positions and decoded every valid trace.")
    text, _ = native.run(exe, "valid")
    lines = text.splitlines()
    results = [i for i, s in enumerate(lines) if s.startswith("SNAP RESULT")]
    for i, j in enumerate(results):
        end = next(k for k in range(j, len(lines)) if lines[k].startswith("SNAP END"))
        for pos in (j - 1, j, j + 1, j + 2, (j + end) // 2, end):
            partial = "\n".join(lines[:pos]) + "\n"
            accepted = play(partial, 17, i, False)
            if i:
                assert prefix_only(partial.encode()) == tuple(r.pair for r in accepted)
            else:
                failure(lambda: prefix_only(partial.encode()))
        for pos, field in (
            (j - 1, 5),
            (j, 3),
            (j, 4),
            (j, 5),
            (j, 7),
            (j, 8),
            (j, 9),
            (j, 10),
            (j, 11),
            (j, 12),
            (j, 13),
            (j, 14),
            (j, 15),
            (j + 1, 5),
            (j + 1, 6),
            (j + 1, 7),
            (j + 2, 1),
            (j + 2, 2),
            (j + 2, 3),
            (end, 5),
        ):
            altered = lines.copy()
            parts = altered[pos].split()
            parts[field] = "99999999" if parts[field] != "1" else "0"
            altered[pos] = " ".join(parts)
            play("\n".join(altered), 17, i, False)
        wire = Wire(text)

        def publish(row):
            if row.pair.index == i + 1:
                raise OSError("Disk error")

        session = Snapshot(wire, StringIO(), publish)
        session.begin()
        failure(lambda: session.finish(17))
        assert len(wire.writes) == 1 + 2 * (i + 1)
        failure(lambda: session.finish(17))
    print(
        "102 mid-stream losses, 340 record mutations and 17 disk faults stopped further requests."
    )
    for cap in (True, 0, 1, 2, 4, 16, 18, 255, None, "17"):
        wire = Wire(text)
        session = Snapshot(wire, StringIO(), lambda x: None)
        session.begin()
        failure(lambda: session.finish(cap))
        assert not wire.writes
    for mode in ("stale", "expired", "short"):
        now = [0]
        wire = Wire(text)
        session = Snapshot(wire, StringIO(), lambda x: None, clock=lambda: now[0])
        session.begin()
        if mode == "stale":
            wire.in_waiting = 1
        if mode == "expired":
            now[0] = 165
        if mode == "short":
            wire.write = lambda b: 0
        failure(lambda: session.finish(17))
        failure(lambda: session.finish(17))
        assert not session.confirmed
    print("Invalid selections, stale/expired sessions, short writes and repeat attempts rejected.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=Path)
    with TemporaryDirectory(prefix="wl-test-snap-") as tmp:
        verify(Path(tmp), parser.parse_args().samples)
