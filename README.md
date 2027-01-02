# WRAITH-Link

Open hardware experiments, ESP32-S3 firmware and offline USB tools for vehicle interfaces. [WRAITH](https://github.com/Officialsparxx/WRAITH) is the separate desktop diagnostics and tuning project.

**Rev C is an experimental J1850 VPW adapter.** A prototype passed 100 of 100 isolated self-echo messages. The physical interface is still under evaluation. The passive listener can record traffic that is already present. It has no vehicle request, ECU readout or programming command.

The separate [one-request development kit](vpw-revc/first-read/README.md) includes the isolated desk recording. A supervised Mode 01 PID 00 request on a vehicle returned a separate CRC-valid support reply from source 10 hex. It advertised 17 PIDs. A second, bounded key-on session received all 17 requested readings. Voltage at the loaded plug, electrical protection and sustained reliability remain unverified.

The new [Windows diagnostics kit](vpw-revc/diagnostics/README.md) includes two offline rehearsals, strict file review and separate vehicle setup. The [stored-code reader](vpw-revc/codes/README.md) has been exercised with synthetic replies. The real snapshot included a code count only. None of the released applications support ECU writes, clearing codes or tuning.

Use **0.1.2 or later**. Earlier previews showed a [false 0.6 V at rest](vpw-revc/README.md#false-06-v-at-rest) on GPIO10. To check the isolated DATA terminal yourself, follow the [idle-voltage diagram](vpw-revc/idle-meter.svg).

## Choose a starting point

| Goal | Start here |
| --- | --- |
| Prepare a Windows 10 or 11 x64 laptop | [Windows preview releases](https://github.com/Officialsparxx/WRAITH-Link/releases) and [listener instructions](vpw-revc/car-listen/README.md) |
| Review the circuit or check a part | [Rev C hardware](vpw-revc/README.md), [wiring diagram](vpw-revc/wiring-picture.png) and [net list](vpw-revc/simulation/wiring.csv) |
| Label OBD-II wires | [4 × 6 in label sheet (recommended)](vpw-revc/wire-flags/OBD-II-wire-flags-4x6.pdf) or [3 × 2 in, Letter and A4 sheets](vpw-revc/wire-flags/README.md) |
| Exercise the adapter off the vehicle | [Bench test](vpw-revc/pump-test/README.md). This program **actively drives DATA**. |
| Exercise a host with synthetic replies | [USB simulator](firmware/README.md). No vehicle interface is involved. |
| Check ELM-style serial compatibility | [Rev C RX profile](vpw-revc/elm-serial/README.md). Identification and monitoring only. A separate native test peer provides synthetic replies. |
| Review Rev C electrical and timing experiments | [ADC window and detached fixtures](vpw-revc/pid00-fixture/README.md). Development tools with no vehicle qualification. |
| Review the fixed Mode 01 experiments | [First support request](vpw-revc/first-read/README.md) and [bounded snapshot](vpw-revc/snapshot/README.md). The listener and ELM RX profile remain receive-only. |
| Review saved measurements or stored-code fragments | [Windows diagnostics](vpw-revc/diagnostics/README.md). Opening a file does not open a serial port. |
| Add an adapter, improve tests or propose a change | [Contributing](CONTRIBUTING.md) |

The laptop ZIP runs without a development environment. Extract it in full, leave the vehicle disconnected and read `START-HERE.txt`. Run **01 Check Laptop** first. It verifies the image, tests the log directory and enumerates compatible USB bridges without opening a serial port. The preview is unsigned.

### Limits that matter

- **Keep the bench transmitter off the vehicle.** Never drive, request data or program an ECU with this prototype. USB power does not electrically isolate a shared data line.
- A passive program can still be connected through faulty hardware. Resolve unexplained idle voltages, wrong components and exposed metal before considering any connection. Use a fixed, insulated connector and verify the vehicle-specific pinout. Never use loose probe tips in a vehicle socket.
- The simulator and listener use different protocols. The desktop application cannot open a raw `LISTEN` stream as an ELM adapter. Keep it closed while running these tools.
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
