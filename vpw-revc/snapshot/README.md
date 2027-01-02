# Rev C · Mode 01 snapshot

One supervised RAM session can collect a **three-item check** or a **17-item snapshot** from an ESP32-S3 Rev C. Both plans are finite and stop on the first problem. The [operator kit](../diagnostics/README.md) starts offline. The existing [passive listener](../car-listen/README.md), [ELM-compatible RX](../elm-serial/README.md) and [single support query](../first-read/README.md) remain separate applications.

## What worked

In one operator-confirmed key-on, engine-off trial, all 17 advertised items returned a separate matching response with valid CRCs on the assembled adapter. The run took about 15 seconds including the per-request checks and logging. Every saved transmit trace and local echo decoded to the expected bytes. Original vehicle records remain private. This proves an exchange with this setup, without qualifying the hardware, verifying other cars or demonstrating sustained operation.

The prototype uses USB supply and a two-contact reference harness. Read the [hardware notes](../README.md) first. The operator accepted an explicit exception to the independent voltage check for that individual supervised experiment. The launcher still requires the physical checks. Rev C measures the local receiver digitally. The divider ADC can clip. Neither a previous response nor an echo verifies voltage, slew or transient safety at the loaded plug.

## The two plans

The short plan ends after row 3. The full plan contains the same three requests followed by 14 more. The fixed allowlist equals the observed 32-bit support mask. It never requests PID 00 again. The host selects a count. The image contains every request byte and CRC. No terminal command can supply arbitrary bus data.

| Slot | PID in hex | Item | Data bytes |
| ---: | :---: | --- | ---: |
| 1 | 0C | Engine speed | 2 |
| 2 | 05 | Coolant temperature | 1 |
| 3 | 11 | Throttle position | 1 |
| 4 | 0B | Manifold absolute pressure | 1 |
| 5 | 0F | Intake air temperature | 1 |
| 6 | 10 | Mass airflow | 2 |
| 7 | 04 | Calculated load | 1 |
| 8 | 0D | Vehicle speed | 1 |
| 9 | 0E | Timing advance | 1 |
| 10 | 06 | Short-term fuel trim, bank 1 | 1 |
| 11 | 07 | Long-term fuel trim, bank 1 | 1 |
| 12 | 03 | Fuel system status | 2 |
| 13 | 13 | Oxygen sensor locations | 1 |
| 14 | 14 | Oxygen sensor 1 and trim | 2 |
| 15 | 15 | Oxygen sensor 2 and trim | 2 |
| 16 | 1C | OBD standard | 1 |
| 17 | 01 | MIL command, stored count and monitor readiness | 4 |

The readings are sequential. PID 01 supplies a count. [Mode 03](../codes/README.md) is a separate operation. Neither reader clears anything. PID 13 uses the low bit for bank 1 sensor 1 and the next bit for bank 1 sensor 2 per [SAE J1979 Table B10](https://www.pgmfi.org/files/sae_obdii_j1979_200204.pdf#page=106). The second byte of PID 14 or 15 can be FF for unavailable trim. Unsupported and missing values remain separate from measured zeros.

## How a run stops

Each new slot requires a fresh host check and matching response to a short-lived challenge. The host must receive, decode and persist the preceding result before it can ask for another. Lost USB, a slow or failed save, nonzero reported RPM or vehicle speed, a busy line, a missed deadline, a bad echo, a different responder, a CRC error or a missing reply stops the sequence. Both host and device track one-use state. Each plan begins at slot 1. There is no resume, automatic recovery or retransmission. Motion checks cannot detect changes between measurements. The operator stays responsible for keeping the vehicle stationary.

The build stages the [original scheduler](../pid00-fixture/firmware/main/run.h), [RMT driver](../pid00-fixture/firmware/main/clocked.h) and [pin sampler](../first-read/firmware/main/trace.h) unchanged. Only inside the temporary build tree does [packet.h](firmware/main/packet.h) supply the scheduler's protocol dependency. The original probe remains pinned. GPIO9 uses active-low SEND, GPIO10 high means active LISTEN. The two pump outputs return low when the transmitter is inhibited. The application uses 500 ms of observed quiet, 60 ms warmup and hardware-ended pulses with an echo check for each interval. The firmware cannot guarantee physical protection against a failed device or an incorrect harness.

## Evidence files

The host journals each attempt in a new directory entry with a shared stem. The session text contains host times and prompts. The log contains the versioned serial responses. The TSV contains only individually checked records. The first valid record creates it. A failure before then can leave just a log and journal. Preserve all files. A three-item result can be a completed short plan or the beginning of a longer plan. The TSV alone cannot distinguish these cases.

```text
SNAP READY 1 tag startup_mV
SNAP PLAN 1 tag limit
SNAP CHECK 1 tag index pid challenge idle_mV
SNAP RESULT 1 tag index pid code starts echo_edges release_us later_edges start_us discarded bad_crc max_gap_us reply_hex_or_dash
SNAP TRACE 1 tag index ticks_per_us count dropped
E row tick flags
SNAP END 1 tag index inhibited
SNAP DONE 1 tag limit inhibited
```

One CHECK through END block per item. E rows start at zero for each trace. Bit 0 indicates active SEND. Bit 1 indicates active LISTEN. At most 768 combined changes are recorded per item. A STOP, an absent END or DONE, a partial result, a count mismatch or a failed inhibit check prevents a full-session claim. Every complete exchange needs 50 changes on SEND, 50 on the local echo, and an additional 58, 66 or 82 on LISTEN depending on payload length.

The [TSV contract](frames.py) uses ASCII, LF after every line, tab-separated fields and full contiguous uppercase hex including CRC. Decimal counters have no leading zeros. Each request has its own duration T, including the 200 µs start pulse. The integer release is in [T, T+22]. A separate source 10 positive reply must start at least 281 µs after release, and the complete response with 240 µs quiet must fit strictly before T+120000 µs. The trace reader checks the actual widths and both pad levels. The standalone table can check only the shortest possible duration. For timing see [SAE J1850 tables 5 and 6](https://law.resource.org/pub/us/cfr/ibr/005/sae.j1850.2001.pdf#page=17).

## Offline verification

Use Python 3.11 or newer and a C11 compiler. Set ZIG to the executable to use Zig 0.13.0 on Windows. Only the final command needs an activated ESP-IDF 5.5.3 environment. Supply a fresh output folder.

```text
python -IB tests/check_snapshot.py --samples build/synthetic
python -IB tests/test_recorder.py
python -IB snapshot_log.py build/synthetic/synthetic-native-measured-17.snapshot.log
python -IB build_snapshot.py --output build
```

The word measured in the synthetic test name denotes approximate pulse durations used in a stub. Every sample produced by these tests is artificial. The native code replaces the registers and UART at compile time. Tests cover role and plan selection, response alignment, truncation, mismatched input, stop behavior, interrupted logging and the final host disconnect order. No port is used.
