# WRAITH-Link Diagnostics · Rev C

This Windows x64 development kit combines a bounded, read-only ESP32-S3 recorder with WRAITH's file viewer. Double-click **01 Open WRAITH Link.cmd** and start with option 1 or 2. The menu, examples, package check and review modes are offline. No discovery scan or port open occurs on startup.

[Operator guide](START-HERE.txt) · [Mode 01 snapshot](../snapshot/README.md) · [Mode 03 stored-code fragment](../codes/README.md) · [Electrical limitations](../README.md)

## What is supported

| Choice | Purpose | Boundary |
| --- | --- | --- |
| 1 | View a complete synthetic 17-item snapshot | No serial access |
| 2 | View two fabricated codes in one response | No serial access |
| 3 | Review an explicit local .snapshot.tsv or .codes.tsv | Uses the adjacent .log when available |
| 4 | Verify the two RAM images, viewer and example recordings | Checks files without contacting hardware |
| V | Choose one operation, then review physical setup | Requires an interactive console, operator checks and a separate confirmation after loading |

The packaged example rows come from the compiled controller logic running on virtual GPIO. They cannot validate physical hardware. Every example filename contains **synthetic**. No private vehicle records are shipped. The source tree for a packaged copy is available under the WRAITH-Link folder in sources.zip. The matching viewer source and notices are in WRAITH.

A previous user-supervised visit established two-way communication on a specific prototype. One support request and then a separate 17-item snapshot worked. The user explicitly accepted the remaining voltage uncertainty for each operation. Those approvals have ended. The independent plug checks still apply. The separate stored-code reader has only been tested offline. Vehicle use of this experimental circuit can disrupt the bus or damage hardware.

## File review

The command line defaults to offline checks. `--verify` accepts an absolute path to a local .snapshot.tsv or .codes.tsv file. If a matching digital trace exists, the reviewer checks its framing, both digital pins, CRCs, reply timing and final inhibit before accepting the pair. A partial snapshot is identified as a prefix. A standalone TSV is explicitly summary-only. An imported file cannot authenticate a controller.

`--review` first performs the same checks, then starts the pinned WRAITH desktop in a file-only review window. The viewer receives just one local path. It cannot inherit an open port. An independent HTML fallback is included in WRAITH. The full WRAITH desktop opened without a review flag has additional features. None are needed to review this kit's files.

The physical path uses separate RAM programs for the two plans and Mode 03. The two snapshot lengths share one program. All operations are single-session, finite and read-only. The operator must confirm vehicle disconnection before the host closes the port. It never changes firmware while the user is invited to connect the vehicle. No fault clearing, arbitrary bus transmission, ECU writes, module programming or live ELM pass-through is supported.

## Building offline

Use the source repository or extract sources.zip. Check the exact dependency versions in requirements-windows.lock. Build each reviewed image with ESP-IDF 5.5.3 using the corresponding build script. Set ZIG to the path of Zig 0.13.0 or use a C11 compiler for the controller tests. Use the same two output directories for both profiles.

```text
python -IB ../snapshot/build_snapshot.py --output build/images
python -IB ../codes/build_codes.py --output build/images
python -IB ../snapshot/tests/check_snapshot.py --samples build/synthetic
python -IB ../snapshot/tests/test_recorder.py
python -IB ../codes/tests/check_codes.py --samples build/synthetic
python -IB tests/check_kit.py --examples build/synthetic
python -IB package.py --firmware build/images --examples build/synthetic --viewer WRAITH_BUILD_4 --output NEW_DIRECTORY
```

The build needs the complete matching WRAITH distribution and rejects a changed manifest or component. The test-only examples are pinned by digest and include the adjacent full digital trace. The kit tests the frozen executable before archiving and from a clean extraction. Its SHA256SUMS.txt covers distributed files. Keep local recordings separate when verifying an unmodified distribution.
