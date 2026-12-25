import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF
from app.core.models import Project, Sheet, ComponentInstance
from app.core.project_file import save_project
from app.core.settings import AppSettings
from app.libraries.built_in import BUILT_IN_ITEMS


class Alpha10Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_startup_modes_do_not_modify_template(self):
        from app.ui.main_window import MainWindow
        with tempfile.TemporaryDirectory(dir="tmp") as directory:
            path = Path(directory) / "template.els"
            save_project(path, Project(name="Example", sheets=[Sheet()]))
            before = path.read_bytes()
            for mode in ("continue", "template"):
                window = MainWindow(AppSettings(startup_project=str(path), startup_project_mode=mode,
                                                setup_complete=True), start_setup=False)
                self.assertEqual(window.project.name, "Example")
                self.assertEqual(window.current_file, path if mode == "continue" else None)
                window.close()
            self.assertEqual(path.read_bytes(), before)

    def test_collision_uses_rotated_hitboxes(self):
        from app.canvas.schematic_view import SchematicView
        definition = next(d for d in BUILT_IN_ITEMS if d.symbol == "resistor")
        sheet = Sheet(components=[ComponentInstance(definition.id, 300, 300),
                                  ComponentInstance(definition.id, 600, 300)])
        view = SchematicView(sheet=sheet)
        first, second = [view._component_items[c.id] for c in sheet.components]
        self.assertTrue(view._component_collision(first, second.mapRectToScene(second._hit_rect)))
        self.assertFalse(view._component_collision(first, second.mapRectToScene(second._hit_rect), {second.component.id}))
        view.close()

    def test_encoder_and_generator_catalog(self):
        encoder = next(d for d in BUILT_IN_ITEMS if d.name == "Enkoder Obrotowy")
        self.assertEqual([p.name for p in encoder.pins], ["A", "COM", "B", "SW-SIG", "SW-GND"])
        self.assertEqual(next(d.name for d in BUILT_IN_ITEMS if d.symbol == "magnet_coil"), "Cewka Prądotwórcza")


if __name__ == "__main__":
    unittest.main()
