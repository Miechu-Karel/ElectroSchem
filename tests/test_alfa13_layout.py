import os
import unittest
from collections import Counter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QPicture, QPainter
from PySide6.QtWidgets import QApplication
from app.canvas.component_item import ComponentItem
from app.core.models import ComponentInstance
from app.libraries.built_in import AVAILABLE_ITEMS, BUILT_IN_ITEMS
from app.libraries.simulation_catalog import behavior_for
from app.ui.main_window import APP_VERSION


class Alfa13LayoutTests(unittest.TestCase):
    def test_packages_have_grid_aligned_unique_terminals(self):
        names = ("Układ Scalony NE555", "Transoptor 4N35", "Moduł Ładowania TP4056",
                 "Układ Scalony LM358", "Układ Scalony LM386", "Komparator LM393",
                 "Układ Scalony TL072", "Układ Scalony NE567", "Układ Scalony MAX485",
                 "Układ Scalony AT24C256", "Układ Scalony W25Q128", "Układ Scalony DS1307",
                 "Układ Scalony ICL7660", "Układ Scalony TC4420", "Układ Scalony IR2101",
                 "Potencjometr Cyfrowy MCP41010", "Akcelerometr MPU6050")
        for name in names:
            with self.subTest(name=name):
                d = next(d for d in BUILT_IN_ITEMS if d.name == name)
                self.assertEqual(d.layout, "dual")
                sides = Counter(p.x for p in d.pins)
                self.assertEqual(sides[-d.width/2], sides[d.width/2])
                self.assertEqual(len({(p.x,p.y) for p in d.pins}), len(d.pins))
                self.assertTrue(all(p.x % 20 == p.y % 20 == 0 for p in d.pins))

    def test_boards_and_usb_and_render_bounds(self):
        app = QApplication.instance() or QApplication([])
        for d in AVAILABLE_ITEMS:
            if not d.layout:
                continue
            with self.subTest(name=d.name):
                item = ComponentItem(ComponentInstance(d.id, 0, 0), language="pl")
                picture = QPicture()
                painter = QPainter(picture)
                item.paint(painter, None)
                painter.end()
                self.assertTrue(item._hit_rect.adjusted(-4,-4,4,4).contains(picture.boundingRect()))
                self.assertEqual(len({(p.x,p.y) for p in d.pins}),len(d.pins))
                if d.layout == "usb":
                    self.assertTrue(all(p.y == d.height/2 for p in d.pins))
                if d.layout == "board":
                    self.assertTrue(all(abs(p.x) == d.width/2 or abs(p.y) == d.height/2 for p in d.pins))

    def test_catalog_visibility_and_settings(self):
        self.assertEqual(APP_VERSION, "1.5.0")
        names = {d.name for d in AVAILABLE_ITEMS}
        self.assertNotIn("Tranzystor NPN PN2222", names)
        self.assertNotIn("Potencjometr Suwakowy", names)
        for d in AVAILABLE_ITEMS:
            if d.name == "Stabilizator regulowany DC" or d.name.startswith("Przetwornica DC-DC"):
                keys = {p.key for p in behavior_for(d).parameters}
                self.assertTrue({"sim_input_min","sim_input_max","sim_output_voltage"} <= keys)


if __name__ == "__main__":
    unittest.main()
