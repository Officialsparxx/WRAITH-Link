"""CH343 selection and RAM-only ESP32-S3 image checks shared by the bench and listener tools."""
import esptool
from esptool.bin_image import LoadFirmwareImage
import serial
from serial.tools import list_ports

BRIDGE = (0x1A86, 0x55D3)  # CH343 UART on the intended S3 board. Use the USB-to-UART socket.


def ports():
    return sorted(p.device for p in list_ports.comports() if (p.vid, p.pid) == BRIDGE)


def verified_image(data):
    image = LoadFirmwareImage("ESP32-S3", data)
    if (image.chip_id != 9 or image.checksum != image.calculate_checksum()
            or not image.append_digest or image.stored_digest != image.calc_digest):
        raise ValueError("Invalid ESP32-S3 RAM image.")
    ram = ((0x3FC88000, 0x3FD00000), (0x40370000, 0x403E0000), (0x50000000, 0x50002000))
    for segment in image.segments:
        if not any(lo <= segment.addr and segment.addr + len(segment.data) <= hi for lo, hi in ram):
            raise ValueError("The image contains a non-RAM segment.")
    if not any(0x40370000 <= seg.addr <= image.entrypoint < seg.addr + len(seg.data)
               for seg in image.segments):
        raise ValueError("Missing RAM entry point.")
    return data


def run_image(wire, image):
    # Pass the same open serial object through detection, RAM load and sampling.
    # Closing and reopening it can reset the S3 and discard the RAM application.
    verified_image(image)
    chip = esptool.detect_chip(wire, baud=115200, connect_attempts=2)
    if chip.CHIP_NAME != "ESP32-S3" or chip.IS_STUB or chip.secure_download_mode:
        raise RuntimeError("Expected an ESP32-S3 in normal ROM download mode. No image sent.")
    esptool.load_ram(chip, image)
    wire.timeout = 0.18
