import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication
from app.canvas.component_item import ComponentItem
from app.core.models import ComponentInstance
from app.libraries.built_in import BUILT_IN_ITEMS


class ModuleFillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_only_housing_is_filled(self):
        parts = {d.name: d for d in BUILT_IN_ITEMS}
        for name in ("Moduł RFID RC522", "Enkoder Obrotowy"):
            with self.subTest(name=name):
                item = ComponentItem(ComponentInstance(parts[name].id, 0, 0))
                image = QImage(800, 400, QImage.Format.Format_ARGB32_Premultiplied)
                image.fill(0)
                painter = QPainter(image)
                painter.translate(400, 200)
                item._module(painter)
                painter.end()
                r = item._symbol_rect
                x, y = round(r.left() + 5), round(r.top() + 5)
                self.assertEqual(image.pixelColor(x + 400, y + 200).alpha(), 0)
                self.assertEqual(image.pixelColor(400, 190).alpha(), 255)
