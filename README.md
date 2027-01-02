# WRAITH-Link

WRAITH-Link is an open-source vehicle diagnostic interface. Rev C uses a USB-powered ESP32-S3 to send read-only requests over SAE J1850 VPW and record the replies. Open the recordings in [WRAITH](https://github.com/Officialsparxx/WRAITH) to inspect the raw frames, timing and decoded readings.

## Verified on a 1997 Buick Riviera

**Rev C established two-way communication with the Riviera.** On January 2, 2027, we ran two supervised tests on the supercharged 3.8 L model with the car parked, ignition on and engine off.

| Test | What Rev C recorded |
| --- | --- |
| [Mode 01 discovery](vpw-revc/first-read/README.md) | The reply to `01 00` came from address `0x10` and listed **17 supported parameter IDs (PIDs)**. |
| [Mode 01 snapshot](vpw-revc/snapshot/README.md) | Rev C requested each PID once and recorded **17 matching replies in about 15 seconds**. WRAITH verified the checksums of all 34 snapshot frames offline. |

The passive listener saw no traffic during two key-on intervals. After Rev C sent the discovery request, the receive pin picked up the board's own transmission, then a **separate reply 12.61 ms after the echo ended**. The transmit pin stayed idle through all 82 transitions in the reply. We independently decoded those transitions and [verified the response and its checksum](https://github.com/Officialsparxx/WRAITH/blob/main/docs/diagnostic-evidence.md).

Both tests used dedicated RAM programs on one Rev C assembly. The [Windows listener release](https://github.com/Officialsparxx/WRAITH-Link/releases) and [ELM-compatible RX firmware](vpw-revc/elm-serial/README.md) are receive-only. The vehicle snapshot reported a fault count. We tested the separate [Mode 03 stored-code reader](vpw-revc/codes/README.md) with synthetic replies only.

> **Hardware limits.** The two supervised runs established communication on one assembly. Voltage at the loaded connector, protection against electrical faults and sustained operation remain unverified. Keep bench transmitters disconnected from the vehicle and [stay in offline review](vpw-revc/diagnostics/START-HERE.txt) until the electrical checks are complete. No firmware here clears codes, changes a calibration or programs an ECU.

## Choose a starting point

| Goal | Start here |
| --- | --- |
| Review a snapshot or a stored-code reply | The [Windows diagnostics kit](vpw-revc/diagnostics/README.md) includes two offline rehearsals. Try either without a serial port. |
| Inspect the read firmware | [Discovery](vpw-revc/first-read/README.md), [3- or 17-item snapshot](vpw-revc/snapshot/README.md) and [single Mode 03 response](vpw-revc/codes/README.md). Each program stops on an error and never retries a request. |
| Record existing traffic on Windows 10 or 11 x64 | [Passive listener instructions](vpw-revc/car-listen/README.md) and [Windows releases](https://github.com/Officialsparxx/WRAITH-Link/releases) |
| Review the circuit or check a part | [Rev C hardware](vpw-revc/README.md), [wiring diagram](vpw-revc/wiring-picture.png) and [net list](vpw-revc/simulation/wiring.csv) |
| Label OBD-II wires | [4 × 6 in label sheet (recommended)](vpw-revc/wire-flags/OBD-II-wire-flags-4x6.pdf) or [3 × 2 in, Letter and A4 sheets](vpw-revc/wire-flags/README.md) |
| Test the adapter on an isolated bench | [Bench test](vpw-revc/pump-test/README.md). The tested assembly received 100 of 100 messages it sent to itself. This program **actively drives DATA**. |
| Exercise a host with synthetic replies | [USB simulator](firmware/README.md). No vehicle interface is involved. |
| Check ELM-style serial compatibility | [Rev C RX profile](vpw-revc/elm-serial/README.md). Identification and monitoring only. A separate native test peer provides synthetic replies. |
| Inspect signal timing and local voltage | [ADC recordings and isolated fixtures](vpw-revc/pid00-fixture/README.md) and [idle-voltage diagram](vpw-revc/idle-meter.svg) |
| Add an adapter, improve tests or propose a change | [Contributing](CONTRIBUTING.md) |

For the **passive listener**, use version **0.1.2 or later**. Earlier builds showed a [false 0.6 V at rest](vpw-revc/README.md#false-06-v-at-rest) on GPIO10. Extract the unsigned Windows ZIP in full, leave the vehicle disconnected and read `START-HERE.txt`. Run **01 Check Laptop** first. It verifies the image, tests the log directory and lists compatible USB bridges without opening a serial port.

### Limits that matter

- **Do not use Rev C while driving.** USB power does not electrically isolate the data line. Keep the vehicle disconnected for bench work. The [electrical checks](vpw-revc/README.md) still apply to every assembly.
- A passive program can still be connected through faulty hardware. Resolve unexplained idle voltages, wrong components and exposed metal before considering any connection. Use a fixed, insulated connector and verify the vehicle-specific pinout. Never use loose probe tips in a vehicle socket.
- Give one program control of the serial port at a time. The listener records a raw `LISTEN` stream. Open the saved files in [WRAITH's recording viewer](https://github.com/Officialsparxx/WRAITH/blob/main/docs/link-readers.md). ELM clients require the separate RX profile for monitoring.
- Captures may contain a VIN and other identifying data. Logs stay local. Do not post raw captures.

## Repository layout

Each physical adapter keeps its hardware, firmware, tests and protocol notes together. Shared ESP32-S3 RAM image checks and loading live in [wraith_link](wraith_link/ram_loader.py). The [serial helper](wraith_link/serial_link.py) handles input framing and port selection. The separate [simulator](firmware/) provides repeatable USB fixtures for desktop development. Future adapters can share the loader without inheriting Rev C pin assignments or transmitter capabilities.

## Offline checks

Use Python 3.11 or 3.13 in a virtual environment. The checks below do not open a serial port. See the [hardware page](vpw-revc/README.md#reproducing-the-checks) for native firmware tests and circuit simulation.

```sh
python -m pip install esptool==5.2.0 pyserial==3.5
python -m unittest discover -s tests
python vpw-revc/car-listen/listen.py --image
python vpw-revc/car-listen/tests/test_window.py
python vpw-revc/pump-test/tests/test_window.py
python vpw-revc/source/check_picture.py vpw-revc/picture-guide.html vpw-revc/simulation/wiring.csv --self-test
```

## License

Original code, diagrams and documentation are available under [GPL-3.0-or-later](LICENSE). See [third-party notices](THIRD-PARTY.md) for the controller runtime, embedded fonts and Windows dependencies.
