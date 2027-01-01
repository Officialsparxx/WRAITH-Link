"""Check Q1 and Q3, set the blue board, and let Rev C send to itself on the desk. Writes nothing to the ESP's storage.

Double-click "Start Pump Test.cmd", or:
  python pump_test.py            the full test, with questions
  python pump_test.py --joints   only check the joints, pump off
  python pump_test.py --image    only look at the program file, no connection
  python pump_test.py --build    rebuild the program with PlatformIO's ESP-IDF
"""
from contextlib import redirect_stdout
from pathlib import Path
import argparse
import io
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from wraith_link.serial_link import Keyboard, LineReader, Stop, choose_port, loader  # noqa: E402

IMAGE = HERE / "pump_test.bin"
KEEP_ALIVE = 0.25  # the ESP stops the pump after 1.5 s without one
JOINTS = {
    "apart": ("Blue-green and blue wires are kept apart",
              "Pin 10 follows pin 9, so those two joints are touching next to Q3.\n"
              "     Bend R11's bare leg away from the blue-green wire's joint."),
    "line": ("Pin 10 at rest (target 0 to 0.150 V)",
             "It should be 0, so something is feeding it. You can sort that out later:\n"
             "     pull the blue wire's plug off the ESP and start this again. Q1, Q3 and the blue\n"
             "     board do not need it."),
    "r13": ("R13 is in place", ""),  # explained in session()
    "ground": ("The listening side reaches ground", {
        "open": "Check the joints on R14 (blue, gray, brown) and R11 (brown, black, orange).",
        "short": "Something joins the blue wire straight to ground."}),
}
REASONS = {
    "asked": "You stopped it.",
    "time": "Ten minutes are up.",
    "quiet": "The ESP stopped hearing from this window.",
    "line": "Something put voltage on the data line, so the ESP stopped.\n"
            "  Unplug USB. Check that R7 is loose and that Q2's wires are not swapped.",
    "refused": "The ESP checked the joints again and would not start.",
}


class Link(LineReader):
    """The isolated desk program accepts single-letter commands after loading."""
    TAG = b"PUMP "

    def send(self, key):
        self.wire.write(key)


def note(line, found):
    """Keep one CHECK or DETAIL line from the ESP. True if it was one."""
    if line[0] == "CHECK" and len(line) == 4 and line[1] in JOINTS:
        found[line[1]] = (line[2], int(line[3]))
    elif line[0] == "DETAIL":
        found["detail"] = line[1:]
    else:
        return False
    return True


def show(found, say=print):
    """Explain the joint checks. Returns "good", "no r13" if only that one is missing, or "bad"."""
    detail = found.pop("detail", [])
    if set(found) != set(JOINTS):
        raise Stop("The ESP's answer was incomplete. Try again.")
    if found["apart"][0] == "skip":
        say("  The blue wire is off the ESP, so the listening side is skipped. That is fine for now.\n"
            "  (If it is plugged in, R14 or R11 has a loose joint.)")
    for name, (title, help_) in JOINTS.items():
        result, mv = found[name]
        if result == "skip":
            continue
        good = result in ("ok", "high")
        status = "good" if result == "ok" else "high, bench only" if good else "NOT YET"
        say(f"  {title + ' ':.<46} {status}   ({mv / 1000:.3f} V)")
        if result == "high":
            say("     Keep the vehicle disconnected. Check idle DATA to GROUND with a meter.")
        if not good and name != "r13":
            say("     " + (help_ if isinstance(help_, str) else help_.get(result, "Check those joints.")))
    if detail:
        say("  Diagnostic readings for pin 10 " + " ".join(detail[:4]) + ", spare pin " + " ".join(detail[4:]))
    bad = {name for name, (result, _) in found.items() if result not in ("ok", "high", "skip")}
    return "good" if not bad else "no r13" if bad == {"r13"} else "bad"


def joints(link, say=print):
    """Ask for the joint checks and explain them."""
    link.send(b"c")
    found = {}
    while True:
        line = link.line(4)
        if line is None:
            raise Stop("The ESP did not answer. Unplug USB, plug it back in and try again.")
        if not note(line, found) and line[0] == "JOINTS":
            return show(found, say)


def run(link, stop, say=print, tick=lambda seconds: None, key=b"g"):
    """Keep the pump going until `stop()` says so or the ESP ends it. Returns the ESP's reason."""
    link.send(key)
    on, asked, heard, sent = False, False, time.monotonic(), 0.0
    while True:
        now = time.monotonic()
        if on and not asked and stop():
            link.send(b"s")
            asked = True
        elif on and not asked and now - sent >= KEEP_ALIVE:
            link.send(b"k")
            sent = now
        line = link.line(0.05)
        if line:
            heard = time.monotonic()
            if line[0] == "ON":
                on = True
                say("\nPUMP ON")
            elif line[0] == "RUN":
                tick(int(line[1]))
            elif line[0] == "OFF":
                return line[1]
        elif time.monotonic() - heard > 4:
            raise Stop("Lost contact with the ESP. It may have restarted, which also stops the pump.\n"
                       "Unplug USB and check for anything touching that should not.")


