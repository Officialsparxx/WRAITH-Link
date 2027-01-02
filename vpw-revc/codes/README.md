# Rev C · Read a stored-code fragment

This is a **single Mode 03** J1850 VPW reader for an ESP32-S3. It is separate from the [17-item snapshot](../snapshot/README.md). The snapshot's PID 01 reports a count and its PID 03 reports fuel system status. Neither gives the actual code. A diagnostic service 03 request is independent of both PIDs.

**Offline tested.** No vehicle result is included. Use the [operator kit](../diagnostics/README.md) for rehearsal. The image cannot clear codes, change settings, write flash, request arbitrary services, repeat a transaction or accept a PID from the host. It still drives the wire. Read [Rev C electrical limitations](../README.md) before considering any use with hardware.

## Exactly one question

The [ELM327 reference](https://www.elmelectronics.com/wp-content/uploads/2020/05/ELM327DSL.pdf#page=36) distinguishes the status count from requesting the actual stored codes. The physical frame is fixed at `68 6A F1 03 CD` including CRC. The S3 checks the payload, CRC, nominal 4,104 µs width and idle state. The same pin sampler, RMT pulse driver, quiet interval, warmup, timing limits and inhibit checks as the [first-read application](../first-read/README.md) apply. There are at most 21 individual active pulses. The image is single-use and the recorder never retries.

Only the first response frame is examined. Expected header and positive service are `48 6B 10 43`, followed by three two-byte slots and a CRC. The reader rejects the wrong source or service, incorrect length, a negative response, bad CRC, a repeated code and a nonzero value after zero padding. There is no CAN count byte. Code classes are P, C, B and U. A zero pair is padding. Every nonzero pair takes its code class from the two high bits and displays the remaining 14 bits in four hex digits.

**A saved fragment cannot establish completeness.** There may be additional codes in later frames or other controllers. No older MIL or count record verifies a new list. A row with all zero slots means only that this positive fragment contained no codes. A timeout is a separate failed attempt. Pending, permanent and manufacturer-specific diagnostics are outside this experiment. A code reports what the controller recorded, without identifying a failed part on its own.

## Records

The local `.codes.log` contains CODES READY, CHECK, RESULT, TRACE, indexed E records and END. Version 1 uses the first-read fields under a distinct role. The serial selector and challenge differ from both PROBE and SNAP. Release is 4104 to 4126 µs. Reply start is at least 281 µs later. The 90 recorded response changes must decode independently, with the last edge plus 240 µs strictly before 124104 µs. The request and echo require 42 changes each. Maximum polling gap is 24 µs. Require an inhibited final state and zero discarded or lost transitions.

The `.codes.tsv` contains exactly two lines of LF-terminated ASCII. Use the [parser](code_log.py) for exact validation. Row 1 is the only row. TX and RX fields include CRC and are uppercase hex without spaces. A different .session.txt file records operator acknowledgments and closure. A file by itself does not identify the physical source or report actual plug voltage.

```text
index    tx_hex    rx_hex    echo_release_us    reply_start_us    max_poll_gap_us
```

The separators above represent tabs. Keep the original files private. Imported evidence is checked without access to a device.

## Reproduce offline

Use the same Python, C11 compiler and ESP-IDF setup as the snapshot project. The optional build requires ESP-IDF 5.5.3. No step below opens a port.

```text
python -IB tests/check_codes.py --samples build/synthetic
python -IB code_log.py build/synthetic/synthetic-native-two.codes.log
python -IB build_codes.py --output build
```

All reported codes in the examples are **synthetic**. The native suite exercises real controller logic with mocked GPIO, UART and clock functions. It checks malformed traffic, cancellation, disconnection, wrong role, clock and idle faults, the 65,536 two-byte values and no second use. This cannot establish physical compatibility.
