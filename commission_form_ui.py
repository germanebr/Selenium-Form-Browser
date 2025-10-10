import sys
import json

from PyQt6.QtCore import Qt, QSize, QObject, QThread, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QPushButton, QScrollArea, QLabel, QStatusBar, QGroupBox, QFormLayout,
    QLineEdit, QFrame, QProgressBar, QCheckBox, QSizePolicy, QMessageBox
)

from typing import Any, Dict, List
from functools import partial

from aux_functions import save_form_ids, get_form_id, get_commission_forms_data
from ui_config import SPANISH_LABELS, PREFERRED_ORDER

def pretty_spanish(key: str) -> str:
    return SPANISH_LABELS.get(key, key.replace("_", " ").title())


# -------------------- Background worker (selected only) --------------------
class UploadWorker(QObject):
    progress = pyqtSignal(int, int, str)
    form_done = pyqtSignal(int, dict)
    finished = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, indexed_forms: List[tuple[int, Dict[str, Any]]]):
        super().__init__()
        self._items = [(idx, dict(f)) for idx, f in indexed_forms]

    def run(self):
        try:
            total_selected = len(self._items)
            total_steps = total_selected + 1
            step = 0
            self.progress.emit(step, total_steps, "Iniciando…")

            for pos, (orig_idx, form) in enumerate(self._items, start=1):
                # If get_form_id raises (e.g., chromedriver missing or init failed),
                # the outer except will catch and emit failed → UI popup.
                updated = get_form_id(form)
                self._items[pos - 1] = (orig_idx, updated)
                step += 1
                self.form_done.emit(orig_idx, updated)
                self.progress.emit(step, total_steps, f"Formulario {pos} de {total_selected} completado")

            forms_to_save = [f for _, f in self._items]
            statuses = save_form_ids(forms_to_save)
            step += 1
            self.progress.emit(step, total_steps, "Guardado en Google Sheets completado")
            self.finished.emit(statuses)

        except Exception as e:
            # EVERYTHING funnels here → UI will show a popup
            self.failed.emit(str(e))