def check_q3(link, keys):
    """Hold pin 9 high, then low, while the person reads the orange wire."""
    print("\nQ3 CHECK, with the pump off\n"
          "  Put the red probe on the orange wire, where it meets R8 (red, red, orange).\n"
          "  Q3 should be ON now. The meter should read about 0 V.")
    if keys.quits("Press Enter for the second half, or type Q to stop: "):
        return
    link.send(b"0")
    line = link.line(3)
    if not line or line[:2] != ["Q3", "low"]:
        raise Stop("The ESP did not answer. Unplug USB, plug it back in and try again.")
    print("  Q3 should be OFF now. The meter should read about 3 V.\nPress Enter when you have read it.")
    sent, done = 0.0, False
    while not done:
        if keys.pressed():
            link.send(b"1")
        elif time.monotonic() - sent >= KEEP_ALIVE:
            link.send(b"k")
            sent = time.monotonic()
        done = link.line(0.05) == ["Q3", "high"]
    print("\n  0 V, then about 3 V ........ Q3 works.\n"
          "  About 3 V both times ....... Q3 never turns on. A leg is loose, or two wires are swapped.\n"
          "  About 0 V both times ....... Q3 is stuck on, or R8 or D4 has a loose joint.\n"
          "  0 V, then about 1.7 V ...... two of Q2's legs are touching each other.")


SELF = {  # what the ESP says went wrong, and where to look
    "joints": "The joint marked NOT YET has to be sorted out first. Nothing was sent.",
    "blue": "Plug the blue wire back onto pin 10 first. This test listens through it.",
    "path": "Nothing got through to pin 10, so the sending side has a break or a part turned around.\n"
            "  Look at R7, Q2, D5 and R9. The diode test on Q2 is the quickest check.",
    "busy": "Something else is already talking on the data line, so nothing was sent.\n"
            "  Is this plugged into the car? This test is only for the desk.",
    "stuck": "The line went up before anything was sent. Q3 is not holding the sender off,\n"
             "  or two of Q2's legs are touching. Run the Q3 check.",
    "never": "The line never went up at full power. Look at Q2, R7 and VOUT+.",
    "holds": "The line went up and did not let go again. Look at Q3 and the blue-green wire.",
    "garbled": "The line moves, but some messages came back wrong. Record the numbers above.",
}


def self_test(link, keys):
    """Let the adapter send to itself, then offer to hold the line up for the meter."""
    print("\nSELF-TEST\n"
          "  The ESP sends 100 messages on your data line and listens for them on pin 10.\n"
          "  R7 has to be joined to Q2, and the blue wire has to be on pin 10.\n"
          "  It must NOT be plugged into the car.")
    if keys.quits("Press Enter to start, or type Q to go back: "):
        return
    link.send(b"t")
    print()
    found = {}
    while True:
        line = link.line(10)
        if line is None:
            raise Stop("The ESP stopped answering. It may have restarted, which also switches the sender off.\n"
                       "Unplug USB and check for anything touching that should not.")
        if note(line, found):
            continue
        if line[:2] == ["SELF", "path"]:
            print(f"  Sending path rise at pin 10, pump off ......... {int(line[2])} mV")
        elif line[:2] == ["SELF", "pulse"]:
            print(f"  Slowest up {int(line[2]) / 10:.1f} us, slowest down {int(line[3]) / 10:.1f} us")
        elif line[:2] == ["SELF", "heard"]:
            print(f"  Messages heard back correctly ................ {line[2]} of {line[3]}")
        elif line[:2] == ["SELF", "done"]:
            break
    if line[2] == "joints":
        print("The ESP measured the joints again and did not like one of them, four times in a row:")
        show(found)
    if line[2] != "ok":
        print("\nNOT YET. " + SELF.get(line[2], line[2]))
        return
    print("\nDesk loopback passed. This does not qualify the adapter for vehicle use.\n\n"
          "One last thing for your meter. Put the red probe where R9 meets D5.\n"
          "The ESP will hold the line up for 30 seconds. It should read about 7.3 to 8.3 V.")
    if keys.quits("Press Enter to hold it up, or type Q to skip: "):
        return
    link.send(b"h")
    line = link.line(4)
    if line != ["HOLD", "up"]:
        print("It would not hold. " + SELF.get(line[2] if line and len(line) > 2 else "", "Try the self-test again."))
        return
    print("  Holding. Press Enter when you have read it.")
    sent = 0.0
    while True:
        if keys.pressed():
            link.send(b"s")
        elif time.monotonic() - sent >= KEEP_ALIVE:
            link.send(b"k")
            sent = time.monotonic()
        line = link.line(0.05)
        if line and line[:2] == ["HOLD", "down"]:
            break
    print("Line released." if line[2] in ("asked", "time") else "Line released early. " + SELF.get(line[2], "It could not stay up: " + line[2]))


