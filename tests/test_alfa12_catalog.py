import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from app.canvas.component_item import ComponentItem
from app.canvas.page import GRID_STEP, drawing_contains
from tools.generate_catalog import make_catalog
from app.libraries.built_in import AVAILABLE_ITEMS
from app.libraries.menu_groups import subgroup
from app.ui.main_window import APP_VERSION


class Alfa12CatalogTests(unittest.TestCase):
    def test_project_contains_each_available_item_once_per_subcategory(self):
        app = QApplication.instance() or QApplication([])
        project = make_catalog()
        definitions = {d.id: d for d in AVAILABLE_ITEMS}
        seen, groups = set(), set()
        for sheet in project.sheets:
            keys, bounds = set(), []
            for component in sheet.components:
                self.assertNotIn(component.library_id, seen)
                seen.add(component.library_id)
                definition = definitions[component.library_id]
                keys.add((definition.category, subgroup(definition)[1]))
                item = ComponentItem(component, language="pl")
                rect = item._hit_rect.translated(component.x, component.y)
                self.assertTrue(drawing_contains(sheet, rect))
                for edge in (rect.left(), rect.top(), rect.right(), rect.bottom()):
                    self.assertAlmostEqual(edge % GRID_STEP, 0)
                for other in bounds:
                    self.assertFalse(rect.intersects(other))
                bounds.append(rect)
            self.assertEqual(len(keys), 1)
            key = keys.pop()
            self.assertNotIn(key, groups)
            groups.add(key)
        self.assertEqual(seen, set(definitions))
        self.assertEqual(APP_VERSION, "1.5.0")


if __name__ == "__main__":
    unittest.main()
