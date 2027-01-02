# Third-party notices

Original WRAITH-Link work is distributed under [GPL-3.0-or-later](LICENSE). Third-party material remains under its own terms.

## Controller images

The RAM images in `vpw-revc` are built from the adjacent C sources using [ESP-IDF v5.5.3](https://github.com/espressif/esp-idf/tree/v5.5.3). The [license folder](licenses/) includes the ESP-IDF Apache 2.0 license, FreeRTOS and Xtensa notices, Newlib license collection and GCC Runtime Library Exception. The toolchain itself is installed separately. See Espressif's [component licensing guide](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/COPYRIGHT.html).

## Windows listener

The packaged listener uses [Python](https://www.python.org/), [pySerial](https://github.com/pyserial/pyserial/tree/v3.5) and the [esptool library](https://github.com/espressif/esptool/tree/v5.2.0) (GPL-2.0-or-later). It is packaged with [PyInstaller](https://pyinstaller.org/en/stable/license.html). The distribution includes the Python license, dependency notices, and a `sources.zip` with the original listener and imported esptool Python sources. The complete repository is available at the associated release tag. The [build dependency list](requirements-windows.lock) includes build-only packages. Their license notices are included for reference.

## Wiring guide

The diagrams include embedded [Fira Sans](https://github.com/google/fonts/tree/main/ofl/firasans) and [Fira Sans Condensed](https://github.com/google/fonts/tree/main/ofl/firasanscondensed) fonts under the SIL Open Font License 1.1. See both OFL notices in `licenses`. Chrome and Playwright are used to render printable diagrams and are installed separately.

## Wire flags

The [printable wire flags](vpw-revc/wire-flags/) embed subsets of DM Sans and Exo 2. The [source fonts](vpw-revc/wire-flags/source/fonts/) are the unmodified Latin WOFF files from [@fontsource/dm-sans 5.3.0](https://www.npmjs.com/package/@fontsource/dm-sans/v/5.3.0) and [@fontsource/exo-2 5.3.0](https://www.npmjs.com/package/@fontsource/exo-2/v/5.3.0). See the SIL Open Font License 1.1 notices for [DM Sans](licenses/DM-Sans-OFL.txt) and [Exo 2](licenses/Exo-2-OFL.txt). The [generator and check tools](vpw-revc/wire-flags/source/README.md) use separately installed dependencies.

## USB simulator

The optional simulator firmware uses PlatformIO and Arduino-ESP32. The repository supplies the simulator sources. Their external build tools and libraries retain their respective licenses.
