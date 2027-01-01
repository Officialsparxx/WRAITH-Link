"""Serial framing, keyboard and CH343 selection. No desk commands are imported by the listener."""
from queue import Empty, Queue
from threading import Thread
import sys
import time

from . import ram_loader as loader


class Stop(Exception):
    """A plain explanation for the person at the bench."""


class LineReader:
    """Buffer tagged serial records across reads without accepting unbounded input."""

    def __init__(self, wire):
        self.wire, self.rest = wire, b""

    def line(self, seconds):
        """Return one record as words, skipping boot text. Return None on timeout."""
        end = time.monotonic() + seconds
        while True:
            while b"\n" in self.rest:
                raw, self.rest = self.rest.split(b"\n", 1)
                if raw.startswith(self.TAG):
                    return raw.decode("ascii", "replace").split()[1:] or ["invalid"]
            if time.monotonic() >= end:
                return None
            self.rest = (self.rest + self.wire.read(min(self.wire.in_waiting or 1, 2048)))[-4000:]


class Keyboard:
    """One reader for the keyboard, so a prompt and a running session never compete for the same Enter."""

    def __init__(self, source=None):
        self.lines = Queue()
        Thread(target=self._read, args=(source or sys.stdin,), daemon=True).start()

    def _read(self, source):
        for text in source:
            self.lines.put(text)
        self.lines.put(None)  # the window closed

    def ask(self, question):
        print(question, end="", flush=True)
        text = self.lines.get()
        return "q" if text is None else text.strip().lower()

    def quits(self, question):
        return self.ask(question) in ("q", "quit")

    def pressed(self):
        try:
            self.lines.get_nowait()
            return True
        except Empty:
            return False


def choose_port(keys):
    found = loader.ports()
    if not found and any((p.vid, p.pid) == (0x303A, 0x1001) for p in loader.list_ports.comports()):
        raise Stop("The ESP is here, but its cable is in the wrong USB socket. Move the cable to the\n"
                   "other socket on the ESP and start this again.")
    if not found:
        raise Stop("No ESP found. Plug its USB cable into this computer, then start this again.\n"
                   "If it still is not found, try another cable or another port on the computer.")
    if len(found) == 1:
        return found[0]
    port = keys.ask("More than one board is plugged in: " + ", ".join(found) + "\nType the one to use: ").upper()
    if port not in found:
        raise Stop("That is not one of them.")
    return port
