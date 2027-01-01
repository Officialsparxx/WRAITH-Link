# WRAITH-Link SIM

The Windows peer and ESP32-S3 firmware share [one parser](include/simulator.hpp). All replies are synthetic. Use the dedicated simulator test in WRAITH. Keep the vehicle, OBD plug, salvaged cable and GPIO headers disconnected. This build has no VPW physical interface, vehicle output, Wi-Fi service or command passthrough.

## Test without a board

From this folder, run the following in an x64 Visual Studio Developer PowerShell with Python 3. The compiler was tested with MSVC 19.50.35717. The executable reads binary stdin and flushes each response on stdout.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
cl.exe /std:c++17 /W4 /WX /EHsc /Iinclude /Fo:build\sim.obj /Fe:build\wraith-link-sim.exe native\sim.cpp
python native/test_sim.py -v
```

On Linux or macOS, use a C++17 compiler and Python 3.

```sh
mkdir -p build
c++ -std=c++17 -Wall -Wextra -Werror -Iinclude native/sim.cpp -o build/wraith-link-sim
python3 native/test_sim.py -v
```

Optionally, if a sibling WRAITH development checkout contains `crates/wraith-obd/tests/wraith_link.rs`, run its Rust integration test from this folder. Skip this step on versions without that file. It launches only the native peer built above. The test exercises three consecutive sessions against one process and checks exact wire bytes, one responder, 1,726 simulated RPM and clean protocol close.

```powershell
$env:WRAITH_LINK_SIM_EXE = (Resolve-Path .\build\wraith-link-sim.exe).Path
cargo test --manifest-path ..\..\WRAITH\Cargo.toml -p wraith-obd --test wraith_link -- --include-ignored
```

## Build for the S3

The intended target is the reported SANXIXING dual USB-C, 44-pin board with an **ESP32-S3-WROOM-1-N16R8** module. Confirm the shield marking and native USB connector before hardware testing. Espressif lists [16 MB Quad SPI flash and 8 MB Octal SPI PSRAM](https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf#page=3) for this module. The build leaves PSRAM disabled. The [base board profile](https://docs.platformio.org/en/latest/boards/espressif32/esp32-s3-devkitc-1.html) is labeled N8. [platformio.ini](platformio.ini) overrides its flash capacity and partitions for N16R8.

The application uses only [hardware USB Serial/JTAG CDC](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/usb-serial-jtag-console.html). Reserve GPIO19 and GPIO20 for the on-board USB data pair. A USB-to-UART bridge will not carry this simulator's replies.

```powershell
pio run -e s3-usb-sim
```

Tested with PlatformIO Core 6.1.19, Espressif32 6.13.0, Arduino-ESP32 package `3.20017.241212+sha.dcc1105b` and Xtensa ESP32-S3 GCC 8.4.0+2021r2-patch5. This command builds the application, bootloader and partition table under `.pio/build/s3-usb-sim/`. **No device was flashed or tested.** The application binary alone does not include the bootloader or partition table.

The following optional local checks use the default Windows PlatformIO directory. They inspect the generated files offline with esptool 4.11 and the partition decoder.

```powershell
$pioHome = "$env:USERPROFILE\.platformio"
$python = "$pioHome\penv\Scripts\python.exe"
$images = ".pio\build\s3-usb-sim"
foreach ($image in "bootloader", "firmware") {
    & $python "$pioHome\packages\tool-esptoolpy\esptool.py" --chip esp32s3 image_info --version 2 "$images\$image.bin"
}
& $python "$pioHome\packages\framework-arduinoespressif32\tools\gen_esp32part.py" "$images\partitions.bin"
```

Expect ESP32-S3, 16 MB, 80 MHz and valid checksums and hashes in both images. The DIO image header is [expected for initial boot](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html). The verbose build (`pio run -e s3-usb-sim -v`) selects `bootloader_qio_80m.elf`. Each application partition is 0x640000 bytes, and the final partition ends at 0x1000000.

## Simulated wire contract

Send one uppercase ASCII command at a time, terminated with CR. Each reply ends in CR followed by `>`. Wait for that prompt before sending another request. Start every session with `ATZ`. The command echo includes its own CR up to and including `ATE0`.

| Request | Reply before final CR and prompt | Effect |
| --- | --- | --- |
| `ATZ` | `WRAITH-Link SIM` | Restore echo, clear VPW selection |
| `ATI` | `WRAITH-Link SIM` | Identify the simulator |
| `ATM0`, `ATE0`, `ATL0`, `ATS1`, `ATH1` | `OK` | Accept WRAITH's setup sequence, disable echo at `ATE0` |
| `ATTP2` | `OK` | Select simulated VPW |
| `0100` | `48 6B 10 41 00 08 10 80 00 BB` | Discover simulated source 0x10 |
| `ATDPN` | `2` | Report simulated VPW |
| `010C` | `48 6B 10 41 0C 1A F8 B2` | Return 0x1AF8 / 4 = 1,726 RPM |
| `ATPC` | `OK` | Clear VPW selection |

The supplied support bitmap advertises PIDs 0x05, 0x0C and 0x11. **Only RPM (0x0C) has a sample fixture.** Coolant temperature and throttle requests return `?`. Discovery, protocol number and RPM require `ATTP2`. Empty, malformed, unknown and oversized commands return `?` locally. The parser bounds commands to five characters and discards malformed input through CR.
