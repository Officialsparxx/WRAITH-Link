"""WRAITH-Link Rev C. Capture VPW traffic with the RAM-only listener.

Double-click "Start Car Listen.cmd", or:
  python listen.py            listen, with questions
  python listen.py --image    only look at the program file, no connection
  python listen.py --check    check image, log access and visible ports without opening one
  python listen.py --desk     load only the listener with both leads isolated
  python listen.py --build    rebuild the program with PlatformIO's ESP-IDF
"""
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import io
import re
import sys
import time

HERE = Path(__file__).resolve().parent
FROZEN = getattr(sys, "frozen", False)
if not FROZEN:
    sys.path.insert(0, str(HERE.parents[1]))
from wraith_link import serial_link as desk  # noqa: E402

IMAGE = HERE / "car_listen.bin"
IMAGE_SHA256 = "107124675879c24529d451865a4c19939ab316411c932b48d5c2ea0a093270d1"
LOGS = (Path(sys.executable).parent if FROZEN else HERE) / "logs"
REST_TARGET_MV = 150
REST_LIMIT_MV = 800
# Only the addresses that are well known on GM Class 2. Anything else is shown by its number.
WHO = {0x10: "engine computer", 0x40: "body computer", 0xF1: "scan tool"}
GOOD_TO_KNOW = ("  Silence does not mean it is broken. This listener never requests a reply.\n"
                "  We have not established whether this car speaks spontaneously.")


def listener_image():
    # A different, valid RAM image (including the desk transmitter) must never be loaded here.
    image = IMAGE.read_bytes()
    if sha256(image).hexdigest() != IMAGE_SHA256:
        raise desk.Stop("Unexpected listener firmware. Keep the car disconnected and extract a clean copy.")
    return desk.loader.verified_image(image)


def check_laptop():
    print(f"Verified the {len(listener_image())}-byte ESP32-S3 listener image.")
    LOGS.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=LOGS) as test:
        probe = Path(test) / "check.txt"
        probe.write_bytes(b"VPW\n")
        if probe.read_bytes() != b"VPW\n":
            raise desk.Stop("Log storage check failed.")
    print(f"Writable log folder: {LOGS}")
    ports = desk.loader.ports()
    print("No serial port was opened. The car must remain disconnected.")
    if not ports:
        print("No CH343 detected. Check the USB data cable, UART socket and driver before leaving.")
        return 2
    print("CH343 detected: " + ", ".join(ports))
    print("This checks the laptop only. It cannot verify the adapter wiring or the vehicle.")
    return 0


class Ear(desk.LineReader):
    """The listener accepts no commands after the RAM load."""
    TAG = b"LISTEN "


def who(source):
    return f"possible {WHO[source]} ({source:02X})" if source in WHO else f"module {source:02X}"


def connect(port):
    image = listener_image()
    if port not in desk.loader.ports():
        raise desk.Stop("The selected CH343 disappeared. Keep the car disconnected.")
    wire = desk.loader.serial.Serial(port=None, baudrate=115200, timeout=0.1, write_timeout=3)
    wire.port = port
    wire.dtr = wire.rts = False
    try:
        wire.open()
    except desk.loader.serial.SerialException:
        raise desk.Stop(f"{port} is busy. Close the pump test window or anything else using the ESP, then try again.") from None
    try:
        with redirect_stdout(io.StringIO()):  # esptool is chatty
            desk.loader.run_image(wire, image)
        wire.timeout = 0.02
        ear = Ear(wire)
        ready = ear.line(8)
        if (not ready or len(ready) != 3 or ready[:2] != ["READY", "1"]
                or not re.fullmatch(r"[0-9]{1,4}", ready[2])):
            raise desk.Stop("The program did not start. Unplug USB, plug it back in and try again.")
        rest = int(ready[2])
    except BaseException:
        wire.close()
        raise
    return ear, rest


