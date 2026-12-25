import os
import unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from app.core.models import Project, Sheet, ComponentInstance, Wire
from app.core.migration import migrate_geometry, safe_mode, finish_review, inspect_project
from app.libraries.built_in import BUILT_IN_ITEMS
from app.ui.main_window import APP_VERSION


class RC3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.defs = {d.name: d for d in BUILT_IN_ITEMS}

    def test_missing_and_overlap(self):
        a = ComponentInstance("missing", 0, 0)
        d = self.defs["Rezystor"]
        b, c = ComponentInstance(d.id, 100, 0), ComponentInstance(d.id, 100, 0)
        p = Project(sheets=[Sheet(components=[a, b, c])])
        migrate_geometry(p, 5)
        self.assertTrue(safe_mode(p))
        self.assertEqual((b.x, c.x), (100, 100))
        self.assertEqual({i[0] for i in inspect_project(p)}, {"missing", "overlap"})
        self.assertFalse(finish_review(p))

    def test_changed_pin_detaches_without_moving_wire(self):
        d = self.defs["Optoizolator PC817"]
        c = ComponentInstance(d.id, 0, 0)
        w = Wire(80, 20, 200, 20, start_component_id=c.id, start_pin_index=0)
        p = Project(sheets=[Sheet(components=[c], wires=[w])])
        migrate_geometry(p, 5)
        self.assertTrue(safe_mode(p))
        self.assertIsNone(w.start_component_id)
        self.assertEqual((w.start_x, w.start_y), (80, 20))

    def test_layout(self):
        self.assertEqual(APP_VERSION, "1.5.0")
        for name in ("Moduł Ładowania TP4056", "Transoptor 4N35",
                     "Układ Scalony MCP73831", "Układ Scalony XL4015"):
            d = self.defs[name]
            ys = sorted({p.y for p in d.pins})
            self.assertTrue(all(b-a == 40 for a,b in zip(ys, ys[1:])))
        for name in ("Układ Scalony MCP73831", "Układ Scalony XL4015"):
            self.assertIn("NC", {p.name for p in self.defs[name].pins})
        pins = {p.name:p for p in self.defs["Optoizolator PC817"].pins}
        self.assertLess(pins["C"].x, 0)
        self.assertGreater(pins["A"].x, 0)
