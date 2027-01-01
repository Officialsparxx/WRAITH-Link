"""Offline regression tests. No serial port may be opened."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from wraith_link import ram_loader as loader

ROOT = Path(__file__).resolve().parents[1]
RECEIVER = (ROOT / "vpw-revc/car-listen/car_listen.bin").read_bytes()


class LoaderTests(TestCase):
    def setUp(self):
        guard = patch.object(loader.serial, "Serial", side_effect=AssertionError("real port access"))
        guard.start()
        self.addCleanup(guard.stop)

    def test_filter_bridge(self):
        devices = [
            SimpleNamespace(device=port, vid=vid, pid=pid)
            for port, vid, pid in [
                ("COM23", 0x1A86, 0x55D3),
                ("COM24", 0x1A86, 0x7523),
                ("COM25", 0x303A, 0x1001),
                ("COM26", None, None),
            ]
        ]
        with patch.object(loader.list_ports, "comports", return_value=devices):
            self.assertEqual(loader.ports(), ["COM23"])

    def test_corrupt_before_reset(self):
        bad = RECEIVER[:-1] + bytes([RECEIVER[-1] ^ 1])
        with patch.object(loader.esptool, "detect_chip") as detect:
            with self.assertRaises(ValueError):
                loader.run_image(Mock(), bad)
            detect.assert_not_called()

    def test_wrong_chip_and_modes(self):
        for model, stub, secure in [
            ("ESP32", False, False), ("ESP32-S3", True, False), ("ESP32-S3", False, True)
        ]:
            chip = SimpleNamespace(CHIP_NAME=model, IS_STUB=stub, secure_download_mode=secure)
            with self.subTest(model=model, stub=stub, secure=secure), \
                    patch.object(loader.esptool, "detect_chip", return_value=chip), \
                    patch.object(loader.esptool, "load_ram") as load:
                with self.assertRaises(RuntimeError):
                    loader.run_image(Mock(), RECEIVER)
                load.assert_not_called()

    def test_preserve_open_port(self):
        wire = Mock()
        chip = SimpleNamespace(CHIP_NAME="ESP32-S3", IS_STUB=False, secure_download_mode=False)
        with patch.object(loader.esptool, "detect_chip", return_value=chip) as detect, \
                patch.object(loader.esptool, "load_ram") as load:
            loader.run_image(wire, RECEIVER)
        detect.assert_called_once_with(wire, baud=115200, connect_attempts=2)
        load.assert_called_once_with(chip, RECEIVER)
        wire.close.assert_not_called()
        wire.open.assert_not_called()

    def test_only_executable_ram_entry(self):
        for segment, entry, error in [
            ((0x403E0000 - 4, 8), 0x403E0000 - 4, "non-RAM"),
            ((0x42000000, 8), 0x42000000, "non-RAM"),
            ((0x3FC88000, 8), 0x3FC88000, "entry point"),
            ((0x40370000, 8), 0x40370008, "entry point"),
        ]:
            addr, length = segment
            image = SimpleNamespace(
                chip_id=9, checksum=10, calculate_checksum=lambda: 10,
                append_digest=True, stored_digest=b"test", calc_digest=b"test",
                segments=[SimpleNamespace(addr=addr, data=bytes(length))], entrypoint=entry)
            with self.subTest(segment=segment, entry=entry), \
                    patch.object(loader, "LoadFirmwareImage", return_value=image):
                with self.assertRaisesRegex(ValueError, error):
                    loader.verified_image(b"mock")