class Log:
    """What was heard, on screen and in a file on this computer."""

    def __init__(self, folder=LOGS):
        folder.mkdir(exist_ok=True)
        self.path = folder / f"listen-{datetime.now():%Y%m%d-%H%M%S-%f}.txt"
        self.file = self.path.open("x", encoding="ascii", buffering=1)
        try:
            self.file.write("milliseconds\tbytes\tresult\n")
            self.health = self.path.with_suffix(".health.tsv").open("x", encoding="ascii", buffering=1)
        except BaseException:
            self.file.close()
            raise
        self.results, self.talkers, self.dropped = Counter(), Counter(), 0
        self.invalid = self.gaps = self.edges = self.last_second = 0
        self.outcome = "interrupted"

    def begin(self, rest):
        self.health.write(f"# rev-c\t{datetime.now().astimezone().isoformat()}\t{IMAGE_SHA256}\trest_mV={rest}\n")
        self.health.write("esp_seconds\tedges\thigh_ms\tdropped_total\n")

    def tick(self, second, edges, up, dropped):
        if self.last_second and (second <= self.last_second or dropped < self.dropped):
            raise desk.Stop("The ESP restarted or its counters went backwards. Stop the session.")
        if self.last_second:
            self.gaps += second - self.last_second - 1
        self.last_second, self.dropped = second, dropped
        self.edges += edges
        self.health.write(f"{second}\t{edges}\t{up}\t{dropped}\n")

    def message(self, ms, text, result):
        data = bytes.fromhex(text)
        self.file.write(f"{ms}\t{data.hex(' ').upper()}\t{result}\n")
        self.results[result] += 1
        source = data[2] if result == "good" and len(data) >= 4 else None
        if source is not None:
            self.talkers[source] += 1
        print(f"  {ms / 1000:8.3f} s  {data.hex(' ').upper():<36} " + (who(source) if source is not None else result if result != "good" else ""))

    def close(self):
        try:
            self.file.close()
        finally:
            with self.health as health:
                health.write(f"# {self.outcome}\tframes={sum(self.results.values())}\tinvalid_serial={self.invalid}"
                             f"\tmissing_ticks={self.gaps}\n")


def running_tick(line):
    """Reject damaged UART fragments, including a partial line followed by a TICK."""
    if len(line) != 5 or not all(re.fullmatch(r"[0-9]{1,10}", value) for value in line[1:]):
        return None
    second, edges, up, drops = map(int, line[1:])
    if not second or up > 1000 or max(second, edges, drops) > 0xFFFFFFFF:
        return None
    return second, edges, up, drops


def report_line(line, log):
    if line[0] == "READY":
        raise desk.Stop("The ESP restarted during capture. Stop the session.")
    if line[0] == "TICK":
        tick = running_tick(line)
        if tick is not None:
            log.tick(*tick)
            if tick[2] > 900:
                raise desk.Stop("The data line was UP for over 90% of a second. Stop and disconnect DATA now.")
            return True
    elif (line[0] == "MSG" and len(line) == 4
          and re.fullmatch(r"[0-9]{1,10}", line[1]) and int(line[1]) <= 0xFFFFFFFF
          and re.fullmatch(r"(?:[0-9A-Fa-f]{2}){1,32}", line[2])
          and line[3] in {"good", "crc", "long", "broken"}):
        log.message(int(line[1]), line[2], line[3])
        return True
    log.invalid += 1
    return False


def listen(ear, keys, log, first_hint=15):
    """Read until Enter, a device fault or a lost serial heartbeat."""
    started = last_tick = time.monotonic()
    hinted = False
    while not keys.pressed():
        line = ear.line(0.05)
        now = time.monotonic()
        if line and report_line(line, log) and line[0] == "TICK":
            last_tick = now
            if not log.results and not hinted and now - started > first_hint:
                hinted = True
                detail = f"{log.edges} stray changes" if log.edges else "no edges detected"
                print(f"  Nothing yet ({detail}).\n" + GOOD_TO_KNOW)
        if now - last_tick > 5:
            raise desk.Stop("The ESP went quiet. Stop and check the USB connection off the car.")
    return log.edges


def summary(log):
    total = sum(log.results.values())
    if total:
        print(f"\nReceived {total} frames. {log.results['good']} passed the firmware CRC check.")
        for source, n in log.talkers.most_common():
            print(f"  {who(source)}: {n}")
    else:
        print("\nHeard no messages. " + (f"The ESP counted {log.edges} signal changes." if log.edges else GOOD_TO_KNOW))
    if log.dropped or log.gaps or log.invalid:
        print(f"  Capture may be incomplete. Device drops {log.dropped}, missing ticks {log.gaps}, "
              f"invalid serial records {log.invalid}.")
    print(f"Frames: {log.path}\nHealth: {log.health.name}")
    print("Keep both files private. Vehicle traffic may contain the VIN.")


def check_desk(ear, log=None):
    """Observe a few live heartbeats with both probes isolated. No serial commands after loading."""
    deadline = time.monotonic() + 5
    last = count = 0
    while time.monotonic() < deadline:
        line = ear.line(0.2)
        if not line:
            continue
        tick = running_tick(line) if line[0] == "TICK" else None
        if tick is None or (last and tick[0] != last + 1):
            raise desk.Stop("Unexpected traffic or missing heartbeat with DATA disconnected.")
        print("  second %d, edges %d, high %d ms, drops %d" % tick)
        if any(tick[1:]):
            raise desk.Stop("Unexpected activity on the isolated input. Keep the vehicle disconnected.")
        if log is not None:
            log.tick(*tick)
        last = tick[0]
        count += 1
        if count == 3:
            print("Three quiet heartbeats received. This does not verify the vehicle wiring.")
            return
    raise desk.Stop("The ESP went quiet during the isolated check.")


