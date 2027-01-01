# Rev C passive listener

This tool captures existing J1850 VPW traffic on the Rev C ESP32-S3 prototype. The receiver runs in RAM. It holds GPIO5 and GPIO15 low and GPIO9 high, then observes GPIO10. It has no vehicle transmit routine. USB reset, unplugging the board or a power interruption ends this RAM session. The program already stored in flash can start again after reset.

**Experimental.** A quiet input, a working USB port and a self-echo pass do not prove electrical safety. A short can interfere with the bus even if the software never transmits. Keep this prototype out of driving, programming and active diagnostics.

## Windows laptop

1. From [Releases](https://github.com/Officialsparxx/WRAITH-Link/releases), get the **Windows x64** ZIP and `SHA256SUMS.txt`. The automatic GitHub source archive is for developers. Compare the output of `Get-FileHash -Algorithm SHA256 .\WRAITH-Link-RevC-0.1.1-windows-x64.zip` with the checksum. Extract the whole ZIP to a writable local directory. Keep the EXE and `_internal` together. The executable is unsigned.
2. Keep the vehicle disconnected. Close WRAITH and all other serial programs. Disconnect other CH343 devices. Connect the ESP's USB-to-UART port with a data cable. This build accepts VID/PID `1A86:55D3`. The native USB socket is for other applications.
3. **01 Check Laptop** verifies the pinned RAM image, checks log storage and lists compatible devices without opening a port. Exit 2 means no matching bridge. Check the cable, socket and [WCH driver](https://www.wch-ic.com/downloads/CH343SER_EXE.html).
4. **02 Desk Check** asks before resetting the ESP, loads the listener and checks three consecutive heartbeats for activity. Keep both leads off the vehicle and isolated throughout. A voltage warning still needs investigation even if all three heartbeats are quiet.

### Why the startup voltage and the meter may differ

From preview 0.1.1 the firmware releases the ESP32-S3 ADC channel after each startup sample. It shuts down the ADC before enabling digital listening. Older images could leave that analog path selected throughout the session. Use the updated image for idle checks. See [the measured behavior and driver fix](../README.md#adc-channel-release).

The voltage shown at startup was sampled on **GPIO10 while the ADC was active**. After the heartbeats, an independent DC voltmeter on **DATA relative to adapter GROUND** checks a different node with the ADC off. Keep USB uninterrupted and the car disconnected. Use accessible insulated contacts with a verified meter. A blank display, lost contact or an ESP reset gives an inconclusive result. Avoid bare solder joints. The software cannot read the terminal voltage with its ADC off.

## Before a vehicle connection

- Check the exact [hardware and bench requirements](../README.md). Finish the insulation, connector and strain relief. Confirm an isolated 100/100 self-test on the complete circuit. Keep the 1 kΩ desk load R12 off the vehicle. If J1 is removable, open it with all power disconnected after the bench test. A soldered D5-to-R9 joint leaves the transmitter physically attached.
- Check idle **DATA to adapter GROUND** with USB on, the pump off and no car. Use a meter on DC volts with leads in COM and V/Ω. Only use accessible test points. GPIO10 is a different electrical node. Investigate an elevated, unstable or unknown idle voltage before proceeding.
- The software warns above 150 mV at GPIO10 and stops above 800 mV. These are prototype limits. Between them it defaults to cancel. Only use `CHECKED` if you have independently established near-zero idle DATA and explained the GPIO offset. A user confirmation cannot establish electrical safety.
- Verify J1850 VPW support and the connector against the vehicle service information. Trace the **unpowered, detached** plug. Use a fully insulated, secured plug or fixed breakout. DATA goes to pin 2, signal ground to pin 5. Keep all other pins isolated, including battery pin 16. Do not use loose tips. See [connector orientation](../obd-plug-picture.png).

## Recording an observation

Park with the parking brake set. Keep the engine off, ignition off and the laptop on battery without a charger. Start **03 Start Listener** with the vehicle plug still out. It loads the listener, creates local logs and checks three fresh quiet heartbeats before printing **LISTENING**.

Only after those checks and the physical checks above, attach the verified connector with the key off. Turn the key to ON without starting the engine. After about 30 seconds turn it off again. Remove the vehicle plug, press Enter, then disconnect USB. On a breakout remove DATA before ground. Stop and detach the vehicle plug immediately if the vehicle behaves abnormally, a warning appears, USB drops or the program stops. Disconnect from the car before any restart.

## Interpreting the two files

Both are tab-separated and line-buffered under `logs/`. Preserve the matching pair privately. Vehicle traffic may identify a vehicle or its owner.

| File | Contents |
| --- | --- |
| `listen-*.txt` | ESP milliseconds, frame bytes in hex and decoder result. `good` means a CRC match. `crc`, `long` and `broken` are diagnostic observations. |
| `listen-*.health.tsv` | Start time, listener hash, startup GPIO10 millivolts and each device heartbeat. Reports edge count, samples high at 1 ms intervals, cumulative device drops and the session outcome. |

A missing final summary suggests an interrupted log. The last buffered data may be lost on an abrupt unplug. A rising drop count, malformed UART records or missed heartbeats lower confidence in the capture. Printed module names are tentative interpretations of the third byte of a conventional header. A good CRC alone does not identify the sender. A blank frame file with regular heartbeats may reflect a quiet bus, wrong wiring or missed pulses. Never use the bench transmitter to try to wake a vehicle.

## Source and protocol

Run `python listen.py --image` for a pure file check, `--check` to include storage and USB discovery, `--desk` for the isolated receiver or omit the option for the guided capture. The source shortcut uses PlatformIO's Python. `--build` rebuilds the RAM application using the [shared helper](../../wraith_link/build.py). Review any image difference before updating the SHA-256 constant. The host rejects any other binary before opening the serial port.

After loading, the host expects the following ASCII records at 115200 baud. There is no command channel after loading.

```text
LISTEN READY 1 <gpio10_mV>
LISTEN TICK <seconds> <edges> <high_ms> <dropped_total>
LISTEN MSG <milliseconds> <hex_without_spaces> <good|crc|long|broken>
```

A repeat READY, a backward heartbeat counter, a decrease in the drop counter, an interval above 900 high samples or more than five seconds without a valid heartbeat stops capture. Software can report a suspected fault only while it is still running. It cannot disconnect wiring.

## Building the Windows ZIP

From the repository root, use a clean x64 CPython 3.13 environment. The package was built using CPython 3.13.13. No ESP is needed.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-windows.lock
.\.venv\Scripts\python.exe scripts/package_listener.py
```

The script creates the ZIP and `SHA256SUMS.txt` in `dist/`. It validates the one included RAM image, packages notices and matching listener source, then checks the offline and cancel paths. Extract the ZIP separately and verify **01 Check Laptop** before relying on the package away from home.
