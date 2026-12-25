import unittest

from app.libraries.built_in import AVAILABLE_ITEMS, BUILT_IN_ITEMS
from app.ui.main_window import APP_VERSION


class RC2Tests(unittest.TestCase):
    def test_removed_chip_keeps_temperature_sensor(self):
        names = {item.name for item in AVAILABLE_ITEMS}
        self.assertNotIn("Układ Scalony DS18B20", names)
        self.assertIn("Czujnik Temperatury DS18B20", names)
        self.assertIn("Układ Scalony DS18B20", {item.name for item in BUILT_IN_ITEMS})

    def test_version(self):
        self.assertEqual(APP_VERSION, "1.5.0")
