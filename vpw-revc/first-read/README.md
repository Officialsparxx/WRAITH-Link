# WRAITH-Link · First read for the 1997 Riviera

This is a single-user development tool for one **Mode 01 PID 00** support request on ESP32-S3 Rev C. The released listener and the separate ELM RX builds remain passive. The electrical interface at the vehicle connector has not been qualified.

**One supervised vehicle response.** After an isolated test with only local echo, a separate RAM session sent one request on an operator-confirmed car. A positive response from source 10 hex arrived about 12.61 ms after the local echo ended. The sender remained idle for all 82 response changes. The correct CRC and 17 advertised PIDs were independently decoded from the pin changes. The query returned no sensor measurements. Original vehicle files stay private. The user explicitly accepted a one-time exception to the loaded waveform check for that session. The packaged gate remains unchanged.

## Scope of the result

The [ELM327 protocol example](https://www.elmelectronics.com/wp-content/uploads/2016/07/ELM327DS.pdf#page=28) uses the functional VPW header `68 6A F1` for this request. The S3 supplies all six bytes, including CRC `17`. There is no auxiliary wake message, special calibration session or continuing stream of PID polls. A functional request can be heard by other OBD modules. The positive filter is deliberately narrow. Only a separate `48 6B 10 41 00` plus four support bytes and a correct checksum qualifies. Source 10 is hexadecimal. A different source is retained as activity and may warrant review.

The returned bitmap describes supported PIDs 01 through 20 hexadecimal. It contains no measured engine values. A full local echo, silent line, adapter banner or voltage reply alone cannot establish PCM communication.

## Using the Windows kit

The [operator guide](START-HERE.txt) describes the three shortcuts. **Open desk result** reviews the actual detached record and **Check kit** verifies the build and evidence without opening a port. The optional **One read after electrical checks** path is an active, one-use program. The standard desktop application does not own the port during it.

The launcher starts in offline mode. It refuses redirected activation, requires an explicit physical check, verifies the image and selected CH343 before loading, and loads only with the vehicle plug disconnected. A bridge ID alone cannot establish which board is attached. The launcher cannot sense which leads are connected or validate a user's inspection. The RAM image accepts no free-form vehicle data and does not write flash. USB loss, a board reset or a closed console can interrupt the session. The final command can be accepted only once. If a result is missing, assume the request might already have gone out.

On normal exit the operator disconnects the vehicle with ignition off before releasing USB. Only then does the launcher open the checked desktop executable with `--review-pid00` and an absolute summary path. There is no direct handoff of a COM handle. For manual review the standalone HTML inside the WRAITH folder also works offline. The file viewer cannot command this device.

For the original recorded waveform use **Compare digital edges** and choose **Evidence/Rev-C-USB.fixture.log**. This shows observed SEND and LISTEN levels against elapsed time. A future summary in Logs takes its own matching .probe.log there. The launcher checks the original two desk files by SHA-256. User-selected files are reviewed for consistency and their origin remains unknown.

## Physical limits

Read the [Rev C circuit description](../README.md) and [fixture limitations](../pid00-fixture/README.md) in the source tree. The relevant path is DATA on cavity 2 against signal ground on 5, with a USB supply. [SAE J1962 §5.5](https://law.resource.org/pub/us/cfr/ibr/005/sae.j1962.1995.pdf#page=8) describes the terminal functions. No pin 16 supply is used. An open harness can leave a perfect local echo. Neither GPIO signal measures voltage at the external plug. No software check supplies automotive fault or transient protection.

A real independent check at the disconnected plug must establish wiring, levels, pulse timing and clean release under representative load before considering a vehicle connection. [SAE J1850 Tables 5 and 6](https://law.resource.org/pub/us/cfr/ibr/005/sae.j1850.2001.pdf#page=17) specify VPW limits. [NXP AN1731](https://www.nxp.com/docs/en/application-note/AN1731.pdf#page=5) describes active and passive levels and bit arbitration. The brief idle and echo vetoes are conservative. They cannot replace a protected transceiver or guarantee multi-node arbitration. The independent [scan-tool precautions](https://autel.us/wp-content/uploads/AutoLink-AL329_User-Manual_EN.pdf#page=2) and [connection sequence](https://autel.us/wp-content/uploads/AutoLink-AL329_User-Manual_EN.pdf#page=19) cover securing the vehicle and switching the ignition off for plug changes.

## Evidence and boundaries

The isolated run on January 2, 2027 recorded a correct request on both digital pins. It saw 25 active starts, 50 local echo transitions, 77 combined changes and zero later edges. Maximum observed interval differences were 2.075 µs on GPIO9 and 3.975 µs on GPIO10. The last observed GPIO10 falling edge was 4749.738 µs after the firmware's time origin. The monitor rounded down to 4749 µs in the summary. The isolated result is −7. There was no vehicle or responder present.

The three build roles are separate and pinned in [session.py](session.py).

| Role | Meaning |
| --- | --- |
| TIMER | Clocked peripheral exercised internally with no pad routing or pump clocking. A timing control only. |
| FIXTURE | One detached desk transaction with clocked pulses and an engineering trace. Never a vehicle launcher. |
| PROBE | Development first-read program. Distinct identity and start sequence. Same request, timing, echo and decode logic. One supervised field response. Only this firmware is in the first-read Windows launcher. |

The [source](firmware/main/first.c) takes a detached idle reading and checks a held-high inhibit and inactive pump. Active images require two session-specific confirmations with a second idle check between them. The new counter values associate a request with its current serial session. They do not authenticate equipment. After arming, the shared scheduler watches 500 ms of quiet and 60 ms of pump warmup, then starts at most 25 individually timed active intervals. Activity, lost echo, bad timing or failed release aborts further starts. It inhibits the sender before reporting or waiting for a reply. The electronic clock and gates must work for this to hold. The window ends 124744 µs from the start of the request. [SAE J1979 §4.1.2.3](https://law.resource.org/pub/us/cfr/ibr/005/sae.j1979.2002.pdf#page=6) describes response timing. No retries occur.

## File format

The two-line summary uses FIXTURE or PROBE v1 with a single matching tag. Timing and counter rules are shared with [records.py](../pid00-fixture/records.py). The same stem plus `.log` holds the additional digital observations. The actual field log may stop early on a cancellation or fault. Never manufacture a complete result from a partial session.

```text
PROBE READY 1 <tag> <detached_gpio10_mV>
PROBE CHECK 1 <tag> <challenge> <pre_arm_gpio10_mV>
PROBE RESULT 1 <tag> <code> <starts> <echo_edges> <last_echo_us> <rx_edges> <reply_start_us> <discarded> <bad_crc> <max_gap_us> <reply_or_dash>
PROBE TRACE 1 <tag> <ticks_per_us> <count> <dropped>
E <zero_based_index> <elapsed_ticks> <flags>
PROBE END 1 <tag> <pins_inhibited>
```

Flags use bit 0 for active-low SEND and bit 1 for high LISTEN. A sampled change in both counts as one combined row. Sampling resolution and polling gaps limit precision. The 768-row buffer never wraps. Bit 2 belongs only to the internal TIMER profile. A positive full trace requires the independently decoded request and matching reply on GPIO10. [The reviewer](trace_review.py) rejects missing final inhibit, swapped role, mismatched tag, corrupt timing or conflicting data. A file cannot prove its origin or authenticate a vehicle.

## Reproducible offline checks

The source kit uses the shared Rev C headers in the sibling pid00-fixture directory. The [build script](build_first.py) requires an activated ESP-IDF 5.5.3 environment. Use the pinned host dependencies from requirements-windows.lock for packaging, and a C11 compiler for tests. Set ZIG to the Zig executable to use Zig 0.13.0 on Windows.

```text
python -IB tests/check_first.py
python -IB tests/test_session.py
python -IB build_first.py timer --output build
python -IB build_first.py bench --output build
python -IB build_first.py probe --output build
python -IB trace_review.py FIXTURE PATH_TO_DESK_LOG
```

[The optional python-OBD comparison](tests/crosscheck.py) accepts full logs, validates the entire trace first and calls the 0.7.3 VPW decoder in memory. There is no adapter open or simulated voltage. It checks all 32 individual PID bits and three aggregate patterns. The ELM-style monitor, standalone timer and native ELMduino tests remain separate.

For a local Windows build, [package.py](package.py) takes `--viewer` pointing to the verified portable WRAITH folder, `--firmware` pointing to the pinned probe binary, `--evidence` pointing to the original detached .fixture.txt with its adjacent .log and `--output` pointing to a fresh directory. No bench firmware or artificial success file is loaded by this launcher.
