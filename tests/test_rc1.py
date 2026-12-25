import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from app.canvas.component_item import ComponentItem
from app.core.models import Project
from app.core.project_file import load_project
from app.libraries.built_in import BUILT_IN_ITEMS
from app.libraries.catalog_display_names import CATALOG_DISPLAY_NAMES
from app.ui.main_window import APP_VERSION


class ReleaseCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.defs = {d.name: d for d in BUILT_IN_ITEMS}

    def test_version_and_default_names(self):
        self.assertEqual(APP_VERSION, "1.5.0")
        for definition in BUILT_IN_ITEMS:
            if definition.id in CATALOG_DISPLAY_NAMES:
                component = Project().new_component(definition.id, 0, 0)
                self.assertEqual(component.display_name, CATALOG_DISPLAY_NAMES[definition.id])

    def test_ds18b20_bottom_pins(self):
        definition = self.defs["Układ Scalony DS18B20"]
        self.assertEqual({p.y for p in definition.pins}, {definition.height / 2})
        self.assertEqual([p.name for p in definition.pins], ["GND", "DQ", "VDD"])
        ComponentItem(Project().new_component(definition.id, 0, 0), language="pl")

    def test_relay_balanced_and_nc(self):
        definition = self.defs["Moduł Przekaźnika 4-kanałowy"]
        self.assertEqual(sum(p.x < 0 for p in definition.pins), 10)
        self.assertEqual(sum(p.x > 0 for p in definition.pins), 10)
        self.assertEqual(definition.pins[-1].name, "NC")
        self.assertEqual(len({(p.x, p.y) for p in definition.pins}), 20)

    def test_catalog(self):
        project = load_project(Path(__file__).resolve().parents[1] / "Katalog 1.5.0rc1.els")
        ids = [c.library_id for sheet in project.sheets for c in sheet.components]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(set(ids).issubset({d.id for d in BUILT_IN_ITEMS}))


if __name__ == "__main__":
    unittest.main()
