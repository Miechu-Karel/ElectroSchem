import os
import unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from app.core.models import Project, Sheet, ComponentInstance
from app.core.migration import inspect_project
from app.libraries.built_in import BUILT_IN_ITEMS, item_name
from app.ui.main_window import APP_VERSION


class RC5Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.parts = {d.name: d for d in BUILT_IN_ITEMS}

    def test_touching_edges(self):
        from app.canvas.component_item import ComponentItem
        d = self.parts["Rezystor"]
        width = ComponentItem.selection_rect(d).width()
        a = ComponentInstance(d.id, 0, 0)
        b = ComponentInstance(d.id, width, 0)
        project = Project(sheets=[Sheet(components=[a, b])])
        self.assertFalse(inspect_project(project))
        b.x -= 1
        self.assertEqual(inspect_project(project)[0][0], "overlap")

    def test_parts(self):
        self.assertEqual(APP_VERSION, "1.5.1")
        self.assertEqual(self.parts["Transoptor szczelinowy"].category, "Półprzewodniki")
        self.assertEqual(self.parts["Optoizolator PC817"].width, self.parts["Transoptor szczelinowy"].width)
        self.assertEqual(item_name(self.parts["Tranzystor NPN BC547"], "pl"), "Tranzystor NPN")
        self.assertFalse(self.parts["Arduino Uno R3"].layout)
