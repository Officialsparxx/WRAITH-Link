# Rev C isolated bench test

**This program drives the data line. Keep the vehicle completely disconnected throughout.** It runs in ESP32-S3 RAM. A reboot can start whatever is stored in flash. Use [the separate listener](../car-listen/README.md) for passive observations.

## Before powering the assembly

1. Check the [wiring table](../simulation/wiring.csv) and actual parts. Install R13 (2.2 kΩ) between SEND and 3V3. R13 limits GPIO9 voltage on a restart while the pump is charged. Repair a loose joint before proceeding, even if an early bench mode would run.
2. Until the boost output has been set, keep the connection through R7 to Q2 open and insulated. The unadjusted output can be much higher than 9.5 V. No temporary setup jumper may remain installed during this test.
3. Secure the adapter and keep both vehicle leads away from metal and each other. Use a DC voltmeter with black in COM on adapter ground and red in V/Ω. Use an appropriate range above 28 V. Unplug USB and confirm zero volts before touching or changing the wiring.

## Running a check

Close any serial tools and connect the CH343 UART socket to USB. The Windows shortcut uses PlatformIO's Python. Alternatively, install the [host dependencies](../../README.md#offline-checks) and run `python pump_test.py`. The tool loads a RAM program and checks the joints.

| Option | What happens |
| --- | --- |
| 1 | Check Q3 with the pump off. The meter at Q3's drain, where it meets R8, should go from near 0 V to about 3 V. |
| 2 | Exercise Q1 and adjust the isolated boost board. VIN+ should rise to about 3.3 V. Set VOUT+ near 9.5 V. Press Enter to stop. |
| 3 | With R7 joined to Q2, R13 installed, the D5 band linked to DATA and GPIO10 connected, send pulses and 100 loopback messages. The follow-up high-level meter hold is optional. Type **Q** to skip it. |
| Q | Quit the menu. Remove USB power before any wiring changes. |

Stop on a wiring warning. If the blue wire has been disconnected, the program may skip receiver checks. A skipped check cannot validate a complete circuit. The isolated self-test checks the path with the pump off, watches for activity, starts the pump, tests 20 pulses and compares the received frames. It is possible to pass self-echo on an otherwise marginal circuit.

After a pass, the optional meter hold actively drives the isolated output for up to 30 seconds. It checks the D5/R9 high level. The project's unloaded estimate is 7.3–8.3 V. This is a separate test from idle voltage, and a meter cannot measure short transients or prove compliance. Never enable the hold on a vehicle. The firmware includes a host heartbeat timeout and a ten-minute pump timeout. Do not rely on those protections to contain a wiring or hardware fault.

## Isolated load comparison

The [offline calculator](contact_check.py) compares saved `CHECK ground ok` readings. It uses the weak GPIO10 pull-up in the joint check with the pump off. It never opens a port. The ordinary self-echo path loops back at D5/R9 and can work even if the external lead is open.

The model assumes a detached harness and one isolated 1 kΩ resistor, with no other load, power supply, second board or USB return at the far end. Any fixture changes require power removed and the vehicle completely disconnected. A resistor across a connector attached to the vehicle is outside this check.

| Group | Meaning of the saved readings |
| --- | --- |
| Open | No external load on the assembled board and harness |
| Local | The resistor loads the board DATA junction to its ground, providing a control |
| Plug | The same resistor loads the two numbered mating contacts at the far end, including both leads |
| Reopen | Original unloaded state, to check for drift or a persistent short |

For example, these synthetic readings exercise the comparison offline.

```sh
python contact_check.py --open-mv 660 661 660 --local-mv 427 428 427 --plug-mv 427 427 428 --reopen-mv 661 660 660
```

With only an open group the tool prints an estimate. It uses R9 + R10 = 14.7 kΩ, R14 + R11 = 10.68 kΩ and the measured open reading to estimate the effective pull-up. ADC error, leakage and the actual supply can shift that estimate. The local control matters more than agreement with the model.

An unloaded result at the plug despite a distinct local change is consistent with an interrupted loop, an incorrect contact or a fixture problem. Matching the local result shows a load change through the selected pair. A resistor is symmetrical, so swapped leads can give the same result. Small series resistances can also be hidden. This comparison cannot prove pin polarity, signal amplitude, VPW decoding or a vehicle response.

## Diagnostics and development

- `python pump_test.py --joints` loads RAM and checks the joints with the pump off. It still changes pin modes and requires an isolated desk.
- `python pump_test.py --image` inspects the local file without connecting to a board.
- `python pump_test.py --build` rebuilds the RAM image. See [controller builds](../README.md#controller-builds).
- `tests/test_window.py` exercises the host with a simulated ESP. `tests/test_firmware.py` runs the C code against a software circuit. `tests/test_limits.py` compares its thresholds to the ngspice model.
