# Contributing to WRAITH-Link

Start with a schematic, a test case, an offline capture made from synthetic data or a reproducible bug. Please keep issue reports free of real captures, vehicle identifiers, registration details, account names and local paths. Remove photo metadata and check the background before sharing any hardware photos.

## Where a change belongs

| Change | Home |
| --- | --- |
| Board wiring, pin states, line interface, firmware, bench fixtures, capture protocol | WRAITH-Link, in the relevant adapter directory |
| Serial selection and image validation common to multiple targets | WRAITH-Link shared helpers, in `wraith_link/` |
| Desktop interface, diagnostics, calibration data structures and tuning workflows | [WRAITH](https://github.com/Officialsparxx/WRAITH) |

Give a new adapter its own directory and README. Document its board, power source, connector orientation, signal levels, reset state and failure modes. Distinguish simulation, isolated desk measurements and vehicle observations. Describe which operations the firmware can perform, how the host recognizes that protocol version and how it handles a mismatch or loss of communication. Do not infer permission to transmit from the presence of a USB device.

## Checking a change

- Start with [the offline checks](README.md#offline-checks). No vehicle, USB device or diagnostic session is needed.
- For protocol changes, test incomplete records, restarts, timeouts, interrupted logging and unknown versions. Keep the listener independent of bench transmitter commands.
- For a circuit revision, update the simulation and wiring table together, regenerate the diagrams and check the generated picture against the table. Report limits and failures as well as successes.
- If changing firmware, include the reproducible build inputs, compare the resulting image and explain any new GPIO behavior. Review and update the pinned listener hash only after examining a changed build.
- A program loaded into ESP32-S3 RAM must disconnect the startup entropy source before it uses the ADC. See `untie_adc_reference()` in the Rev C programs and [what happened without it](vpw-revc/README.md#false-06-v-at-rest).
- For a Windows release, use the [packaging instructions](vpw-revc/car-listen/README.md#building-the-windows-zip) and check the extracted application offline.

Contributions to original project files are submitted under the project's GPL-3.0-or-later terms. Include the source, license and provenance of any redistributable third-party material. Keep proprietary firmware, tuning files, vehicle dumps and credentials out of the repository.
