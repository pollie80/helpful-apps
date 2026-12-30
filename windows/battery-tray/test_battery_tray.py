import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import battery_tray as app
import icons
import readers


def report(first, index, status, size=78):
    data = [0] * size
    data[0], data[index] = first, status
    return data


class Readers(unittest.TestCase):
    def test_ds4_reports(self):
        self.assertEqual(readers.parse_ds4(report(0x11, 32, 0x05)), (60, False))
        self.assertEqual(readers.parse_ds4(report(0x11, 32, 0x15)), (50, True))
        self.assertEqual(readers.parse_ds4(report(0x01, 30, 0x1B, 64)), (100, True))
        self.assertIsNone(readers.parse_ds4(report(0x01, 5, 0, 10)))
        self.assertIsNone(readers.parse_ds4([]))

    def test_usb_and_bluetooth_give_a_controller_the_same_id(self):
        def pad(serial, data):
            dev = mock.Mock()
            dev.get_feature_report.side_effect = lambda n, size: (
                [0x12, 0x33, 0x22, 0x11, 0xE2, 0x1F, 0x00] if n == 0x12 else [])
            dev.read.return_value = data
            info = {"product_id": 0x09CC, "path": b"", "serial_number": serial}
            with mock.patch.object(readers.hid, "enumerate", return_value=[info]), \
                    mock.patch.object(readers.hid, "device", return_value=dev):
                return readers.read_ds4()[0].id
        self.assertEqual(pad("", report(0x01, 30, 0x15, 64)), "ds4:001FE2112233")
        self.assertEqual(pad("001fe2112233", report(0x11, 32, 5)), "ds4:001FE2112233")

    def test_kind_guess(self):
        self.assertEqual(readers.guess_kind("WH-1000XM4"), "headphones")
        self.assertEqual(readers.guess_kind("MX Master Mouse"), "mouse")
        self.assertIsNone(readers.guess_kind("Thing"))

    def test_one_failing_reader_keeps_the_rest(self):
        ok = readers.Reading("bt:1", "x", "other", 5)
        fakes = {"ds4": mock.Mock(side_effect=ValueError), "bt": lambda: [ok]}
        with mock.patch.object(readers, "READERS", fakes):
            self.assertEqual(readers.scan(["ds4", "bt"]), {"bt:1": ok})


class Config(unittest.TestCase):
    def test_round_trip_and_damage(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "c.json"
            self.assertEqual(app.load_config(path), {})
            app.save_config({"bt:1": {"name": "\u00e9", "enabled": True}}, path)
            self.assertEqual(app.load_config(path)["bt:1"], {
                "name": "\u00e9", "enabled": True, "kind": "other", "low": 30, "critical": 15})
            path.write_text("{oops")
            self.assertEqual(app.load_config(path), {})


class Snapshot(unittest.TestCase):
    def test_a_device_that_is_off_and_disconnected_is_still_listed(self):
        fake = mock.Mock(lock=threading.Lock(), readings={}, devices={
            "ds4:1": {"name": "A pad", "enabled": False},
            "bt:1": {"name": "Buds", "enabled": True}})
        self.assertEqual([r[0] for r in app.App.snapshot(fake)], ["ds4:1", "bt:1"])


class Order(unittest.TestCase):
    def fake(self):
        devices = {i: {**app.DEFAULTS, "name": i, "kind": "other", "enabled": i != "off"}
                   for i in ("a", "off", "b", "c")}
        return mock.Mock(lock=threading.Lock(), readings={}, devices=devices,
                         appearance=app.App.appearance)

    def test_reorder_keeps_devices_the_list_did_not_know(self):
        fake = self.fake()
        with mock.patch.object(app, "save_config"):
            app.App.reorder(fake, ["c", "a", "b"])
        self.assertEqual(list(fake.devices), ["c", "a", "b", "off"])

    def test_devices_follow_icon_positions(self):
        fake = self.fake()
        fake.slots = [mock.Mock(left=x, shown=(None, None)) for x in (80, 0, 40)]
        with mock.patch.object(app, "tray_left", lambda icon: icon.left):
            app.App.sync_icons(fake)
        shown = {icon.left: icon.title for icon in fake.slots}
        self.assertEqual([shown[x][0] for x in (0, 40, 80)], ["a", "b", "c"])


class Icons(unittest.TestCase):
    def test_every_icon_fits(self):
        for kind in [*icons.KINDS, "unknown"]:
            for percent in (None, 0, 100):
                for charging in (False, True):
                    self.assertEqual(
                        icons.tray_image(kind, percent, charging).size, (64, 64))

    def test_number_colour(self):
        def colours(percent):
            img = icons.tray_image("other", percent).crop((0, 30, 64, 64))
            return {c for _, c in img.getcolors(9999)}
        self.assertIn(icons.RED, colours(15))
        self.assertIn(icons.ORANGE, colours(16))
        self.assertIn(icons.WHITE, colours(31))


if __name__ == "__main__":
    unittest.main()
