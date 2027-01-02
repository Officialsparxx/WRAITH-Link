# WRAITH-Link RX

An optional serial command profile for the **ESP32-S3 Rev C**. It implements a small ELM327-compatible subset for identification and passive J1850 VPW monitoring. It cannot request PIDs, read stored codes, clear faults, program modules or forward arbitrary bytes to a vehicle.

This development image is separate from the released LISTEN, PUMP and USB SIM programs. No vehicle has been tested with this profile. The ROM load and restart are detached operations only.

## What another application sees

A serial client selects the port and exchanges ASCII commands. No VID, PID, USB product string or ELM version number is borrowed. The serial bridge remains the board's CH343. The profile uses **38400 baud, 8 data bits, no parity, one stop bit, no flow control** after the 115200 baud ROM load. [The ELM command and prompt convention](https://www.elmelectronics.com/wp-content/uploads/2016/07/ELM327DS.pdf#page=8) lets clients identify the interpreter before asking for any vehicle data.

| Profile | Exact reply to ATZ and ATI | Effect of 0100 |
| --- | --- | --- |
| S3 receiver or native RX test | `ELM327-compatible WRAITH-Link RX` | `UNABLE TO CONNECT`. Never transmits or returns a stored monitor frame. |
| Native test fixture only | `ELM327-compatible WRAITH-Link SIM` | A synthetic PID support mask, followed by a simulated RPM sample only when specifically requested. |
| Optional, detached third-party check | `ELM327-compatible WRAITH-Link RX VBAT-SIM` | Still `UNABLE TO CONNECT`. Only the local voltage precheck is simulated. |
| Optional native test with both fixtures | `ELM327-compatible WRAITH-Link SIM VBAT-SIM` | Synthetic vehicle replies plus simulated voltage. Never compiled for the board. |

The native SIM fixture is compiled into a PC test executable with `WL_TEST_PEER`. That flag is prohibited for ESP builds. Its fixed replies follow the existing [USB test fixtures](../../firmware/README.md). Only `0100` and `010C` have sample data. The older USB simulator still has its original command set and identity.

A real ELM chip version is never claimed. Clients that require a particular firmware banner, a voltage, a specific USB ID, Bluetooth, Wi-Fi, CAN or a successful vehicle query can refuse this device. An RX identity confirms the serial interpreter only. Identity text is self-reported.

## Wire contract

The application starts silently. Send one ASCII command followed by CR. Wait for `>` after each normal response. Optional LF after CR is ignored. Lowercase letters and spaces are accepted. CR alone does not repeat the last request. Malformed input or a line over 48 characters is discarded through CR. An ordinary command cut off by the one-second UART read timeout is also discarded through CR.

| Commands | Behavior |
| --- | --- |
| `ATZ`, `ATWS`, `ATI`, `AT@1`, `ATD` | Reset, warm reset, identity, device description, defaults. Defaults have echo and spaces on, LF and headers off. |
| `ATE0/1`, `ATL0/1`, `ATS0/1`, `ATH0/1` | Change echo, LF, spaces or header display. The prior echo setting applies to the command itself. |
| `ATM0`, `ATPC` | Volatile state only. Close the current protocol session. |
| `ATSP2`, `ATTP2` | Select VPW manually. A request to select an unsupported protocol disables requests until reset or a supported selection. |
| `ATSP0`, `ATSPA0`, `ATSP0A`, `ATTP0`, `ATSPA2`, `ATTPA2` | Automatic selection is limited to VPW. No active search. Protocol 0 is undetermined. A2 explicitly selects the only candidate. |
| `ATDP`, `ATDPN` | Protocol description or number. Manual VPW reports `2`. `A0` signals no automatic result. An explicit A2 selection or a validated SIM result in auto mode gives `A2`. |
| `ATMA` | Monitor after VPW has been selected. With echo off, no initial OK or prompt. A CR stops monitoring and returns `STOPPED\r>` with default line endings. |
| `0100`, `010C` | RX always replies `UNABLE TO CONNECT`. The SIM-only responses use three-byte headers and include CRC when headers are enabled. Optional final response count `1` is accepted. |
| `AT RV`, `ATRV` | The ordinary builds reply `?`. Only builds explicitly labeled VBAT-SIM reply `12.6V`. |
| Other commands | `?` including `ATIGN`, `ATCV`, `0142`, custom transmit headers, generic hex requests and CAN settings. |