def capture(ear, keys, rest):
    log = Log()
    try:
        log.begin(rest)
        print(f"Saving to {log.path}", flush=True)
        # The board could have restarted while waiting at a prompt. Recheck it
        # with the vehicle disconnected. Never discard input after this point.
        print("Keep the plug OFF the car. Checking three fresh heartbeats...", flush=True)
        ear.wire.reset_input_buffer()
        ear.rest = b""
        check_desk(ear, log)
        if keys.pressed():
            raise desk.Stop("Cancelled during the isolated check. Keep the plug disconnected.")
        print("\nLISTENING. Keep the engine off and the vehicle stationary.\n"
              "  1. With the key off, connect only the verified, secured plug.\n"
              "     GROUND to pin 5 and DATA to pin 2. No connection to pin 16.\n"
              "  2. Turn the key to ON. Do not start the engine.\n"
              "  3. After 30 seconds, key off. Disconnect the vehicle plug, then press Enter.\n"
              "If anything behaves unexpectedly, stop and disconnect the vehicle plug immediately.\n", flush=True)
        listen(ear, keys, log)
        log.outcome = "stopped"
    finally:
        print("\nKey off. Unplug the vehicle connector before USB. For a breakout, DATA off first, then GROUND.")
        log.close()
        summary(log)


def main():
    parser = argparse.ArgumentParser(description="WRAITH-Link Rev C passive listener")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--image", action="store_true", help="verify the RAM image offline")
    mode.add_argument("--check", action="store_true", help="check laptop and USB detection, no port opened")
    mode.add_argument("--desk", action="store_true", help="load listener and check heartbeats off the car")
    if not FROZEN:
        mode.add_argument("--build", action="store_true", help="build the RAM image from source")
    args = parser.parse_args()
    if args.check:
        return check_laptop()
    if getattr(args, "build", False):
        from wraith_link.build import build
        build(HERE, "car_listen")
    if getattr(args, "build", False) or args.image:
        print(f"Verified {len(listener_image())} bytes of RAM-only listener firmware. No serial port opened.")
        return 0
    keys = desk.Keyboard()
    print("WRAITH-Link Rev C  |  PASSIVE LISTENER\n\n"
          "This resets the ESP and loads a listener in RAM. It sends no vehicle requests.\n"
          "Close WRAITH and all other serial tools. Keep both probes OFF the car.\n")
    if args.desk:
        print("Desk check only. Keep the leads isolated and disconnected throughout.")
    else:
        print("Proceed only after a 100/100 desk pass in the final assembly, an idle DATA voltage\n"
              "check and a verified keyed plug or fixed breakout. No loose tips or bare wires.\n"
              "Vehicle parked, key off, engine off. Laptop on battery. No charging cables.\n")
    if keys.ask("Press Enter to load the ESP with both leads disconnected, or Q to quit: "):
        return 1
    port = desk.choose_port(keys)
    print(f"Loading the listener on {port}...")
    ear, rest = connect(port)
    try:
        print(f"Startup GPIO10 sample with the car disconnected: {rest / 1000:.3f} V.")
        print("ADC released before listening. Check the DATA tip separately.")
        if rest > REST_LIMIT_MV:
            raise desk.Stop("The input is above the bench limit. Keep the vehicle disconnected.")
        if rest > REST_TARGET_MV:
            print("WARNING. GPIO10 exceeds the 0.150 V bench target. Keep the car disconnected.\n"
                  "Use a DC voltmeter at the external tips, black on adapter GROUND, red on DATA.\n"
                  "A quiet digital input cannot explain a voltage offset.")
        if args.desk:
            check_desk(ear)
            return 0
        if rest > REST_TARGET_MV:
            if keys.ask("Only if DATA is near zero and you have explained the offset, type CHECKED. Enter stops: ") != "checked":
                return 1
        if keys.ask("Keep the plug OFF the car. Press Enter to begin recording, or Q to quit: "):
            return 1
        capture(ear, keys, rest)
        return 0
    finally:
        ear.wire.close()


if __name__ == "__main__":
    # A redirected Windows console can default to a code page that cannot
    # represent the user's folder name. Keep the on-disk capture format ASCII.
    if sys.stdout is not None and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        sys.exit(main())
    except (desk.Stop, OSError, ValueError) as why:
        print(f"\nStopped. {why}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nStopped. Disconnect the vehicle plug before USB.")
        sys.exit(1)
    except Exception as problem:
        print(f"\nStopped. Disconnect the vehicle plug before USB. {problem}")
        sys.exit(1)
