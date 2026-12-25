"""Przegląd wymagany po otwarciu starszego projektu."""
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QListWidget, QLabel, QPushButton,
                               QComboBox, QHBoxLayout, QMessageBox, QLineEdit)
from PySide6.QtGui import QIcon
from pathlib import Path
from app.core.migration import inspect_project, finish_review, detach, geometry_signature
from app.libraries.built_in import AVAILABLE_ITEMS, get_definition


class MigrationDialog(QDialog):
    def __init__(self, project, parent=None):
        super().__init__(parent)
        self.project = project
        self.tr_text = parent.t if parent and hasattr(parent, "t") else lambda en, pl: en
        t = self.tr_text
        self.setWindowTitle(t("Migration review", "Przegląd migracji"))
        self.setWindowIcon(QIcon(str(Path(__file__).resolve().parents[2] / "icons" / "migration.png")))
        self.resize(620, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(t("Replace missing components and separate overlapping hitboxes. Reconnect wires in the editor.",
                                "Popraw brakujące elementy i rozsuń nakładające się pola. Odłączone przewody podłącz ponownie w edytorze.")))
        self.issues = QListWidget()
        self.issues.currentRowChanged.connect(self.highlight)
        layout.addWidget(self.issues)
        self.replacement = QComboBox()
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("Search replacement components…", "Szukaj zamiennika…"))
        layout.addWidget(self.search)
        self.search.textChanged.connect(self.filter_replacements)
        self.filter_replacements()
        layout.addWidget(self.replacement)
        row = QHBoxLayout()
        layout.addLayout(row)
        for label, callback in ((t("Refresh", "Odśwież"), self.refresh), (t("Replace", "Zastąp"), self.replace),
                                (t("Create replacement", "Utwórz zamiennik"), self.custom),
                                (t("Finish review", "Zakończ przegląd"), self.finish)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            row.addWidget(button)
        self.refresh()

    def filter_replacements(self, text=""):
        from app.libraries.built_in import item_name
        language = getattr(getattr(self.parent(), "settings", None), "language", "en")
        previous = self.replacement.currentData()
        self.replacement.clear()
        entries = [(item_name(d, language), d.id) for d in AVAILABLE_ITEMS]
        entries += [(d["name"], d["id"]) for d in self.project.custom_components if "name" in d and "id" in d]
        query = text.strip().casefold()
        for name, identity in sorted(entries):
            if query in name.casefold() or query in identity.casefold():
                self.replacement.addItem(name, identity)
        index = self.replacement.findData(previous)
        if index >= 0:
            self.replacement.setCurrentIndex(index)

    def highlight(self, index):
        if self.parent() and 0 <= index < len(getattr(self, "rows", [])):
            issue = self.rows[index]
            ids = [issue[2]] if issue[0] == "missing" else list(issue[2:4])
            self.parent().highlight_migration(issue[1], ids)

    def refresh(self):
        self.issues.clear()
        self.rows = inspect_project(self.project)
        for issue in self.rows:
            self.issues.addItem((self.tr_text("Missing component ", "Brak elementu ") if issue[0] == "missing" else self.tr_text("Overlapping hitboxes ", "Nakładanie pól ")) +
                                " · ".join(issue[2:]))
        if self.project.metadata.get("migration_detached_pins"):
            self.issues.addItem(self.tr_text("Review disconnected wire ends in the schematic.", "Sprawdź odłączone końce przewodów w schemacie."))

    def target(self):
        index = self.issues.currentRow()
        if not 0 <= index < len(self.rows) or self.rows[index][0] != "missing":
            return None
        _, sid, cid, _ = self.rows[index]
        return next(c for s in self.project.sheets if s.id == sid for c in s.components if c.id == cid)

    def replace(self):
        component = self.target()
        if component is None:
            return
        identity = self.replacement.currentData()
        if not identity:
            return
        definition = get_definition(identity, self.project.custom_components)
        for sheet in self.project.sheets:
            for wire in sheet.wires:
                for side in ("start", "end"):
                    if getattr(wire, side+"_component_id") == component.id:
                        detach(wire, side)
        component.library_id = identity
        component.geometry_signature = geometry_signature(definition)
        if self.parent():
            self.parent()._rebuild_tabs(selected=self.parent().tabs.currentIndex())
        self.refresh()

    def custom(self):
        component = self.target()
        if component is None:
            return
        from app.ui.component_dialogs import CustomComponentDialog
        dialog = CustomComponentDialog(getattr(getattr(self.parent(), "settings", None), "language", "en"), self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.definition:
            self.project.custom_components.append(dialog.definition)
            self.replacement.addItem(dialog.definition["name"], dialog.definition["id"])
            self.replacement.setCurrentIndex(self.replacement.count()-1)
            self.replace()

    def finish(self):
        if self.project.metadata.get("migration_detached_pins"):
            answer = QMessageBox.question(self, self.tr_text("Wire review", "Przegląd przewodów"),
                self.tr_text("Have disconnected ends been reviewed and reconnected as needed?", "Czy sprawdzono i w razie potrzeby ponownie podłączono odłączone końce?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        if finish_review(self.project):
            self.accept()
        else:
            self.refresh()
            QMessageBox.information(self, self.windowTitle(), self.tr_text("Resolve the reported issues in the editor first.", "Najpierw usuń zgłoszone problemy w edytorze."))