### Monitor session

The monitor client checks **both** identity replies, then uses `ATM0`, `ATE0`, `ATL0`, `ATS1`, `ATH1`, `ATTP2` and checks `ATDPN` for `2`. Every setup command before the protocol check requires `OK`. `ATMA` enters the stream on the same handle. No OBD data request is needed. Frames end in CR. Expect 2–12 uppercase, space-separated hex bytes including the checksum. Preserve unknown headers. A quiet interval produces no text. End the stream with one CR and consume the complete stop reply before issuing any new command. A non-CR stop byte discards the remaining input through CR. `BUFFER FULL` followed by a prompt means output could not keep up.

The receiver skips corrupt or partial frames and abandons a frame if the polling gap exceeds 24 µs. It requires a preceding passive interval longer than 280 µs and an end interval longer than 239 µs. It does not handle in-frame responses. With headers off only recognized three-byte OBD headers are stripped and displayed. Use headers on for general monitoring. The released listener exposes additional counters and errors. This profile has no periodic heartbeat or loss accounting.

## Power and reset

USB powers the board. The application inhibits GPIO9, keeps GPIO5 and GPIO15 low, releases the startup ADC reference and reads GPIO10. It has no battery-sense wire. [SAE J1962 §5.5](https://law.resource.org/pub/us/cfr/ibr/005/sae.j1962.1995.pdf#page=8) distinguishes terminal 5 for signal reference from 16 for tool power. Leave terminal 16 unconnected. A voltage precheck can block a client before any OBD command.

The [detached loader](receiver.py) validates the image digest, S3 image header and RAM segments before opening a port. It requires a single selected CH343 and explicit confirmation, checks the chip via ROM, then checks ATZ and ATI on the loader handle. No serial access occurs by default. The loader releases the handle after identification. The next application must check identity again. A previous client may have left echo off for the first ATZ. ATI should echo after the reset. [DTR and RTS transitions](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html) can reset the board. A reset erases the running RAM profile. One detached Rev C on Windows passed close and reopen with pySerial and WRAITH's Rust monitor. This does not guarantee reopen behavior on another bridge or client.

### Third-party voltage precheck

When the client supports it, disable the optional precheck on a USB-powered adapter. For example, python-OBD supports `check_voltage=False`. Some programs require a numeric [AT RV reply](https://www.elmelectronics.com/wp-content/uploads/2016/07/ELM327DS.pdf#page=29). For these programs the optional **VBAT-SIM** image provides the fixed string `12.6V`. This is a made-up value. An application can display it as if measured, and can even indicate an OBD connection on an isolated desk. Never use that value for battery condition, ignition detection, a power interlock or a decision to write to a controller.

The separate builder target is `rx-vbat-sim`. The loader requires both its exact image and the `--simulate-voltage` option. The two images cannot be substituted for each other. The simulated image uses a distinct confirmation, a different reset banner and a description that names the simulated value. No AT command enables simulation on the ordinary profile. The simulated setting lasts through ATZ and disappears with the RAM image on reset. WRAITH accepts only the exact ordinary RX identity for monitoring.

On the same detached board, python-OBD 0.7.3 stopped at AT RV on ordinary RX, advanced to ATTP2 on VBAT-SIM and stopped at AT RV again after restoration. A host write guard blocked the first OBD request before it reached the serial port. The independent pipe tests let the app finish. It reported `OBD Connected` without a PCM when accepting the simulated voltage, and `Car Connected` only on the PC peer with simulated OBD answers.

After the detached check we added the [ELM automatic protocol spellings](https://www.elmelectronics.com/wp-content/uploads/2016/07/ELM327DS.pdf#page=26) `AT SP A0` and `AT SP 0A`. The current hashes include this change and were verified with clean builds and host tests. The USB run used the prior images. The banners, wiring and voltage response are unchanged.

[ELMduino 3.5.0](https://github.com/PowerBroker2/ELMduino/blob/6e8b4e17e852a949222355c5d84c344ebd907fa4/src/ELMduino.cpp#L48-L138) uses `AT SP A0` before its initial automatic `0100`. On a rejected command the library fell back to `AT SP 0` without asking for PID support. It now makes the query. Its fallback can still report `connected` after an unsuccessful query. With forced VPW it reports a connection immediately after protocol selection. Check the actual read status. A numeric zero returned with an error is not a reading.

## Offline checks

The first four commands use a C11 compiler. Use `zig cc` on Windows when appropriate. These checks use pipes or stubbed inputs only.

```sh
cc -std=c11 -Wall -Wextra -Werror -O2 tests/peer.c -o elm-rx
cc -std=c11 -Wall -Wextra -Werror -O2 -DWL_TEST_PEER tests/peer.c -o elm-sim
cc -std=c11 -Wall -Wextra -Werror -O2 tests/test_elm.c -o test-rx
cc -std=c11 -Wall -Wextra -Werror -O2 -DWL_TEST_PEER tests/test_elm.c -o test-sim
./test-rx
./test-sim
python -IB tests/test_loader.py
python -IB tests/check_device.py
python -IB tests/client_obd.py ./elm-rx ./elm-sim
```

The last test requires [python-OBD 0.7.3](https://pypi.org/project/obd/0.7.3/) in a separate test environment. It replaces only the serial endpoint with process pipes. Its [normal voltage check](https://github.com/brendan-w/python-OBD/blob/master/obd/elm327.py) stops at `AT RV`. With `check_voltage=False` and `fast=False`, python-OBD recognizes RX as an adapter only. Fast repeat is deliberately unsupported. The SIM build reaches synthetic discovery and 1,726 RPM for manual VPW and automatic selection. WRAITH reserves these identities for the dedicated receiver monitor and simulator safeguards.

For a clean offline build use the [pinned development builder](../build_experiments.py) in the ESP-IDF environment specified in the [Rev C build notes](../README.md#controller-builds). The second command uses the separate host environment with esptool 5.2.0 and pySerial 3.5.

```sh
python -IB ../build_experiments.py rx --output build
python -IB receiver.py --check-image build/link_elm.bin
```

The optional profile can be built and validated offline in the same two environments.

```sh
python -IB ../build_experiments.py rx-vbat-sim --output build
python -IB receiver.py --simulate-voltage --check-image build/link_rx_vbat_sim.bin
```

For the native battery checks, compile the two peer commands again with `-DWL_BENCH_VBAT=1` and distinct output names `elm-rx-vbat` and `elm-sim-vbat`. Append `--vbat-sim ./elm-rx-vbat ./elm-sim-vbat` to the client test command. The four profiles cover the voltage precheck independently of the presence of a synthetic ECU.

The optional [ELMduino check](tests/elmduino/replay.py) uses Zig 0.13.0 and the [upstream src directory](https://github.com/PowerBroker2/ELMduino/tree/6e8b4e17e852a949222355c5d84c344ebd907fa4/src) supplied locally. Run `python -IB tests/elmduino/replay.py PATH_TO_ELMDUINO_SRC`. It verifies both source files, compiles the unmodified client and gives it an in-memory Stream with a synthetic clock. It tests both automatic and forced VPW startup on all four native profiles. Only VBAT-SIM supplies an adapter voltage. None returns a module voltage for PID 42. Only the PC simulator answers PID 00 and RPM. These checks do not exercise a physical Arduino, UART timings or radio links.

These checks cannot establish that the vehicle produced traffic or that the input circuit safely receives every VPW waveform.
