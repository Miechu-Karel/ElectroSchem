import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPicture, QPainter
from app.canvas.component_item import ComponentItem
from app.core.models import ComponentInstance
from app.core.project_file import load_project
from app.libraries.built_in import AVAILABLE_ITEMS
from app.ui.main_window import APP_VERSION


class Alfa14Tests(unittest.TestCase):
    def test_board_layouts_and_labels(self):
        app = QApplication.instance() or QApplication([])
        for d in AVAILABLE_ITEMS:
            if d.category == "Mikrokontrolery i SBC":
                expected = "board_external" if d.name in {"Arduino Mega 2560","STM32 Nucleo-F401RE"} else ""
                self.assertEqual(d.layout, expected, d.name)
            if d.name in {"Zapałka","Karta RFID"}:
                item = ComponentItem(ComponentInstance(d.id,0,0), language="pl")
                self.assertFalse(item.label_rects()[0].isEmpty())

    def test_iso_gate_and_package_render_bounds(self):
        app = QApplication.instance() or QApplication([])
        for d in AVAILABLE_ITEMS:
            if not (d.symbol.startswith("gate_") or d.symbol=="ic" or d.name=="Optoizolator PC817"):
                continue
            with self.subTest(name=d.name):
                item = ComponentItem(ComponentInstance(d.id,0,0), language="pl", standard="EN")
                picture=QPicture(); painter=QPainter(picture)
                item.paint(painter,None); painter.end()
                self.assertTrue(item._hit_rect.adjusted(-4,-4,4,4).contains(picture.boundingRect()))

    def test_catalog_file(self):
        app = QApplication.instance() or QApplication([])
        project=load_project(Path(__file__).resolve().parents[1]/"Katalog 1.5.0alfa14.els")
        ids=[c.library_id for s in project.sheets for c in s.components]
        self.assertCountEqual(ids,[d.id for d in AVAILABLE_ITEMS])
        self.assertEqual(APP_VERSION,"1.5.0")


if __name__ == "__main__":
    unittest.main()