# -------------------- Main Window --------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AGENCIA DE VIAJES - Formatos de Comisión")
        self.resize(1200, 720)
        self.setStatusBar(QStatusBar(self))

        self.forms: List[Dict[str, Any]] = []
        self.current_index: int | None = None

        # Top action buttons
        self.btn_fetch = QPushButton("Obtener formularios de comisión")
        self.btn_fetch.clicked.connect(self.on_fetch_clicked)

        self.btn_upload = QPushButton("Subir formatos")
        self.btn_upload.clicked.connect(self.on_upload_clicked)
        self.btn_upload.setEnabled(False)

        self.btn_save = QPushButton("Guardar cambios")
        self.btn_save.clicked.connect(self.on_save_clicked)
        self.btn_save.setEnabled(False)

        # Progress bar
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setTextVisible(True)
        self.progress.setMinimum(0)
        self.progress.setMaximum(100)
        self.progress.setFormat("Progreso: %v/%m")

        # Left panel
        self.left_scroll = QScrollArea()
        self.left_scroll.setWidgetResizable(True)
        self.left_container = QWidget()
        self.left_layout = QVBoxLayout(self.left_container)
        self.left_layout.setContentsMargins(8, 8, 8, 8)
        self.left_layout.setSpacing(6)
        self.left_scroll.setWidget(self.left_container)

        # Left buttons styling: left-aligned text
        self.left_container.setStyleSheet("QPushButton { text-align: left; padding-left: 8px; }")

        # Right panel
        self.right_panel = QWidget()
        self.right_layout = QVBoxLayout(self.right_panel)
        self.right_layout.setContentsMargins(8, 8, 8, 8)
        self.right_layout.setSpacing(10)

        self.client_group = QGroupBox("Datos del cliente")
        self.client_form = QFormLayout()
        self.client_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.client_group.setLayout(self.client_form)

        self.components_group = QGroupBox("Componentes")
        comp_group_layout = QVBoxLayout(self.components_group)
        self.components_scroll = QScrollArea()
        self.components_scroll.setWidgetResizable(True)
        self.components_container = QWidget()
        self.components_layout = QVBoxLayout(self.components_container)
        self.components_layout.setContentsMargins(8, 8, 8, 8)
        self.components_layout.setSpacing(10)
        self.components_scroll.setWidget(self.components_container)
        comp_group_layout.addWidget(self.components_scroll)

        self.right_layout.addWidget(self.client_group, 1)
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        self.right_layout.addWidget(sep)
        self.right_layout.addWidget(self.components_group, 4)
        self.right_layout.addStretch(1)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.left_scroll)
        splitter.addWidget(self.right_panel)
        splitter.setSizes([360, 840])

        root = QWidget()
        v = QVBoxLayout(root)
        topbar = QHBoxLayout()
        topbar.addWidget(self.btn_fetch)
        topbar.addWidget(self.btn_upload)
        topbar.addWidget(self.progress)
        topbar.addStretch(1)
        topbar.addWidget(self.btn_save)

        v.addLayout(topbar)
        v.addWidget(splitter)
        self.setCentralWidget(root)

        # References
        self._form_row_widgets: List[QWidget] = []
        self._form_buttons: List[QPushButton] = []
        self._form_checks: List[QCheckBox] = []
        self._master_check: QCheckBox | None = None

        self._form_name_edit: QLineEdit | None = None
        self._client_edits: dict[str, QLineEdit] = {}
        self._component_edits: list[dict[str, QLineEdit]] = []

        self._thread: QThread | None = None
        self._worker: UploadWorker | None = None

    # -------------------- Actions --------------------
    def on_fetch_clicked(self):
        self.btn_fetch.setEnabled(False)
        self.btn_fetch.setText("Obteniendo…")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.forms = get_commission_forms_data()["forms"]
            self.populate_form_name_buttons(self.forms)
            count = len(self.forms)
            self.statusBar().showMessage(f"Se cargaron {count} formulario(s).", 6000)
            if self.forms:
                self.show_form(0)
                self.btn_upload.setEnabled(True)
                self.btn_save.setEnabled(True)
            else:
                self.btn_upload.setEnabled(False)
                self.btn_save.setEnabled(False)
        except Exception as e:
            self.statusBar().showMessage(f"Error al obtener formularios: {e}", 8000)
        finally:
            QApplication.restoreOverrideCursor()
            self.btn_fetch.setEnabled(True)
            self.btn_fetch.setText("Obtener formularios de comisión")

    def on_upload_clicked(self):
        if not self.forms:
            self.statusBar().showMessage("No hay formularios para subir.", 6000)
            return

        selected = [i for i, cb in enumerate(self._form_checks) if cb.isChecked()]
        if not selected:
            self.statusBar().showMessage("Selecciona al menos un formulario.", 6000)
            return

        if self.current_index is not None:
            self._commit_current_form()

        self.btn_upload.setEnabled(False)
        self.btn_fetch.setEnabled(False)
        self.btn_save.setEnabled(False)
        self.progress.setVisible(True)

        total_steps = len(selected) + 1
        self.progress.setRange(0, total_steps)
        self.progress.setValue(0)
        self.progress.setFormat("Progreso: %v/%m")

        indexed_forms = [(i, self.forms[i]) for i in selected]

        self._thread = QThread()
        self._worker = UploadWorker(indexed_forms)
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_upload_progress)
        self._worker.form_done.connect(self._on_upload_form_done)
        self._worker.finished.connect(self._on_upload_finished)
        self._worker.failed.connect(self._on_upload_failed)
        self._worker.finished.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)

        self._thread.start()
        self.statusBar().showMessage("Subiendo formatos…", 4000)

    def _on_upload_progress(self, current: int, total: int, message: str):
        self.progress.setRange(0, total)
        self.progress.setValue(current)
        self.progress.setFormat(f"{message}  (%v/%m)")

    def _on_upload_form_done(self, index: int, updated_form: dict):
        if 0 <= index < len(self.forms):
            self.forms[index] = updated_form
            if self.current_index == index:
                self.show_form(index)

    def _on_upload_finished(self, statuses: list):
        ok = sum(1 for s in statuses if s)
        total = len(statuses)
        self.statusBar().showMessage(f"Subida completada: {ok}/{total} guardados correctamente.", 8000)
        self.btn_upload.setEnabled(True)
        self.btn_fetch.setEnabled(True)
        self.btn_save.setEnabled(True)
        self.progress.setFormat("Completado (%v/%m)")

    def _on_upload_failed(self, message: str):
        self.statusBar().showMessage(f"Error durante la subida: {message}", 8000)

        m = QMessageBox(self)
        m.setIcon(QMessageBox.Icon.Critical)
        m.setWindowTitle("Error")
        m.setText("No se pudo ejecutar el navegador.")
        m.setInformativeText(message)
        m.setStandardButtons(QMessageBox.StandardButton.Ok)
        m.exec()

        self.btn_upload.setEnabled(True)
        self.btn_fetch.setEnabled(True)
        self.btn_save.setEnabled(True)
        self.progress.setVisible(False)
        self._upload_running = False

    def _cleanup_thread(self):
        self._worker = None
        self._thread = None

    def on_save_clicked(self):
        if self.current_index is None or not (0 <= self.current_index < len(self.forms)):
            self.statusBar().showMessage("No hay formulario seleccionado.", 6000)
            return
        self._commit_current_form()
        name = self.forms[self.current_index].get("form_name", "(sin nombre)")
        self.statusBar().showMessage(f"Cambios guardados en memoria para: {name}", 6000)

    # -------------------- Left list rendering --------------------
    def populate_form_name_buttons(self, forms: List[Dict[str, Any]]):
        self.clear_layout(self.left_layout)
        self._form_row_widgets = []
        self._form_buttons = []
        self._form_checks = []
        self._master_check = None

        if not forms:
            self.left_layout.addWidget(QLabel("No se encontraron formularios."))
            self.left_layout.addStretch(1)
            return

        # --- Master checkbox row ---
        master_row = QWidget()
        master_layout = QHBoxLayout(master_row)
        master_layout.setContentsMargins(0, 0, 0, 0)
        master_layout.setSpacing(6)

        self._master_check = QCheckBox("Seleccionar todo")
        self._master_check.setTristate(True)  # show partially-checked state when mixed
        self._master_check.stateChanged.connect(self._on_master_check_changed)

        master_layout.addWidget(self._master_check)
        master_layout.addStretch(1)
        self.left_layout.addWidget(master_row)

        # --- One row per form: [Expanding left-aligned button] [checkbox] ---
        for idx, form in enumerate(forms):
            name = form.get("form_name", "(unnamed)")

            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(6)

            btn = QPushButton(name)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setMinimumHeight(34)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.clicked.connect(partial(self.show_form, idx))

            cb = QCheckBox()
            cb.setToolTip("Seleccionar este formulario")
            cb.stateChanged.connect(self._update_master_checkbox_state)

            row_layout.addWidget(btn, 1)
            row_layout.addWidget(cb, 0, alignment=Qt.AlignmentFlag.AlignRight)

            self.left_layout.addWidget(row)
            self._form_row_widgets.append(row)
            self._form_buttons.append(btn)
            self._form_checks.append(cb)

        self.left_layout.addStretch(1)
        # Ensure initial master state is unchecked
        self._set_master_state_from_children()

    # --- Master checkbox handlers ---
    def _on_master_check_changed(self, state: int):
        # Only react to fully-checked or fully-unchecked by toggling all children.
        if state not in (Qt.CheckState.Checked.value, Qt.CheckState.Unchecked.value):
            return
        check_all = (state == Qt.CheckState.Checked.value)
        for cb in self._form_checks:
            # Block signal to avoid recursive updates while we change them en masse
            old = cb.blockSignals(True)
            cb.setChecked(check_all)
            cb.blockSignals(old)
        # After mass update, set the correct final state explicitly
        self._set_master_state_from_children()

    def _update_master_checkbox_state(self, _state: int):
        # Called when any child checkbox changes; recompute master state
        self._set_master_state_from_children()

    def _set_master_state_from_children(self):
        if self._master_check is None:
            return
        total = len(self._form_checks)
        checked = sum(1 for cb in self._form_checks if cb.isChecked())
        old = self._master_check.blockSignals(True)
        if checked == 0:
            self._master_check.setCheckState(Qt.CheckState.Unchecked)
        elif checked == total:
            self._master_check.setCheckState(Qt.CheckState.Checked)
        else:
            self._master_check.setCheckState(Qt.CheckState.PartiallyChecked)
        self._master_check.blockSignals(old)

    # -------------------- Detail builders --------------------
    def show_form(self, index: int):
        if not (0 <= index < len(self.forms)):
            return
        self.current_index = index
        form = self.forms[index]
        self.build_client_block(form)
        self.build_components_block(form)
        self.statusBar().showMessage(f"Mostrando: {form.get('form_name', '(unnamed)')}", 4000)

    def build_client_block(self, form: Dict[str, Any]):
        while self.client_form.rowCount():
            self.client_form.removeRow(0)
        self._client_edits.clear()
        self._form_name_edit = None

        form_name = form.get("form_name", "")
        self._form_name_edit = QLineEdit(str(form_name))
        self._form_name_edit.textChanged.connect(self.on_form_name_changed)
        self.client_form.addRow("Nombre del formulario:", self._form_name_edit)

        client = form.get("client_data", {}) or {}
        fields = [("first_name", "Nombre"),
                  ("last_name", "Apellidos"),
                  ("email", "Correo"),
                  ("phone", "Teléfono")]

        for key, label_text in fields:
            edit = QLineEdit(str(client.get(key, "")))
            edit.textChanged.connect(partial(self.on_client_field_changed, key))
            self._client_edits[key] = edit
            self.client_form.addRow(label_text + ":", edit)

    def build_components_block(self, form: Dict[str, Any]):
        self.clear_layout(self.components_layout)
        self._component_edits.clear()

        components = form.get("components", []) or []
        if not components:
            self.components_layout.addWidget(QLabel("Sin componentes."))
            self.components_layout.addStretch(1)
            return

        for i, comp in enumerate(components):
            group = QGroupBox(f"Componente {i+1} — Tipo: {comp.get('type','')}")
            form_layout = QFormLayout()
            form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

            keys = list(comp.keys())
            ordered = [k for k in PREFERRED_ORDER if k in keys] + [k for k in keys if k not in PREFERRED_ORDER]

            edit_map: dict[str, QLineEdit] = {}
            for key in ordered:
                value = "" if comp.get(key) is None else str(comp.get(key))
                label_text = pretty_spanish(key)
                edit = QLineEdit(value)
                edit.textChanged.connect(partial(self.on_component_field_changed, i, key))
                edit_map[key] = edit
                form_layout.addRow(label_text + ":", edit)

            group.setLayout(form_layout)
            self._component_edits.append(edit_map)
            self.components_layout.addWidget(group)

        self.components_layout.addStretch(1)

    # -------------------- Model Updates --------------------
    def on_form_name_changed(self, text: str):
        if self.current_index is None:
            return
        self.forms[self.current_index]["form_name"] = text
        if 0 <= self.current_index < len(self._form_buttons):
            self._form_buttons[self.current_index].setText(text or "(unnamed)")

    def on_client_field_changed(self, key: str, text: str):
        if self.current_index is None:
            return
        self.forms[self.current_index].setdefault("client_data", {})
        self.forms[self.current_index]["client_data"][key] = text

    def on_component_field_changed(self, comp_index: int, key: str, text: str):
        if self.current_index is None:
            return
        comps = self.forms[self.current_index].setdefault("components", [])
        if 0 <= comp_index < len(comps):
            comps[comp_index][key] = text

    def _commit_current_form(self):
        if self.current_index is None:
            return
        form = self.forms[self.current_index]
        if self._form_name_edit is not None:
            form["form_name"] = self._form_name_edit.text()
        client = form.setdefault("client_data", {})
        for key, edit in self._client_edits.items():
            client[key] = edit.text()
        comps = form.setdefault("components", [])
        for i, edit_map in enumerate(self._component_edits):
            if i >= len(comps):
                comps.append({})
            for key, edit in edit_map.items():
                comps[i][key] = edit.text()

    # -------------------- Utilities --------------------
    def clear_layout(self, layout: QVBoxLayout):
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()


# -------------------- Entry Point --------------------
def main():
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
