# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise unmodified python-OBD 0.7.3 via process pipes. No real serial device.
Usage: python tests/client_obd.py ELM_RX_NATIVE_EXE ELM_SIM_NATIVE_EXE
"""

from pathlib import Path
from queue import Queue
import argparse
import logging
import subprocess
import threading
from unittest.mock import patch

import obd
import serial


class PipePort:
    def __init__(self, exe):
        self.portstr = "isolated-pipe"
        self.is_open = True
        self.timeout = 1
        self.baudrate = 0
        self.commands = []
        self.results = []
        self.pending = bytearray()
        self.results_queue = Queue()
        self.peer = subprocess.Popen(
            [str(exe.resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        )
        self.reader = threading.Thread(target=self._drain, daemon=True)
        self.reader.start()

    def _drain(self):
        message = bytearray()
        while b := self.peer.stdout.read(1):
            message.extend(b)
            if b == b">":
                self.results_queue.put(bytes(message))
                message.clear()

    @property
    def in_waiting(self):
        return min(3, len(self.pending))

    def read(self, n):
        chunk = self.pending[:n]
        del self.pending[:n]
        return bytes(chunk)

    def write(self, b):
        assert self.is_open and b.endswith(b"\r") and b.count(b"\r") == 1
        self.commands.append(b[:-1].decode("ascii", errors="replace"))
        assert self.peer.stdin.write(b) == len(b)
        self.peer.stdin.flush()
        reply = self.results_queue.get(timeout=3)
        self.results.append(reply)
        self.pending.extend(reply)
        return len(b)

    def flush(self):
        pass

    flushOutput = flush

    def flushInput(self):
        self.pending.clear()

    def close(self):
        if self.is_open:
            self.is_open = False
            self.peer.stdin.close()
            assert self.peer.wait(timeout=3) == 0
            self.reader.join(timeout=1)
            self.peer.stdout.close()


def exercise(exe, *, simulation=False, protocol="2", voltage=False, vbat_sim=False):
    port = PipePort(exe)
    try:
        with (
            patch.object(serial, "serial_for_url", return_value=port) as factory,
            patch.object(
                serial, "Serial", side_effect=AssertionError("Unexpected physical port call")
            ),
        ):
            client = obd.OBD(
                portstr=port.portstr,
                baudrate=38400,
                protocol=protocol,
                fast=False,
                check_voltage=voltage,
            )
            assert factory.call_count == 1
            status = client.status()
            assert port.baudrate == 38400
            assert port.results[0].startswith(b"ATZ\rELM327-compatible WRAITH-Link ")
            suffix = (b" SIM" if simulation else b" RX") + (b" VBAT-SIM" if vbat_sim else b"")
            assert port.results[0].endswith(suffix + b"\r>")
            rpm = None
            if vbat_sim:
                assert voltage and port.commands.index("AT RV") < port.commands.index("0100")
                assert port.results[port.commands.index("AT RV")] == b"12.6V\r>"
            if voltage and not vbat_sim:
                assert "AT RV" in port.commands and "0100" not in port.commands
                assert status != obd.OBDStatus.CAR_CONNECTED
            elif simulation:
                assert status == obd.OBDStatus.CAR_CONNECTED, (status, port.results)
                for _ in range(2):
                    sample = client.query(obd.commands.RPM)
                    assert not sample.is_null(), (port.commands, port.results)
                    rpm = sample.value.magnitude
                    assert rpm == 1726
            else:
                expected = obd.OBDStatus.OBD_CONNECTED if vbat_sim else obd.OBDStatus.ELM_CONNECTED
                assert status == expected, (status, port.results)
                assert port.results[port.commands.index("0100")] == b"UNABLE TO CONNECT\r>"
            before_close = list(port.commands)
            client.close()
        print(
            "SIM" if simulation else "RX ",
            "VBAT-SIM" if vbat_sim else "normal",
            f"protocol={protocol or 'auto'} voltage={voltage}",
            repr(status),
            f"RPM={rpm}",
            before_close,
        )
    finally:
        port.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rx", type=Path)
    p.add_argument("sim", type=Path)
    p.add_argument("--vbat-sim", nargs=2, type=Path, metavar=("RX_VBAT", "SIM_VBAT"))
    args = p.parse_args()
    assert obd.__version__ == "0.7.3"
    logging.getLogger("obd").setLevel(logging.CRITICAL)
    exercise(args.rx, voltage=True)
    for which in ("2", None):
        exercise(args.rx, protocol=which)
        exercise(args.sim, simulation=True, protocol=which)
        if args.vbat_sim:
            exercise(args.vbat_sim[0], protocol=which, voltage=True, vbat_sim=True)
            exercise(args.vbat_sim[1], protocol=which, voltage=True, vbat_sim=True, simulation=True)


if __name__ == "__main__":
    main()