def connect(port):
    image = loader.verified_image(IMAGE.read_bytes())
    wire = loader.serial.Serial(port=None, baudrate=115200, timeout=0.1, write_timeout=3)
    wire.port = port
    wire.dtr = wire.rts = False
    try:
        wire.open()
    except loader.serial.SerialException:
        raise Stop(f"{port} is busy. Close anything else that is talking to the ESP, then try again.") from None
    try:
        with redirect_stdout(io.StringIO()):  # esptool is chatty
            loader.run_image(wire, image)
        wire.timeout = 0.02
        link = Link(wire)
        if link.line(8) != ["READY", "1"]:
            raise Stop("The program did not start. Unplug USB, plug it back in and try again.")
    except BaseException:
        wire.close()
        raise
    return link


def session(link, keys):
    print("\nChecking your joints with the pump off:")
    state = joints(link)
    if state == "bad":
        print("\nThe pump stays off until that is fixed. You can still check Q3.")
    elif state == "no r13":
        print("\nR13 is missing or loose. Quit and repair it before the self-test. A reset while\n"
              "the pump is charged can damage pin 9. Do not unplug USB with the pump running.")
    while True:
        print("\n  1  Check Q3, pump off\n"
              "  2  Run the pump, to check Q1 and set the blue board" + ("  (fix the joints first)" if state == "bad" else "") +
              "\n  3  Self-test: send to itself and listen, no car"
              "\n  Q  Quit")
        pick = keys.ask("Type 1, 2, 3 or Q, then press Enter: ")
        if pick in ("q", "quit"):
            return int(state == "bad")
        if pick == "1":
            check_q3(link, keys)
        elif pick == "3":
            self_test(link, keys)
        elif pick == "2" and state != "bad":
            print("\nPut the red probe on VIN+ first.")
            if not keys.quits("Press Enter to start the pump, or type Q to go back: ") and not pump(link, keys, state):
                return 1


def pump(link, keys, state):
    """One run of the pump. False if the ESP stopped it because something is wrong."""
    why = run(link, keys.pressed, lambda text: print(
        text + "\n"
        "  VIN+ should jump to about 3.3 V. That is Q1 switching on.\n"
        "  Then move the red probe to VOUT+ and turn the screw until it reads about 9.5 V.\n"
        "  It stops by itself after 10 minutes.\n"
        "Press Enter to stop the pump."), lambda s: print(f"  on for {s // 60}:{s % 60:02}", end="\r", flush=True),
        b"n" if state == "no r13" else b"g")
    print(f"\nPUMP OFF. {REASONS.get(why, why)}")
    return why not in ("line", "refused")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    for flag in ("--joints", "--image", "--build"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args()
    if args.build:
        from wraith_link.build import build
        build(HERE, "pump_test")
    if args.build or args.image:
        print(f"Program file is fine: {len(loader.verified_image(IMAGE.read_bytes()))} bytes, RAM only. Nothing was connected.")
        return 0
    if args.joints:
        link = connect(choose_port(Keyboard()))
        try:
            good = joints(link)
        finally:
            link.wire.close()
        print({"good": "Bench checks complete. Review any warnings above.", "no r13": "Repair R13 before the self-test.",
               "bad": "Something still needs fixing. Unplug USB before you solder."}[good])
        return 1 if good == "bad" else 0
    keys = Keyboard()
    print("WRAITH-Link pump test\n\n"
          "This checks Q1 and Q3, sets the blue board, and lets the adapter send to itself.\n"
          "It changes nothing on the ESP. Unplug USB and it is gone.\n\n"
          "Make sure of these first:\n"
          "  1. The adapter is not plugged into the car.\n"
          "  2. No bare wires are touching each other.\n"
          "  3. R7 stays loose until the blue board is set to about 9.5 V.\n"
          "  4. The meter is on DC volts, with the black probe on ground.\n")
    if keys.quits("Press Enter when all four are true, or type Q to quit: "):
        return 1
    port = choose_port(keys)
    print(f"Loading it into the ESP on {port}...")
    link = connect(port)
    try:
        return session(link, keys)
    finally:
        try:
            link.send(b"s")  # harmless if the pump is already off
            link.wire.close()
        except Exception:
            pass  # the ESP stops the pump by itself when this window goes quiet
        print("\nUnplug USB before you touch any wires.")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Stop as why:
        print("\n" + str(why))
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nStopped. The pump switches off within two seconds. Unplug USB before you touch any wires.")
        sys.exit(1)
    except Exception as problem:  # esptool and serial errors, in their own words
        print(f"\nThat did not work: {problem}\nUnplug USB, plug it back in and try again.")
        sys.exit(1)
