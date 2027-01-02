# Rev C ADC and one-request experiments

Three independent ESP32-S3 RAM programs for examining different parts of the single-wire interface. **Keep all three off the vehicle.** The active programs are for isolated, instrumented fixtures only. There is no persistent installation, ELM interpreter, generic frame entry or automatic retry. The [released listener](../car-listen/README.md) is unchanged.

The [first-read project](../first-read/README.md) shares these timing headers. Its separate traced bench image recorded one isolated request on both local pins. That result does not establish voltage or continuity at the plug.

| Image | Standalone host | What the evidence can show |
| --- | --- | --- |
| `fixture_scope.bin` | [scope.py](scope.py) | Input only. Records the first qualifying local analog event or reports a bounded wait. No timer, pump or application command. |
| `fixture_pulse.bin` | [pulse.py](pulse.py) | Active. One 200 µs stimulus and a local ADC recording of its shape and release. No diagnostic request. |
| `fixture_pid00.bin` | [fixture.py](fixture.py) | Active. At most one fixed VPW Mode 01 PID 00 request with digital echo and limited reply classification. |

All three hosts default to help. File review and image validation never enumerate ports. The separate detached option requires an interactive terminal, exact image digest, ESP32-S3 RAM-only validation, a single specified CH343 bridge, confirmation and a new identity check of the port list. The bridge identifier alone cannot identify the installed circuit. The software cannot detect a connected vehicle or certify an insulated test fixture. The active profiles require verified wiring, input protection, supply, R13, boost and load. Local ADC values cannot replace those checks.

## What the ADC sees

