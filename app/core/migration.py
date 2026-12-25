"""Kontrola geometrii i połączeń podczas otwierania projektów."""
import hashlib
import json
import math


def geometry_signature(definition):
    if definition is None:
        return ""
    data = [definition.symbol, definition.layout, definition.width, definition.height,
            [(p.number, p.name, p.x, p.y) for p in definition.pins],
            # Zmiana rysunku przy niezmienionych pinach również wymaga przeglądu.
            3 if definition.name in {"Optoizolator PC817", "Arduino Uno R3", "Arduino Leonardo"} else 1]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()


def detach(wire, side):
    for field in ("component_id", "pin_index", "pin_number"):
        setattr(wire, side + "_" + field, None)


def pin_position(component, pin):
    a = math.radians(component.rotation)
    return (component.x + pin.x * math.cos(a) - pin.y * math.sin(a),
            component.y + pin.x * math.sin(a) + pin.y * math.cos(a))


def inspect_project(project):
    from app.core.geometry import hitboxes_overlap
    from app.libraries.built_in import get_instance_definition, AVAILABLE_ITEMS, ITEM_BY_ID
    from app.canvas.component_item import ComponentItem
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QTransform
    available = {d.id for d in AVAILABLE_ITEMS}
    issues = []
    for sheet in project.sheets:
        boxes = []
        for component in sheet.components:
            if component.library_id in ITEM_BY_ID and component.library_id not in available:
                issues.append(("missing", sheet.id, component.id, component.library_id))
                continue
            try:
                definition = get_instance_definition(component, project.custom_components)
            except (ValueError, TypeError):
                definition = None
            if definition is None:
                issues.append(("missing", sheet.id, component.id, component.library_id))
                continue
            box = (ComponentItem.selection_rect(definition, component.show_name) if QApplication.instance()
                   else QRectF(-definition.width/2, -definition.height/2, definition.width, definition.height))
            # Obrót wokół środka elementu.
            transform = QTransform().translate(component.x, component.y).rotate(component.rotation)
            box = transform.mapRect(QRectF(box))
            for other, rect in boxes:
                if hitboxes_overlap(box, rect):
                    issues.append(("overlap", sheet.id, other.id, component.id))
            boxes.append((component, box))
    return issues


def safe_mode(project):
    return project.metadata.get("migration_review") == "true"


def finish_review(project):
    """Zamyka przegląd dopiero po usunięciu braków i kolizji."""
    issues = inspect_project(project)
    if issues:
        return False
    project.metadata.pop("migration_review", None)
    project.metadata.pop("migration_notice", None)
    project.metadata.pop("migration_detached_pins", None)
    return True


def migrate_geometry(project, old_version):
    from app.libraries.built_in import get_instance_definition
    pending = []
    changed_any = False
    for sheet in project.sheets:
        components = {c.id: c for c in sheet.components}
        changed = set()
        for component in sheet.components:
            try:
                definition = get_instance_definition(component, project.custom_components)
            except (ValueError, TypeError):
                definition = None
            if definition is None:
                continue
            signature = geometry_signature(definition)
            # W starszym ELS nie było odcisku. Te symbole zmieniły obrys lub piny w rc3.
            legacy_changed = (old_version < 6 and definition.name in {
                "Optoizolator PC817", "Transoptor 4N35", "Moduł Ładowania TP4056",
                "Układ Scalony MCP73831", "Układ Scalony XL4015", "Arduino Uno R3", "Arduino Leonardo"})
            if (component.geometry_signature and component.geometry_signature != signature) or legacy_changed:
                changed.add(component.id)
                changed_any = True
            component.geometry_signature = signature
        # Jeśli choć jeden stary koniec nie pasuje, cały element wymaga
        # ponownego podłączenia, również gdy pozostałe piny przypadkiem pasują.
        if old_version < 6:
            for wire in sheet.wires:
                for side in ("start", "end"):
                    cid = getattr(wire, side + "_component_id")
                    component = components.get(cid)
                    if not component:
                        continue
                    try:
                        definition = get_instance_definition(component, project.custom_components)
                    except (ValueError, TypeError):
                        definition = None
                    index = getattr(wire, side + "_pin_index")
                    if definition is None or index is None or index >= len(definition.pins):
                        changed.add(cid)
                        continue
                    x, y = pin_position(component, definition.pins[index])
                    if math.hypot(x-getattr(wire, side+"_x"), y-getattr(wire, side+"_y")) > .1:
                        changed.add(cid)
        for wire in sheet.wires:
            for side in ("start", "end"):
                cid = getattr(wire, side + "_component_id")
                if not cid:
                    continue
                component = components.get(cid)
                try:
                    definition = get_instance_definition(component, project.custom_components) if component else None
                except (ValueError, TypeError):
                    definition = None
                index = getattr(wire, side + "_pin_index")
                mismatch = False
                if definition and index is not None and 0 <= index < len(definition.pins) and old_version < 6:
                    x, y = pin_position(component, definition.pins[index])
                    mismatch = math.hypot(x-getattr(wire, side+"_x"), y-getattr(wire, side+"_y")) > .1
                if cid in changed or mismatch or definition is None:
                    pending.append({"wire": wire.id, "end": side, "component": cid})
                    detach(wire, side)
    if pending:
        previous = json.loads(project.metadata.get("migration_detached_pins", "[]"))
        project.metadata["migration_detached_pins"] = json.dumps(previous + pending, ensure_ascii=False)
        project.metadata["migration_review"] = "true"
    if changed_any or project.metadata.get("migration_notice") or inspect_project(project):
        project.metadata["migration_review"] = "true"
