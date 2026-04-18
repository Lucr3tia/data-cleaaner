from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QInputDialog,
    QSpinBox,
    QVBoxLayout,
)

from ...services.restoration_metrics import RestorationMetricsEvaluator
from ...styles import get_dark_palette, get_stylesheet


def apply_widget_theme(widget, parent=None):
    if parent is not None:
        widget.setPalette(parent.palette())
        parent_stylesheet = parent.styleSheet() if hasattr(parent, "styleSheet") else ""
        widget.setStyleSheet(parent_stylesheet or get_stylesheet())
    else:
        widget.setPalette(get_dark_palette())
        widget.setStyleSheet(get_stylesheet())


def _remove_context_help_button(widget):
    widget.setWindowFlags(widget.windowFlags() & ~Qt.WindowContextHelpButtonHint)


class ThemedDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        _remove_context_help_button(self)
        self.apply_dark_theme()

    def apply_dark_theme(self):
        apply_widget_theme(self, self.parentWidget())


class ThemedInputDialog(QInputDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        _remove_context_help_button(self)
        apply_widget_theme(self, parent)


def themed_get_item(parent, title, label, items, current=0, editable=False):
    dialog = ThemedInputDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setComboBoxItems([str(item) for item in items])
    dialog.setTextValue(str(items[current]) if items and 0 <= current < len(items) else "")
    dialog.setComboBoxEditable(bool(editable))
    if dialog.exec_() == QDialog.Accepted:
        return dialog.textValue(), True
    return "", False


def themed_get_int(parent, title, label, value=0, minimum=0, maximum=2147483647, step=1):
    dialog = ThemedInputDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setInputMode(QInputDialog.IntInput)
    dialog.setIntRange(int(minimum), int(maximum))
    dialog.setIntStep(int(step))
    dialog.setIntValue(int(value))
    if dialog.exec_() == QDialog.Accepted:
        return dialog.intValue(), True
    return int(value), False


def create_themed_file_dialog(
    parent=None,
    caption="",
    directory="",
    name_filter="",
    *,
    accept_mode=QFileDialog.AcceptOpen,
    file_mode=QFileDialog.AnyFile,
    selected_filter=None,
    selected_file="",
    show_dirs_only=False,
):
    dialog = QFileDialog(parent, caption, directory, name_filter)
    dialog.setAcceptMode(accept_mode)
    dialog.setFileMode(file_mode)
    dialog.setOption(QFileDialog.DontUseNativeDialog, True)
    if show_dirs_only:
        dialog.setOption(QFileDialog.ShowDirsOnly, True)
    _remove_context_help_button(dialog)
    apply_widget_theme(dialog, parent)
    if selected_filter:
        dialog.selectNameFilter(selected_filter)
    if selected_file:
        dialog.selectFile(selected_file)
    return dialog


def themed_get_open_file_name(parent, caption, directory="", name_filter=""):
    options = QFileDialog.Options()
    return QFileDialog.getOpenFileName(
        parent,
        caption,
        directory,
        name_filter,
        options=options,
    )


def themed_get_save_file_name(parent, caption, directory="", name_filter="", selected_filter=None):
    dialog = create_themed_file_dialog(
        parent,
        caption,
        directory,
        name_filter,
        accept_mode=QFileDialog.AcceptSave,
        file_mode=QFileDialog.AnyFile,
        selected_filter=selected_filter,
        selected_file=directory,
    )
    if dialog.exec_() == QDialog.Accepted:
        selected_files = dialog.selectedFiles()
        if selected_files:
            return selected_files[0], dialog.selectedNameFilter()
    return "", ""


def native_get_save_file_name(parent, caption, directory="", name_filter="", selected_filter=None):
    options = QFileDialog.Options()
    return QFileDialog.getSaveFileName(
        parent,
        caption,
        directory,
        name_filter,
        selected_filter or "",
        options=options,
    )


def themed_get_existing_directory(parent, caption, directory=""):
    options = QFileDialog.Options()
    return QFileDialog.getExistingDirectory(
        parent,
        caption,
        directory,
        options=options,
    )


class MovingMedianDialog(ThemedDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Скользящая медиана")
        self.setModal(True)
        self.resize(320, 120)

        self.window_spin = QSpinBox()
        self.window_spin.setMinimum(1)
        self.window_spin.setMaximum(9999)
        self.window_spin.setSingleStep(2)
        self.window_spin.setValue(3)

        form_layout = QFormLayout()
        form_layout.addRow("Размер окна:", self.window_spin)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.button(QDialogButtonBox.Ok).setText("Запуск")
        button_box.button(QDialogButtonBox.Cancel).setText("Отмена")
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)

        main_layout = QVBoxLayout(self)
        main_layout.addLayout(form_layout)
        main_layout.addWidget(button_box)

    def get_params(self):
        window_size = self.window_spin.value()
        if window_size % 2 == 0:
            window_size += 1
        return {"window_size": window_size}


class PolynomialInterpolationDialog(ThemedDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Полиномиальная интерполяция")
        self.setModal(True)
        self.resize(360, 140)

        self.degree_spin = QSpinBox()
        self.degree_spin.setMinimum(2)
        self.degree_spin.setMaximum(10)
        self.degree_spin.setSingleStep(1)
        self.degree_spin.setValue(2)

        form_layout = QFormLayout()
        form_layout.addRow("Степень полинома:", self.degree_spin)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.button(QDialogButtonBox.Ok).setText("Запуск")
        button_box.button(QDialogButtonBox.Cancel).setText("Отмена")
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)

        main_layout = QVBoxLayout(self)
        main_layout.addLayout(form_layout)
        main_layout.addWidget(button_box)

    def get_params(self):
        return {"degree": self.degree_spin.value()}


class EvaluationSettingsDialog(ThemedDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Оценка качества восстановления")
        self.setModal(True)
        self.resize(420, 190)

        self.scenario_combo = QComboBox()
        for key, label in RestorationMetricsEvaluator.get_available_scenarios(include_all=True):
            self.scenario_combo.addItem(label, key)

        self.hidden_percent_spin = QSpinBox()
        self.hidden_percent_spin.setRange(5, 50)
        self.hidden_percent_spin.setSingleStep(1)
        self.hidden_percent_spin.setValue(10)
        self.hidden_percent_spin.setSuffix(" %")

        self.runs_spin = QSpinBox()
        self.runs_spin.setRange(1, 100)
        self.runs_spin.setSingleStep(1)
        self.runs_spin.setValue(5)

        form_layout = QFormLayout()
        form_layout.addRow("Сценарий:", self.scenario_combo)
        form_layout.addRow("Скрыть корректных точек:", self.hidden_percent_spin)
        form_layout.addRow("Количество прогонов:", self.runs_spin)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.button(QDialogButtonBox.Ok).setText("Запуск")
        button_box.button(QDialogButtonBox.Cancel).setText("Отмена")
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)

        main_layout = QVBoxLayout(self)
        main_layout.addLayout(form_layout)
        main_layout.addWidget(button_box)

    def get_settings(self):
        return {
            "scenario_key": str(self.scenario_combo.currentData() or RestorationMetricsEvaluator.SCENARIO_ALL),
            "hidden_percent": int(self.hidden_percent_spin.value()),
            "runs": int(self.runs_spin.value()),
        }