[GPIO10 is ADC1 channel 9](firmware/main/sampler.h). It is on the **board side** of R9 and R10. The nominal divider places 42.08% of DATA at the input. At 3.3 V the ESP32-S3 guarantees digital high at 2.475 V. A 4.25 V VPW level maps to about 1.79 V here. The digital input might switch there. It has no obligation to do so. See [Espressif's input and ADC tables](https://documentation.espressif.com/esp32_s3_datasheet_en.pdf#page=65) and [SAE J1850 Tables 5 and 6](https://law.resource.org/pub/us/cfr/ibr/005/sae.j1850.2001.pdf#page=17).

The ADC programs free the boot-time entropy source, request calibrated 12-bit conversions at 12 dB attenuation, check channel and unit metadata and reject acquisition errors. The [continuous ADC driver](https://docs.espressif.com/projects/esp-idf/en/v5.5.3/esp32s3/api-reference/peripherals/adc_continuous.html) uses 64-result blocks at 78,125 samples/s. One nominal sample is 12.8 µs. A nominal 64 or 128 µs symbol spans five or ten samples. A 200 µs start spans about 15–16. A raw maximum of 4095 or an indication at or above 2900 mV is flagged. Even a normal VPW signal can exceed that local calibrated range. The datasheet conditions for DC accuracy do not characterize this circuit's fast waveform or loading. A normal-looking record cannot rule out clipping between samples, slow edges, overvoltage or loss at the connector.

- **SCOPE v1** discards two initial DMA blocks. After 128 samples of history, two consecutive samples at or above the calibrated 800 mV trigger retain a 2,048-point window. The trigger pair starts at index 128. Earlier high samples can be present if input was already active. Without a trigger in 2,343,750 samples, the file contains a timeout summary and peak. A timeout can include short excursions. A low reading cannot distinguish a quiet source from an open wire.
- **Offline candidate decoding** uses a 1.62 V comparison on the original readings with no repair or smoothing. It requires a 23-sample idle interval, a 14–17 sample start, 4–6 or 9–11 samples per data symbol and 20 passive samples at the end. These narrow ranges reserve one nominal sampling interval for quantization at each width. Only a complete 2–12 byte record with a matching J1850 CRC is shown as a candidate. Other valid signals can be missed. Source, direction and timing at the plug are unknown.
- **PULSE v1** verifies idle and sampling cadence, watches through about 60 ms of pump warmup, starts one hardware pulse and inhibits output before reporting. Its 384 points are one pre-trigger block and five following blocks. A later excursion, weak or absent pulse, unexpected timing, multiple crossings and overrange have distinct indications. The local shape comparison is intentionally coarse.

Files are ASCII, one session per file, with LF or CRLF records. SCOPE writes READY followed by WINDOW, 2048 indexed S rows and END, or READY, QUIET and END. PULSE writes READY, BEGIN, 384 indexed S rows and END. Each row reports index, 12-bit ADC code and local millivolts. A session tag correlates records within that file. STOP or a partial transcript is not a successful capture.

## Fixed PID 00 transaction

Most scanners establish a protocol and then send a request. For standard 1× VPW there is no ISO five-baud exchange. The host-facing UART here is 115200 baud. Bus symbols run at nominal 10.4 kbit/s. [SAE J1979](https://law.resource.org/pub/us/cfr/ibr/005/sae.j1979.2002.pdf#page=13) describes the functional request and separate response. This experiment checks support for PIDs 01–20 hex. It does not request, erase or change trouble codes.

| Item | Rule |
| --- | --- |
| Request | Exactly `68 6A F1 01 00 17`, including CRC 17. 49 intervals, 25 active, 50 transitions, 4,744 µs nominal. |
| Before output | Inhibit GPIO9, both pump pins low, check ADC rest and release the pad, exercise the timer internally, require the matching arm, then veto observed activity over 500 ms idle and 60 ms pump warmup. No pull tests or preliminary SEND exercise on the line. |
| Timing | [ESP32-S3 RMT](https://docs.espressif.com/projects/esp-idf/en/v5.5.3/esp32s3/api-reference/peripherals/rmt.html) schedules one 64, 128 or 200 µs active-low segment with idle high, no loop and an end marker. Each later segment needs a new decision. The digital echo is checked as it happens. A conflict or missed deadline stops the sequence. |
| After release | Force GPIO9 to its high latch and both pump pins low. Look only for a separate response. The receive deadline is 124,744 µs from the start of the query, about 120 ms after release. |
| Positive match | Exact ten bytes `48 6B 10 41 00` + four mask bytes + valid CRC. At least 281 µs from release to response start and 240 µs final quiet. The source filter is deliberately limited to 10 hex. |

The RMT guard assumes a working peripheral and clock. It cannot protect against wiring faults, analog failure or a clock failure. The polling and abort logic do not implement a general multi-master transceiver. The short window can miss later replies from other modules. See [SAE J1979 response timing](https://law.resource.org/pub/us/cfr/ibr/005/sae.j1979.2002.pdf#page=6). Silence or a nonmatch cannot prove a dead PCM.

### FIXTURE v1 output

```text
FIXTURE READY 1 <tag> <startup_gpio10_mV>
FIXTURE RESULT 1 <tag> <code> <pulse_count> <echo_edges> <last_echo_us> <rx_edges> <start_us> <discarded> <bad_crc> <max_poll_gap_us> <reply_hex_or_dash>
```

Times are from the start of the query. The [file validator](records.py) checks the tag, counts, observed separation, time budget, source, service, PID and CRC. Only code 2 carries data. The other codes report bus activity (−1), missing echo (−2), conflict or failed release (−3), echo width (−4), deadline (−5), timer or SEND (−6), local echo only (−7), other activity (−8), checksum error (−9), incomplete response (−10), integrity (−11) or held-high input (−12). This is an engineering summary, not a raw waveform. A local echo only establishes the loop through D5/R9. A resistor alone cannot respond to a request.

## Offline verification

Run from this directory with Python 3.11 or newer. The native checks use a C11 compiler. They accept a path to Zig in `ZIG`, or a compiler in `CC`. For the two direct compiler commands below use your local C11 command, for example `zig cc`. The optional circuit checks need NumPy and ngspice. Set `NGSPICE` to the console executable if it is outside PATH.

```sh
python -IB -m unittest discover -s tests -p "test_*.py"
python -IB fixture.py --review tests/synthetic/match-281.fixture.txt
python -IB tests/check_pulse.py
python -IB tests/check_scope.py --analog
cc -std=c11 -Wall -Wextra -Werror -O2 tests/sequence.c -o sequence
cc -std=c11 -Wall -Wextra -Werror -O2 tests/trace.c -o trace
./sequence
python -IB tests/analog.py ./trace --cold --fine
python -IB tests/freeze.py
```

The circuit harness schedules a synthetic peer whether or not a PCM would have recognized the request. It checks the load-side signal separately. The waveform is prescribed through the entire transaction. If the firmware rejects it early, only the prefix through that rejection is relevant. A positive synthetic reply cannot qualify the sender. The timing harness and stubbed ADC checks use artificial clocks and inputs.

The [build helper](../build_experiments.py) takes one of `scope`, `pulse` or `pid00` in an activated [ESP-IDF 5.5.3 build environment](../README.md#controller-builds). For example, the following builds and verifies the passive input image. Use the host environment with esptool 5.2.0 and pySerial 3.5 for the second command.

```sh
python -IB ../build_experiments.py scope --output build
python -IB scope.py --check-image build/fixture_scope.bin
```

These commands do not open a port. Firmware source, an image hash, and a PC replay do not establish real ESP timing, connector polarity, contact quality, response amplitude or safe operation on a vehicle.
