"""Generate the bundled one-sheet-per-subcategory catalog and measure symbol ink."""
import argparse
import os
from pathlib import Path
from math import ceil, floor

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPicture, QPainter
from app.canvas.component_item import ComponentItem
from app.canvas.page import GRID_STEP, drawing_regions
from app.core.models import Project, Sheet
from app.core.project_file import save_project
from app.libraries.built_in import AVAILABLE_ITEMS, BUILT_IN_ITEMS, item_name
from app.libraries.menu_groups import subgroup, library_sort_key


def measure_ink():
    """Measure symbols without external names, values or pin captions."""
    result = {}
    for definition in BUILT_IN_ITEMS:
        component = Project().new_component(definition.id, 0, 0)
        item = ComponentItem(component, language="pl")
        item._measuring_symbol = True
        picture = QPicture()
        painter = QPainter(picture)
        item.paint(painter, None)
        painter.end()
        rect = picture.boundingRect()
        result[definition.id] = (rect.left(), rect.top(), rect.right()+1, rect.bottom()+1)
    return result


def make_catalog():
    groups = {}
    for definition in sorted(AVAILABLE_ITEMS, key=library_sort_key):
        key = (definition.category, subgroup(definition)[1])
        groups.setdefault(key, []).append(definition)
    project = Project(name="Katalog elementów 1.5.0rc1", sheets=[])
    for (category, group), definitions in groups.items():
        # Select the smallest standard paper that accommodates the group.
        for paper in ("A4", "A3", "A2", "A1", "A0"):
            sheet = Sheet(name=f"{category} – {group}", paper_size=paper)
            regions = drawing_regions(sheet)
            area = regions[0]
            x, y, row_height = area.left(), area.top(), 0
            components = []
            for definition in definitions:
                c = project.new_component(definition.id, 0, 0)
                c.display_name = item_name(definition, "pl")
                item = ComponentItem(c, language="pl")
                rect = item._hit_rect
                width, height = rect.width(), rect.height()
                if x + width > area.right():
                    x = area.left()
                    y += ceil(row_height / GRID_STEP) * GRID_STEP + GRID_STEP
                    row_height = 0
                if width > area.width() or y + height > area.bottom():
                    break
                c.x, c.y = x - rect.left(), y - rect.top()
                components.append(c)
                x += ceil(width / GRID_STEP) * GRID_STEP + GRID_STEP
                row_height = max(row_height, height)
            else:
                sheet.components = components
                project.sheets.append(sheet)
                break
        else:
            raise ValueError(f"Group does not fit on A0: {category} / {group}")
    return project


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="Katalog 1.5.0rc1.els")
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--write-geometry", action="store_true")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    if args.write_geometry:
        from pprint import pformat
        data=measure_ink()
        Path("app/canvas/catalog_geometry.py").write_text(
            '"""Measured symbol ink bounds, excluding external captions."""\n\nMODEL_INK = '+
            pformat(data,sort_dicts=False,width=120)+"\n",encoding="utf-8")
        print(f"Measured {len(data)} symbols")
    elif args.measure:
        print(repr(measure_ink()))
    else:
        project = make_catalog()
        save_project(Path(args.output), project)
        print(f"{len(project.sheets)} arkuszy, {sum(len(s.components) for s in project.sheets)} elementów")
