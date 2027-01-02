# Rev C · J1850 VPW

A USB-powered ESP32-S3 prototype with a resistor-divider receiver and a separately controlled transmitter. One assembled unit heard all 100 messages it sent to itself on an isolated desk. The [false 0.6 V at rest](#false-06-v-at-rest) in early tests came from the programs and is fixed. A later, supervised Mode 01 support query received a distinct valid response on the operator-confirmed vehicle. **The circuit remains experimental.** A loaded plug waveform, protective interface and reliable repeated operation have not been demonstrated. No ECU programming or recovery procedure has been validated.

## Hardware references

| File | Purpose |
| --- | --- |
| [Interactive guide](picture-guide.html) | Download and open locally. Select components and solder joints or follow the assembly sequence. |
| [Full wiring](wiring-picture.png) and [net list](simulation/wiring.csv) | Check values, bands, polarities and connections. The drawing shows an optional desk load and a removable transmitter link. |
| [Transistor orientation](transistor-soldering.png) | Compare the package and actual part datasheet before soldering. |
| [Idle DATA meter connections](idle-meter.svg) | Follow the two external leads with the vehicle disconnected. Use the 0.1.2 or newer listener with the pump off. |
| [Initial meter setup](meter-check.png) | Isolated initial power setup only. Never leave the temporary jumper installed. |
| [Desk and fixed wiring](desk-and-car.png) and [plug orientation](obd-plug-picture.png) | Compare connector faces and identify the two intended contacts on a confirmed VPW interface. |
| [Printable OBD-II wire flags](wire-flags/README.md) | Label both ends of each lead. Use the [4 × 6 in sheet](wire-flags/OBD-II-wire-flags-4x6.pdf), separate 3 × 2 in sheets or plain paper and tape. |
| [Bench test](pump-test/README.md) | Active, isolated self-test only. Leave every vehicle lead disconnected. |
| [Passive listener](car-listen/README.md) | Separate receiver firmware and host, plus the Windows package instructions. |
| [Optional ELM-compatible receiver](elm-serial/README.md) | Separate input-only serial firmware. Provides identification and VPW monitoring. No ECU requests. A distinct VBAT-SIM lab option supplies a fictional voltage to third-party clients. |
| [ADC and PID 00 experiments](pid00-fixture/README.md) | Passive ADC window, isolated one-pulse screen and isolated one-request timing fixture. These are separate development images. |
| [Riviera first read](first-read/README.md) | One fixed support query. Detached echo and separate field response recorded in different sessions. |
| [Mode 01 snapshot](snapshot/README.md) | Separate experimental RAM profile, bounded to three or seventeen items. Offline rehearsal and digital trace validation. |

### Signals and operating states

Rev C runs from USB. The board generates its own transmit supply. [SAE J1962 (1995), §§5.3 and 5.5](https://law.resource.org/pub/us/cfr/ibr/005/sae.j1962.1995.pdf#page=8) assigns the VPW connection to terminal 2, the communications reference to 5 and battery positive to 16. Terminal 4 provides an optional chassis ground for the tool. This two-lead design does not use 4 or 16. Keep 12 V away from the ESP and DATA. [NXP AN1731, page 5](https://www.nxp.com/docs/en/application-note/AN1731.pdf#page=5) gives the passive and active VPW levels. A client that requires a battery reading can stop before it requests vehicle data.

| Connection | Function |
| --- | --- |
| 3V3 and GND | Board supply and reference. No battery supply from the diagnostic port. This design shares ground and has no galvanic isolation. |
| GPIO5, GPIO15 | Complementary bench pump drive. Both held low by the passive listener. These are ESP pin names, separate from vehicle pin numbers. |
| GPIO9 (SEND) | High inhibits the sender via Q3. R13 is 2.2 kΩ to 3V3 to limit the reset voltage. |
| GPIO10 (LISTEN) | From DATA through R9 (10 kΩ) and R10 (4.7 kΩ). The path to ground is R14 (680 Ω, blue-gray-brown) then R11 (10 kΩ). |
| D5 band and R9 | D5 is a 1N4148. Its cathode connects to the DATA side of R9 through J1. A direct solder joint is equivalent to a closed J1. |
| J1 and R12 | J1 disconnects the transmitter for isolation. It is never a per-message mode switch. R12 is a removable 1 kΩ dummy load for the bench. Remove R12 for the vehicle. |
| U1 and R7 | HW-045 / MT3608 boost module, nominally 9.5 V during the active test. R7 is **68 Ω** in the path from VOUT+ to Q2. Keep the output isolated until adjusted. Removing R7 interrupts this supply path but leaves the receiver attached. |

Start with USB removed. Check insulation and strain relief. Check for shorts and trace any connector with **all power off**, disconnected from the electronics and car. Confirm zero volts before resistance or continuity checks. With power on, use DC volts, black in COM on circuit ground and red in V/Ω on the test point. Do not disturb bare wiring or change meter mode on a powered circuit.

**Before considering a passive connection**, verify the final isolated assembly, including an idle DATA measurement with the pump off. Explain any bias before using a vehicle as a load. Use a verified, insulated, keyed plug or secured breakout. For the intended VPW interface, only vehicle pin 2 (DATA) and pin 5 (signal ground) are used. Insulate every unused lead, especially pin 16. Check the exact vehicle service information. The connector shape alone does not identify the network.

## Interpreting bench readings

With only DATA driving the nominal divider, GPIO10 is approximately `DATA × 10.68 / (14.70 + 10.68)`. For example, 7.0 V at DATA corresponds to 2.95 V at the pin. This calculation assumes negligible pin current, correct resistor values, a common reference and no parallel paths. An ADC reading made while the controller is changing pin modes cannot substitute for a meter at the DATA terminal.

The desk program uses a 150 mV GPIO10 target and an 800 mV upper bound for the **no-pull** joint reading. The separate `CHECK ground` measurement enables the internal pull-up and accepts 150–1500 mV. It checks the local path through R14 and R11. It cannot establish continuity to the vehicle connector. The [isolated load comparison](pump-test/README.md#isolated-load-comparison) explains how a known resistor changes that reading. The sending-path check measures a **change** of at least 60 mV with the pump off. These are program thresholds, independent of bus specifications. A successful loopback can mask bias, marginal timing or excessive pin voltage.

### False 0.6 V at rest

Early versions of both Rev C programs read about 0.6 V on GPIO10 with nothing connected, and a meter showed 0.53 to 0.6 V where R9 meets D5. The circuit was fine. The ESP32-S3 was feeding the pin itself, for two reasons:

- **The chip's 1.1 V reference stayed connected to the ADC input.** ESP-IDF connects it at startup to make random numbers, and [requires it to be disconnected before the ADC is used](https://docs.espressif.com/projects/esp-idf/en/v5.5.3/esp32s3/api-reference/system/random.html). Booting from flash does that. A program loaded into RAM skips the step, so both programs now do it themselves.
- **The pin stayed connected to the ADC after a reading.** ESP-IDF 5.5.3 left the channel selected, so the voltage stayed on the wire. Both programs now release the pin after every reading, as in [Espressif's fix](https://github.com/espressif/esp-idf/commit/3df70237a145ca2280cbfa3c78217c8935e3fcb1), and the listener turns the ADC off before it listens.

Measured on the assembled prototype on January 1, 2027, on USB power with no vehicle connected:

| Reading | Reference connected | Reference disconnected |
| --- | --- | --- |
| GPIO10, no pull | 609 mV | 0 mV |
| GPIO10, internal pull-down | 509 mV | 0 mV |
| GPIO10, internal pull-up | 930 mV | 762 mV |
| GPIO4 (not wired), no pull | 1070 mV | 41 mV |
| GPIO4 (not wired), internal pull-up | 2173 mV | 3098 mV |
| Sending-path change in the self-test | 66 mV | 322 mV |

The self-test heard 100 of 100 messages both times. Reception was affected too. In the model, a 6.25 V signal gives 1.95 V at GPIO10 while the pin stays connected to the reference, and 2.62 V with both fixes. At a 3.3 V supply the chip guarantees a high level from 2.475 V.

### Receiver margin

The ideal GPIO10 voltage is DATA × (R14 + R11) / (R9 + R10 + R14 + R11). At the [low end of an active VPW pulse](https://www.nxp.com/docs/en/application-note/AN1731.pdf#page=5), 6.25 V, the resulting margins above the [ESP32-S3 guaranteed high level](https://documentation.espressif.com/esp32_s3_datasheet_en.pdf#page=65) are small.

| Divider assumption | GPIO10 | Margin at 3.3 V supply | Margin at 3.4 V supply |
| --- | ---: | ---: | ---: |
| Nominal | 2.630 V | +155 mV | +80 mV |
| Top two resistors +1%, bottom two −1% | 2.600 V | +125 mV | +50 mV |
| Top two resistors +5%, bottom two −5% | 2.479 V | +4 mV | −71 mV |

These are ideal steady levels before wiring loss, ground offset or leakage. A negative margin means reliable recognition is no longer guaranteed. The actual switching point may be lower. The opposite corner also matters. With the top pair −5%, bottom pair +5% and 8 V at DATA, the ideal pin voltage is 3.563 V, above the specified VDD + 0.3 V input range for a 3.2 V supply. Raising the divider ratio alone can worsen that case. Neither corner establishes the values on an assembled unit.

### What the model shows

The [ngspice model](simulation/sim.py) uses an averaged converter and simplified transistors, protection diodes and wiring. In a reference run of [the fault sweep](simulation/break_every_part.py), 75 single-component faults and the healthy circuit were evaluated in 11 states, for 836 cases.

- All 75 faults preserved timing at the modeled bus node with the adapter in passive mode. At GPIO10, an open R9, open R10 or shorted R11 gave zero transitions at all four modeled switching thresholds. A shorted or reversed D5 lost the frame at two thresholds. An unpowered receiver has no digital result.
- [External lead cases](simulation/receiver_cases.py) put the source and network load on the far side of the DATA lead. An open lead preserved local echo but hid a valid external frame. The PC build of the listener logged the same quiet heartbeat with the lead open and with an idle source. A deliberately bad reply CRC still produced edges. These are synthetic signals with a shared ground reference. They make no assumption about when a vehicle transmits.
- A shorted R9 gave about 3.94 V peak at GPIO10. An open R14 or R11 gave about 3.93 V. At a 3.3 V supply, those values exceed the specified high-level input range in [Espressif’s ESP32-S3 datasheet, table 5-4](https://documentation.espressif.com/esp32_s3_datasheet_en.pdf#page=65).
- The same model showed the bus high level falling from 6.56 V to 5.11 V with a shorted D5. A 36-case receiver sweep had as little as 12 mV of high-level margin at nominal supply. A model result is conditional on its assumptions.
- The active 180-case component sweep produced 6.29–8.05 V, slightly exceeding the project's 8.00 V upper target. There is no claim of VPW compliance. Tests omit ESD, automotive surges, connector mishaps, simultaneous failures and the actual vehicle network.

See [NXP’s MC33390 datasheet](https://www.nxp.com/docs/en/data-sheet/MC33390.pdf) for an example of a purpose-built bus transceiver with short-circuit protection. It is a reference for comparison only. Its protections cannot be assumed for this circuit or a specific vehicle.

## Reproducing the checks

From this directory, with Python 3.11 or later, NumPy and ngspice installed, set `NGSPICE` to the absolute path of the console executable if it is outside PATH. The two Windows C harnesses default to MSVC x64 build tools. For the listener harness, setting `ZIG` to the Zig executable selects `zig cc` instead.

```sh
python pump-test/tests/test_firmware.py
python pump-test/tests/test_limits.py
python pump-test/tests/test_contact_check.py
python car-listen/tests/test_listen.py
python simulation/run_all.py
```

The model runner uses a temporary directory and checks its generated wiring against the committed CSV. No connection to a board is required. For the diagram, install Node.js, Chrome and `playwright-core`. From `source/` run the following.

```sh
node build.cjs
node pictures.cjs
python check_picture.py ../picture-guide.html ../simulation/wiring.csv --self-test
```

The checker tests the drawing against the wiring table and injects deliberate mistakes. It cannot inspect a physical build.

### Controller builds

The listener and pump programs target ESP-IDF 5.5.3 on ESP32-S3, UART0, 115200 baud and a pure RAM application. The [Windows build helper](../wraith_link/build.py) assumes PlatformIO's installed ESP-IDF framework, Python environment, CMake, Ninja and Xtensa toolchains. Use `python car-listen/listen.py --build` or `python pump-test/pump_test.py --build` in the environment with esptool 5.2.0 and pySerial 3.5. Both write a local image without contacting hardware. Review any changed binary before use.

The [development build helper](build_experiments.py) builds one independent experiment at a time with the Python executable from an activated ESP-IDF 5.5.3 environment, CMake and Ninja. It checks the configuration and SHA-256 against that profile's launcher before it writes a new image. The reference builds used Xtensa esp-14.2.0_20251107, CMake 3.30.2 and Ninja 1.12.1. The RX profile switches to 38400 baud after startup. None of the development profiles replaces the released listener or pump image.

[Espressif documents the RAM loader](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/esptool/advanced-commands.html#load-a-binary-to-ram-load-ram). Both tools reset the ESP before loading. Never attach a vehicle while loading, restarting or changing firmware.
