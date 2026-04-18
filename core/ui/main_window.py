from pathlib import Path
import tempfile

import numpy as np
import pandas as pd
import pyqtgraph as pg
from pyqtgraph.exporters import ImageExporter
from PyQt5.QtCore import QDir, Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QAction,
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileSystemModel,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from ..constants import APP_TITLE, RESULTS_DIALOG_HEIGHT, RESULTS_DIALOG_WIDTH
from ..processing.method_selector import AutoMethodSelector
from ..processing.preprocessing import DataPreprocessor
from ..services.data_loader import DataLoader
from ..services.file_saver import FileSaver
from ..services.processing_service import ProcessingService
from ..services.report_exporter import PdfReportExporter
from ..services.restoration_metrics import RestorationMetricsEvaluator
from ..styles import PLOT_STYLE, THEME, apply_plot_style, get_dark_palette, get_stylesheet
from ..utils.formatting import format_series_index_for_display
from .dialogs.processing_dialogs import (
    EvaluationSettingsDialog,
    MovingMedianDialog,
    PolynomialInterpolationDialog,
    ThemedDialog,
    native_get_save_file_name,
    themed_get_existing_directory,
    themed_get_open_file_name,
)
from .dialogs.results_dialogs import MetricsResultsDialog, OutlierSettingsDialog, build_metrics_chart_variants
from .plotting import HoverScatterPlotItem, apply_plot_widget_theme


def _get_matplotlib_pyplot():
    try:
        import matplotlib
        if hasattr(matplotlib, "use"):
            try:
                matplotlib.use("Agg")
            except Exception:
                pass
        import matplotlib.pyplot as plt
        return plt
    except Exception as error:
        raise RuntimeError(
            "Matplotlib недоступен. Приложение может работать без него, "            "но экспорт графиков в PDF сейчас недоступен. "            "Установите matplotlib или переустановите зависимости проекта."
        ) from error


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.data_loader = DataLoader()
        self.file_saver = FileSaver()
        self.preprocessor = DataPreprocessor()
        self.metrics_evaluator = RestorationMetricsEvaluator()
        self.processing_service = ProcessingService()
        self.report_exporter = PdfReportExporter()

        self.current_data = None
        self.original_data = None
        self.current_file_path = None
        self.current_content_type = "csv"
        self.hover_label = None
        self.last_metrics_report = None
        self.data_history = []
        self.redo_history = []
        self.max_history_size = 20
        self.undo_action = None
        self.redo_action = None
        self.export_report_action = None

        self.analysis_stats = {
            "missing_count": 0,
            "outlier_count": 0,
            "outlier_mask": np.array([], dtype=bool),
            "valid_mask": np.array([], dtype=bool),
        }

        self.original_analysis_stats = {
            "missing_count": 0,
            "outlier_count": 0,
            "outlier_mask": np.array([], dtype=bool),
            "valid_mask": np.array([], dtype=bool),
        }

        self.graph_mode_combo = None
        self.current_graph_mode = "После обработки"
        self.graph_mode_actions = {}
        self.outlier_method_combo = None
        self.outlier_threshold_spin = None
        self.folder_model = None
        self.file_tree = None
        self.current_folder_path = None
        self.folder_path_label = None
        self.file_explorer_stack = None
        self.file_explorer_placeholder = None
        self.info_group = None
        self.graph_group = None
        self.data_group = None
        self.data_sidebar_widget = None
        self.graph_controls_widget = None
        self.image_scroll_area = None
        self.image_label = None
        self.window_title_label = None
        self.window_subtitle_label = None
        self.file_badge_label = None
        self.folder_path_label = None
        self.graph_title_label = None
        self.graph_mode_combo = None
        self.stat_card_values = {}

        self.init_ui()
        self._update_export_report_action_state()
        self._sync_outlier_parameter_control()
        self.apply_dark_theme()

    def apply_dark_theme(self):
        self.setPalette(get_dark_palette())
        self.setStyleSheet(get_stylesheet())
        apply_plot_style()

    def init_ui(self):
        self.setWindowTitle(APP_TITLE)
        self.setGeometry(100, 100, 1440, 920)

        self.create_menu_bar()

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Готов к работе")

        central_widget = QWidget()
        central_widget.setObjectName("CentralCanvas")
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(18, 18, 18, 14)
        layout.setSpacing(14)

        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.setChildrenCollapsible(False)
        main_splitter.setHandleWidth(12)
        main_splitter.setObjectName("WorkspaceSplitter")

        sidebar_widget = QWidget()
        sidebar_widget.setObjectName("SidebarPanel")
        sidebar_layout = QVBoxLayout(sidebar_widget)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(12)

        folder_group = QGroupBox("Папка")
        folder_layout = QVBoxLayout()
        folder_layout.setContentsMargins(10, 8, 10, 10)
        folder_layout.setSpacing(10)

        self.folder_path_label = QLabel("")
        self.folder_path_label.setObjectName("FolderPathLabel")
        self.folder_path_label.setWordWrap(True)
        self.folder_path_label.hide()
        folder_layout.addWidget(self.folder_path_label)

        self.file_explorer_stack = QStackedWidget()
        self.file_explorer_stack.setObjectName("FileExplorerStack")

        self.file_explorer_placeholder = QWidget()
        self.file_explorer_placeholder.setObjectName("FileExplorerPlaceholder")
        placeholder_layout = QVBoxLayout(self.file_explorer_placeholder)
        placeholder_layout.setContentsMargins(18, 18, 18, 18)
        placeholder_layout.setSpacing(0)
        placeholder_layout.addStretch(1)
        self.open_folder_placeholder_button = QPushButton("Открыть папку")
        self.open_folder_placeholder_button.setObjectName("FileDropPlaceholder")
        self.open_folder_placeholder_button.clicked.connect(self.open_folder)
        placeholder_layout.addWidget(self.open_folder_placeholder_button, 0, Qt.AlignCenter)
        placeholder_layout.addStretch(1)

        self.folder_model = QFileSystemModel(self)
        self.folder_model.setFilter(QDir.AllDirs | QDir.Files | QDir.NoDotAndDotDot)
        self.folder_model.setRootPath("")

        self.file_tree = QTreeView()
        self.file_tree.setObjectName("FileTree")
        self.file_tree.setModel(self.folder_model)
        self.file_tree.setHeaderHidden(True)
        self.file_tree.setAnimated(True)
        self.file_tree.setIndentation(16)
        self.file_tree.setUniformRowHeights(True)
        self.file_tree.doubleClicked.connect(self.on_file_tree_double_clicked)
        self.file_tree.setEditTriggers(QAbstractItemView.NoEditTriggers)

        self.file_explorer_stack.addWidget(self.file_explorer_placeholder)
        self.file_explorer_stack.addWidget(self.file_tree)
        self.file_explorer_stack.setCurrentWidget(self.file_explorer_placeholder)
        folder_layout.addWidget(self.file_explorer_stack, 1)

        folder_group.setLayout(folder_layout)
        sidebar_layout.addWidget(folder_group, 1)

        content_widget = QWidget()
        content_widget.setObjectName("ContentPanel")
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(14)

        stats_widget = QWidget()
        stats_layout = QHBoxLayout(stats_widget)
        stats_layout.setContentsMargins(0, 0, 0, 0)
        stats_layout.setSpacing(12)
        for key, title in [("total", "Всего точек"), ("missing", "Пропуски"), ("outliers", "Выбросы")]:
            card = QWidget()
            card.setObjectName("StatCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 14, 16, 14)
            card_layout.setSpacing(2)
            value_label = QLabel("—")
            value_label.setObjectName("StatValueLabel")
            caption_label = QLabel(title)
            caption_label.setObjectName("StatCaptionLabel")
            caption_label.setWordWrap(True)
            card_layout.addWidget(value_label)
            card_layout.addWidget(caption_label)
            stats_layout.addWidget(card, 1)
            self.stat_card_values[key] = value_label
        content_layout.addWidget(stats_widget)

        self.info_group = None
        self.info_label = QLabel("Нет данных")
        self.info_label.setObjectName("InfoLabel")
        self.info_label.setWordWrap(True)
        self.info_label.setTextFormat(Qt.RichText)
        self.info_label.setVisible(False)

        self.graph_group = QGroupBox("График")
        graph_layout = QVBoxLayout()
        graph_layout.setContentsMargins(8, 8, 8, 8)
        graph_layout.setSpacing(10)

        self.graph_controls_widget = QWidget()
        self.graph_controls_widget.setObjectName("GraphControlsPanel")
        graph_top_layout = QHBoxLayout(self.graph_controls_widget)
        graph_top_layout.setContentsMargins(0, 0, 0, 0)
        graph_top_layout.setSpacing(8)

        self.graph_title_label = None
        graph_top_layout.addStretch(1)

        self.graph_mode_combo = QComboBox()
        self.graph_mode_combo.setObjectName("CompactModeCombo")
        self.graph_mode_combo.addItems(["После обработки", "До обработки", "Сравнение"])
        self.graph_mode_combo.currentTextChanged.connect(self.set_graph_mode)
        graph_top_layout.addWidget(self.graph_mode_combo, 0, Qt.AlignRight)

        graph_layout.addWidget(self.graph_controls_widget)

        self.graph_widget = pg.PlotWidget()
        apply_plot_widget_theme(self.graph_widget)
        self.graph_widget.setMinimumHeight(520)
        self.graph_widget.setLabel("left", "Значение", color=PLOT_STYLE["label_color"])
        self.graph_widget.setLabel("bottom", "Индекс", color=PLOT_STYLE["label_color"])
        self.graph_widget.setTitle("Временной ряд", color=PLOT_STYLE["label_color"], size="12pt")
        self.graph_widget.showGrid(x=True, y=True, alpha=0.16)
        graph_layout.addWidget(self.graph_widget, 1)

        self.image_label = QLabel("Предпросмотр изображения")
        self.image_label.setObjectName("ImagePreviewLabel")
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setWordWrap(True)
        self.image_scroll_area = QScrollArea()
        self.image_scroll_area.setWidgetResizable(True)
        self.image_scroll_area.setWidget(self.image_label)
        self.image_scroll_area.setVisible(False)
        graph_layout.addWidget(self.image_scroll_area, 1)

        self.graph_group.setLayout(graph_layout)
        content_layout.addWidget(self.graph_group, 1)

        self.data_sidebar_widget = QWidget()
        self.data_sidebar_widget.setObjectName("DataSidebarPanel")
        data_sidebar_layout = QVBoxLayout(self.data_sidebar_widget)
        data_sidebar_layout.setContentsMargins(0, 0, 0, 0)
        data_sidebar_layout.setSpacing(0)

        self.data_group = QGroupBox("Таблица данных")
        data_layout = QVBoxLayout()
        data_layout.setContentsMargins(8, 8, 8, 8)
        data_layout.setSpacing(8)
        self.table = QTableWidget()
        self.table.setObjectName("DataTable")
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setWordWrap(False)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        data_layout.addWidget(self.table)
        self.data_group.setLayout(data_layout)
        data_sidebar_layout.addWidget(self.data_group, 1)

        main_splitter.addWidget(sidebar_widget)
        main_splitter.addWidget(content_widget)
        main_splitter.addWidget(self.data_sidebar_widget)
        main_splitter.setStretchFactor(0, 0)
        main_splitter.setStretchFactor(1, 1)
        main_splitter.setStretchFactor(2, 0)
        main_splitter.setSizes([300, 860, 340])

        layout.addWidget(main_splitter, 1)

        self._update_stat_cards()


    def _update_file_badge(self, text=None):
        if self.file_badge_label is None:
            return
        if text is None:
            if self.current_file_path:
                text = Path(self.current_file_path).name
            else:
                text = "Нет активного файла"
        self.file_badge_label.setText(str(text))

    def _set_stat_card_value(self, key, value):
        label = (self.stat_card_values or {}).get(key)
        if label is not None:
            label.setText(str(value))

    def _update_stat_cards(self):
        if self.current_data is None:
            self._set_stat_card_value("total", "—")
            self._set_stat_card_value("missing", "—")
            self._set_stat_card_value("outliers", "—")
            return

        total_points = len(self.current_data)
        missing = int(self.analysis_stats.get("missing_count", 0))
        outliers = int(self.analysis_stats.get("outlier_count", 0))

        self._set_stat_card_value("total", total_points)
        self._set_stat_card_value("missing", missing)
        self._set_stat_card_value("outliers", outliers)

    def _empty_stats(self):
        return {
            "missing_count": 0,
            "outlier_count": 0,
            "outlier_mask": np.array([], dtype=bool),
            "valid_mask": np.array([], dtype=bool),
        }

    def _save_current_session(self):
        return

    def _show_csv_workspace(self):
        if self.info_group is not None:
            self.info_group.setVisible(True)
        if self.graph_controls_widget is not None:
            self.graph_controls_widget.setVisible(True)
        if self.graph_title_label is not None:
            self.graph_title_label.setText(self.get_selected_graph_mode())
        if self.graph_widget is not None:
            self.graph_widget.setVisible(True)
        if self.image_scroll_area is not None:
            self.image_scroll_area.setVisible(False)
        if self.data_group is not None:
            self.data_group.setVisible(True)
        if self.data_sidebar_widget is not None:
            self.data_sidebar_widget.setVisible(True)
        if self.graph_group is not None:
            self.graph_group.setTitle("Визуализация временного ряда")

    def _show_image_workspace(self, image_path):
        if self.info_group is not None:
            self.info_group.setVisible(True)
        if self.graph_controls_widget is not None:
            self.graph_controls_widget.setVisible(False)
        if self.graph_title_label is not None:
            self.graph_title_label.setText("Изображение")
        if self.graph_widget is not None:
            self.graph_widget.setVisible(False)
            self.graph_widget.clear()
        if self.image_scroll_area is not None:
            self.image_scroll_area.setVisible(True)
        if self.data_group is not None:
            self.data_group.setVisible(False)
        if self.data_sidebar_widget is not None:
            self.data_sidebar_widget.setVisible(False)
        if self.graph_group is not None:
            self.graph_group.setTitle("Изображение")

        pixmap = QPixmap(str(image_path))
        if pixmap.isNull():
            self.info_label.setText(f"<b>PNG:</b> {Path(image_path).name}<br><span style='color:{THEME['text_muted']};'>Не удалось открыть изображение</span>")
            if self.image_label is not None:
                self.image_label.setText("Не удалось открыть изображение")
                self.image_label.setPixmap(QPixmap())
            self._update_stat_cards()
            self._update_file_badge(Path(image_path).name)
            return

        self.info_label.setText(f"<b>PNG:</b> {Path(image_path).name}<br><span style='color:{THEME['text_muted']};'>Размер: {pixmap.width()} × {pixmap.height()}</span>")
        if self.image_label is not None:
            self.image_label.setPixmap(pixmap)
            self.image_label.setText("")
            self.image_label.adjustSize()

    def _refresh_workspace_view(self):
        self._update_export_report_action_state()
        self._update_history_actions_state()

        is_png = bool(self.current_file_path and Path(self.current_file_path).suffix.lower() == ".png") or getattr(self, "current_content_type", "csv") == "image"

        if is_png and self.current_file_path:
            self._update_file_badge(Path(self.current_file_path).name)
            self._show_image_workspace(self.current_file_path)
            self.table.clear()
            self.table.setRowCount(0)
            self.table.setColumnCount(0)
            self.setWindowTitle(f"{APP_TITLE} — {Path(self.current_file_path).name}")
            return

        self._show_csv_workspace()

        if self.current_data is None:
            self.info_label.setText("Нет данных")
            self.table.clear()
            self.table.setRowCount(0)
            self.table.setColumnCount(0)
            self.graph_widget.clear()
            self.graph_widget.setLabel("left", "Значение", color=PLOT_STYLE["label_color"])
            self.graph_widget.setLabel("bottom", "Индекс", color=PLOT_STYLE["label_color"])
            self.graph_widget.setTitle("Временной ряд", color=PLOT_STYLE["label_color"], size="12pt")
            self.set_graph_mode("После обработки")
            self._update_file_badge("Файл не открыт")
            self._update_stat_cards()
            self.setWindowTitle(APP_TITLE)
            return

        self.display_data()
        self.show_data_info()
        self.plot_graph()
        file_name = Path(self.current_file_path).name if self.current_file_path else "Несохранённый файл"
        self._update_file_badge(file_name)
        self.setWindowTitle(f"{APP_TITLE} — {file_name}")

    def create_menu_bar(self):
        menubar = self.menuBar()

        file_menu = menubar.addMenu("Файл")

        open_action = QAction("Открыть файл", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.load_file)
        file_menu.addAction(open_action)

        open_folder_action = QAction("Открыть папку", self)
        open_folder_action.setShortcut("Ctrl+Shift+O")
        open_folder_action.triggered.connect(self.open_folder)
        file_menu.addAction(open_folder_action)

        save_action = QAction("Сохранить", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self.save_file)
        file_menu.addAction(save_action)

        save_as_action = QAction("Сохранить как", self)
        save_as_action.setShortcut("Ctrl+Shift+S")
        save_as_action.triggered.connect(self.save_file_as)
        file_menu.addAction(save_as_action)

        export_graph_action = QAction("Сохранить график", self)
        export_graph_action.triggered.connect(self.save_graph)
        file_menu.addAction(export_graph_action)

        self.export_report_action = QAction("Экспорт отчёта в PDF", self)
        self.export_report_action.setEnabled(True)
        self.export_report_action.triggered.connect(self.export_pdf_report)
        file_menu.addAction(self.export_report_action)

        file_menu.addSeparator()

        self.undo_action = QAction("Назад", self)
        self.undo_action.setShortcut("Ctrl+Z")
        self.undo_action.setEnabled(False)
        self.undo_action.triggered.connect(self.undo_last_change)
        file_menu.addAction(self.undo_action)

        self.redo_action = QAction("Вперёд", self)
        self.redo_action.setShortcut("Ctrl+Shift+Z")
        self.redo_action.setEnabled(False)
        self.redo_action.triggered.connect(self.redo_last_change)
        file_menu.addAction(self.redo_action)

        file_menu.addSeparator()

        exit_action = QAction("Выход", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        processing_menu = menubar.addMenu("Обработка")

        automatic_processing_action = QAction("Автоматическая обработка", self)
        automatic_processing_action.triggered.connect(self.apply_automatic_processing)
        processing_menu.addAction(automatic_processing_action)

        moving_median_action = QAction("Скользящая медиана", self)
        moving_median_action.triggered.connect(self.open_moving_median_dialog)
        processing_menu.addAction(moving_median_action)

        linear_interpolation_action = QAction("Линейная интерполяция", self)
        linear_interpolation_action.triggered.connect(self.apply_linear_interpolation)
        processing_menu.addAction(linear_interpolation_action)

        polynomial_interpolation_action = QAction("Полиномиальная интерполяция", self)
        polynomial_interpolation_action.triggered.connect(self.open_polynomial_interpolation_dialog)
        processing_menu.addAction(polynomial_interpolation_action)

        cubic_spline_action = QAction("Кубическая сплайн-интерполяция", self)
        cubic_spline_action.triggered.connect(self.apply_cubic_spline_interpolation)
        processing_menu.addAction(cubic_spline_action)

        evaluate_methods_action = QAction("Оценка качества восстановления", self)
        evaluate_methods_action.triggered.connect(self.evaluate_restoration_methods)
        processing_menu.addAction(evaluate_methods_action)

        settings_menu = menubar.addMenu("Настройки")

        outlier_settings_action = QAction("Поиск выбросов", self)
        outlier_settings_action.triggered.connect(self.open_outlier_settings_dialog)
        settings_menu.addAction(outlier_settings_action)


    def load_file(self):
        start_dir = self.current_folder_path or str(Path.home())
        file_path, _ = themed_get_open_file_name(
            self,
            "Выберите файл",
            start_dir,
            "Поддерживаемые файлы (*.csv *.xlsx *.xls *.png);;CSV files (*.csv);;Excel files (*.xlsx *.xls);;PNG files (*.png)",
        )

        if not file_path:
            return

        self._load_file_from_path(file_path)

    def _load_file_from_path(self, file_path):
        normalized_path = Path(file_path)
        if not normalized_path.exists() or normalized_path.is_dir():
            self.show_warning_message("Ошибка", "Выбранный путь не является файлом")
            return False

        suffix = normalized_path.suffix.lower()
        if suffix not in {".csv", ".xlsx", ".xls", ".png"}:
            self.show_warning_message("Ошибка", "Сейчас поддерживаются файлы CSV, Excel и PNG")
            return False

        pending_file_path = str(normalized_path)
        pending_folder_path = str(normalized_path.parent)
        self.last_metrics_report = None

        if suffix == ".png":
            self.current_content_type = "image"
            self.current_file_path = pending_file_path
            self.current_folder_path = pending_folder_path
            self.current_data = None
            self.original_data = None
            self.clear_history()
            self.analysis_stats = self._empty_stats()
            self.original_analysis_stats = self._empty_stats()
        else:
            success = self.data_loader.load(pending_file_path, parent=self)
            if not success:
                error_message = self.data_loader.get_last_error() or "Не удалось загрузить файл"
                if error_message != DataLoader.USER_CANCELLED_MESSAGE:
                    self.show_warning_message("Ошибка", error_message)
                    self.status_bar.showMessage(error_message, 5000)
                return False

            self.current_content_type = "csv"
            self.current_file_path = pending_file_path
            self.current_folder_path = pending_folder_path
            self.current_data = self.data_loader.get_data().copy(deep=True)
            self.original_data = self.current_data.copy(deep=True)
            self.clear_history()
            self._recalculate_analysis_stats()

        self.set_folder_root(pending_folder_path, select_path=pending_file_path)
        self._refresh_workspace_view()

        file_kind = "Изображение" if suffix == ".png" else "Табличный файл"
        self.status_bar.showMessage(f"{file_kind} загружен: {normalized_path.name}", 5000)
        return True

    def open_folder(self):
        start_dir = self.current_folder_path or str(Path.home())
        folder_path = themed_get_existing_directory(
            self,
            "Выберите папку с файлами",
            start_dir,
        )

        if not folder_path:
            return

        self.set_folder_root(folder_path)
        self.status_bar.showMessage(f"Открыта папка: {Path(folder_path).name}", 5000)

    def set_folder_root(self, folder_path, select_path=None):
        normalized_folder = Path(folder_path)
        if not normalized_folder.exists() or not normalized_folder.is_dir():
            return

        self.current_folder_path = str(normalized_folder)
        if self.folder_path_label is not None:
            self.folder_path_label.setText(f"Папка: {normalized_folder}")
            self.folder_path_label.show()
        if self.file_explorer_stack is not None and self.file_tree is not None:
            self.file_explorer_stack.setCurrentWidget(self.file_tree)

        if self.folder_model is None or self.file_tree is None:
            return

        root_index = self.folder_model.setRootPath(self.current_folder_path)
        self.file_tree.setRootIndex(root_index)

        for column in range(1, self.folder_model.columnCount()):
            self.file_tree.hideColumn(column)

        if select_path:
            selected_index = self.folder_model.index(str(Path(select_path)))
            if selected_index.isValid():
                self.file_tree.setCurrentIndex(selected_index)
                self.file_tree.scrollTo(selected_index)

    def on_file_tree_double_clicked(self, index):
        if self.folder_model is None or self.file_tree is None or not index.isValid():
            return

        file_path = self.folder_model.filePath(index)
        if not file_path:
            return

        target_path = Path(file_path)
        if target_path.is_dir():
            self.file_tree.setExpanded(index, not self.file_tree.isExpanded(index))
            return

        self._load_file_from_path(str(target_path))

    def save_file(self):
        if self.current_data is None:
            self.show_warning_message("Ошибка", "Нет данных для сохранения")
            return

        if not self.current_file_path:
            self.save_file_as()
            return

        try:
            success, saved_path = self.file_saver.save(self.current_data, self.current_file_path)
            if not success:
                raise ValueError("Не удалось сохранить файл")

            self.current_file_path = saved_path
            self.current_folder_path = str(Path(saved_path).parent)
            self.status_bar.showMessage(
                f"Сохранен файл: {Path(saved_path).name}",
                5000,
            )
            self.show_info_message("Успех", "Файл успешно сохранен")
        except Exception as error:
            self.show_error_message("Ошибка", f"Не удалось сохранить файл: {error}")

    def save_file_as(self):
        if self.current_data is None:
            self.show_warning_message("Ошибка", "Нет данных для сохранения")
            return

        file_path, _ = native_get_save_file_name(
            self,
            "Сохранить файл",
            self.current_file_path or "",
            "CSV files (*.csv);;Excel files (*.xlsx)",
        )

        if not file_path:
            return

        try:
            success, saved_path = self.file_saver.save_to_path(self.current_data, file_path)
            if not success or not saved_path:
                return

            self.current_file_path = saved_path
            self.current_folder_path = str(Path(saved_path).parent)
            file_name = Path(saved_path).name
            self.setWindowTitle(f"{APP_TITLE} — {file_name}")
            self.status_bar.showMessage(f"Сохранен файл: {file_name}", 5000)
            self.show_info_message("Успех", "Файл успешно сохранен")
        except Exception as error:
            self.show_error_message("Ошибка", f"Не удалось сохранить файл: {error}")

    def save_graph(self):
        if self.current_data is None:
            self.show_warning_message("Ошибка", "Нет графика для сохранения")
            return

        file_path, _ = native_get_save_file_name(
            self,
            "Сохранить график",
            "graph.png",
            "PNG files (*.png)",
        )

        if not file_path:
            return

        try:
            output_path = Path(file_path)
            if output_path.suffix.lower() != ".png":
                output_path = output_path.with_suffix(".png")

            exporter = ImageExporter(self.graph_widget.plotItem)
            exporter.parameters()["width"] = max(1200, int(self.graph_widget.width()))
            exporter.export(str(output_path))
            self.status_bar.showMessage(f"График сохранён: {output_path.name}", 5000)
            self.show_info_message("Успех", "График успешно сохранён")
        except Exception as error:
            self.show_error_message("Ошибка", f"Не удалось сохранить график: {error}")

    def _update_export_report_action_state(self):
        if self.export_report_action is not None:
            self.export_report_action.setEnabled(True)

    def export_pdf_report(self):
        if not self.last_metrics_report:
            self.show_warning_message(
                "Нет данных",
                "Сначала выполните пункт «Оценка качества восстановления», чтобы сформировать отчёт.",
            )
            return

        file_path, _ = native_get_save_file_name(
            self,
            "Сохранить PDF-отчёт",
            "restoration_report.pdf",
            "PDF files (*.pdf)",
        )

        if not file_path:
            return

        chart_images = []
        try:
            source_name = Path(self.current_file_path).name if self.current_file_path else "Несохранённый временной ряд"
            chart_images = self._build_report_chart_images()
            saved_path = self.report_exporter.export(
                output_path=file_path,
                evaluation_report=self.last_metrics_report,
                source_name=source_name,
                total_points=len(self.current_data) if self.current_data is not None else 0,
                analysis_stats=self.analysis_stats,
                chart_images=chart_images,
            )
            self.status_bar.showMessage(f"PDF-отчёт сохранён: {Path(saved_path).name}", 5000)
            self.show_info_message("Успех", f"PDF-отчёт успешно сохранён.\nФайл: {saved_path}")
        except Exception as error:
            self.show_error_message("Ошибка", f"Не удалось сформировать PDF-отчёт: {error}")
        finally:
            self._cleanup_report_chart_images(chart_images)

    def _cleanup_report_chart_images(self, chart_images):
        parent_dirs = set()
        for item in chart_images or []:
            path = item.get("path")
            if not path:
                continue
            file_path = Path(path)
            parent_dirs.add(file_path.parent)
            try:
                file_path.unlink(missing_ok=True)
            except Exception:
                pass
        for directory in parent_dirs:
            try:
                directory.rmdir()
            except Exception:
                pass

    def _save_report_series_plot(self, output_path: str, title: str, mode: str):
        if self.current_data is None:
            raise ValueError("Нет данных для построения графика")

        x_current = np.arange(len(self.current_data), dtype=float)
        y_current = pd.to_numeric(self.current_data, errors="coerce").to_numpy(dtype=float)

        plt = _get_matplotlib_pyplot()
        fig, ax = plt.subplots(figsize=(10.5, 4.6), dpi=160)

        if mode == "before":
            data = self.original_data if self.original_data is not None else self.current_data
            stats = self.original_analysis_stats if self.original_data is not None else self.analysis_stats
            x = np.arange(len(data), dtype=float)
            y = pd.to_numeric(data, errors="coerce").to_numpy(dtype=float)
            ax.plot(x, y, linewidth=1.5, label="Исходный ряд")

            missing_mask = np.isnan(y)
            outlier_mask = np.asarray(stats.get("outlier_mask", np.zeros(len(y), dtype=bool)), dtype=bool) if stats else np.zeros(len(y), dtype=bool)
            if missing_mask.any():
                ax.scatter(x[missing_mask], np.zeros(missing_mask.sum()), marker="x", s=34, color="#ff4d4f", linewidths=1.6, label="Пропуски")
            valid_outliers = outlier_mask & (~np.isnan(y))
            if valid_outliers.any():
                ax.scatter(x[valid_outliers], y[valid_outliers], s=34, color="#ff1f1f", label="Выбросы")

        elif mode == "after":
            ax.plot(x_current, y_current, linewidth=1.5, label="Обработанный ряд")
            missing_mask = np.isnan(y_current)
            outlier_mask = np.asarray(self.analysis_stats.get("outlier_mask", np.zeros(len(y_current), dtype=bool)), dtype=bool)
            changed_mask = self._get_changed_mask()
            if len(changed_mask) != len(y_current):
                changed_mask = np.zeros(len(y_current), dtype=bool)
            if missing_mask.any():
                ax.scatter(x_current[missing_mask], np.zeros(missing_mask.sum()), marker="x", s=34, color="#ff4d4f", linewidths=1.6, label="Оставшиеся пропуски")
            valid_outliers = outlier_mask & (~np.isnan(y_current))
            if valid_outliers.any():
                ax.scatter(x_current[valid_outliers], y_current[valid_outliers], s=34, color="#ff1f1f", label="Оставшиеся выбросы")
            changed_valid = (~missing_mask) & (~outlier_mask) & changed_mask
            if np.any(changed_valid):
                ax.scatter(x_current[changed_valid], y_current[changed_valid], s=34, color=PLOT_STYLE["changed_brush"], label="Изменённые точки")

        elif mode == "comparison":
            if self.original_data is not None:
                y_original = pd.to_numeric(self.original_data, errors="coerce").to_numpy(dtype=float)
                x_original = np.arange(len(self.original_data), dtype=float)
                ax.plot(x_original, y_original, linewidth=1.2, alpha=0.85, label="До обработки")
            ax.plot(x_current, y_current, linewidth=1.4, alpha=0.9, label="После обработки")
            changed_mask = self._get_changed_mask()
            if len(changed_mask) != len(y_current):
                changed_mask = np.zeros(len(y_current), dtype=bool)
            changed_valid = (~np.isnan(y_current)) & changed_mask
            if np.any(changed_valid):
                ax.scatter(x_current[changed_valid], y_current[changed_valid], s=34, color=PLOT_STYLE["changed_brush"], label="Изменённые точки")

        else:
            raise ValueError(f"Неизвестный режим графика: {mode}")

        threshold_stats = None
        if mode == "before":
            threshold_stats = self.original_analysis_stats if self.original_data is not None else self.analysis_stats
        elif mode == "after":
            threshold_stats = self.analysis_stats
        elif mode == "comparison":
            threshold_stats = self.original_analysis_stats or self.analysis_stats

        if isinstance(threshold_stats, dict):
            lower_bound = threshold_stats.get("lower_bound")
            upper_bound = threshold_stats.get("upper_bound")
            try:
                lower_value = None if lower_bound is None else float(lower_bound)
                upper_value = None if upper_bound is None else float(upper_bound)
            except (TypeError, ValueError):
                lower_value = None
                upper_value = None

            if lower_value is not None and not np.isnan(lower_value) and not np.isinf(lower_value):
                ax.axhline(lower_value, color="#ff5c5c", linestyle="--", linewidth=1.0, alpha=0.9)
            if upper_value is not None and not np.isnan(upper_value) and not np.isinf(upper_value):
                if lower_value is None or not np.isclose(upper_value, lower_value):
                    ax.axhline(upper_value, color="#ff5c5c", linestyle="--", linewidth=1.0, alpha=0.9)

        ax.set_title(title)
        ax.set_xlabel("Индекс")
        ax.set_ylabel("Значение")
        ax.grid(True, alpha=0.3)
        handles, labels = ax.get_legend_handles_labels()
        if labels:
            ax.legend(loc="upper right")
        fig.tight_layout()
        fig.savefig(output_path, bbox_inches="tight")
        plt.close(fig)

    def _save_report_methods_chart(self, output_path: str, title: str, results=None):
        if results is None:
            if not self.last_metrics_report:
                raise ValueError("Нет результатов оценки методов")
            results = self.last_metrics_report.get("results", [])

        successful_results = [item for item in results if "error" not in item]
        if not successful_results:
            raise ValueError("Нет корректных результатов для построения графика сравнения методов")

        methods = [item.get("method", "Неизвестный метод") for item in successful_results]
        metric_groups = [
            ("MAE", "mae", False),
            ("RMSE", "rmse", False),
            ("MAPE", "mape", True),
        ]

        available_groups = []
        for metric_label, metric_key, is_percent in metric_groups:
            values = []
            has_values = False
            for result in successful_results:
                value = result.get(metric_key)
                if value is None:
                    values.append(np.nan)
                else:
                    values.append(float(value))
                    has_values = True
            if has_values:
                available_groups.append((metric_label, metric_key, is_percent, np.array(values, dtype=float)))

        if not available_groups:
            raise ValueError("Нет доступных метрик для построения графика")

        plt = _get_matplotlib_pyplot()
        fig, ax = plt.subplots(figsize=(13.5, 7.8), dpi=220)
        group_centers = np.arange(len(available_groups), dtype=float)
        method_count = len(methods)

        if method_count == 1:
            total_group_width = 0.36
        else:
            total_group_width = min(0.84, 0.18 * method_count)
        bar_width = total_group_width / max(method_count, 1)
        offsets = (np.arange(method_count, dtype=float) - (method_count - 1) / 2.0) * bar_width

        max_value = 0.0
        for method_index, method_name in enumerate(methods):
            x_positions = []
            heights = []
            for group_index, (_, _, _, values) in enumerate(available_groups):
                value = float(values[method_index])
                if np.isnan(value):
                    continue
                x_positions.append(float(group_centers[group_index] + offsets[method_index]))
                heights.append(value)
                max_value = max(max_value, value)

            if not x_positions:
                continue

            ax.bar(
                x_positions,
                heights,
                width=bar_width * 0.9,
                label=method_name,
                edgecolor="#1f1f1f",
                linewidth=0.7,
            )

        ax.set_title(title, fontsize=20, pad=18)
        ax.set_ylabel("Значение метрики", fontsize=16, labelpad=10)
        ax.set_xlabel("Метрика", fontsize=16, labelpad=16)
        ax.set_xticks(group_centers)
        ax.set_xticklabels([metric_label for metric_label, _, _, _ in available_groups], fontsize=14)
        ax.tick_params(axis="y", labelsize=13)
        ax.grid(True, axis="y", linestyle="--", alpha=0.35)
        ax.set_axisbelow(True)

        if max_value <= 0:
            ax.set_ylim(0, 1)
        else:
            ax.set_ylim(0, max_value * 1.18)

        legend = ax.legend(
            loc="upper right",
            bbox_to_anchor=(0.98, 0.98),
            borderaxespad=0.4,
            frameon=True,
            fontsize=12,
            title="Методы",
            title_fontsize=13,
            framealpha=0.6,
        )
        if legend is not None:
            frame = legend.get_frame()
            frame.set_alpha(0.95)

        fig.subplots_adjust(left=0.10, right=0.96, top=0.88, bottom=0.18)
        fig.savefig(output_path, dpi=220)
        plt.close(fig)

    def _build_report_chart_images(self):
        if not self.last_metrics_report:
            return []

        try:
            _get_matplotlib_pyplot()
        except RuntimeError:
            return []

        temp_dir = Path(tempfile.mkdtemp(prefix="ts_report_"))
        chart_images = []
        try:
            chart_variants = build_metrics_chart_variants(self.last_metrics_report)
            for chart_index, variant in enumerate(chart_variants, start=1):
                chart_title = str(variant.get("title", f"График {chart_index}"))
                file_name = f"methods_chart_{chart_index:02d}.png"
                image_path = temp_dir / file_name
                self._save_report_methods_chart(
                    str(image_path),
                    chart_title,
                    results=variant.get("results", []) or [],
                )
                chart_images.append({
                    "title": chart_title,
                    "path": str(image_path),
                })
            return chart_images
        except Exception:
            self._cleanup_report_chart_images(chart_images)
            try:
                temp_dir.rmdir()
            except Exception:
                pass
            raise

    def apply_automatic_processing(self):
        if self.current_data is None:
            self.show_warning_message("Ошибка", "Сначала загрузите данные")
            return

        try:
            self._apply_automatic_rule_based_processing()
        except Exception as error:
            self.show_error_message(
                "Ошибка обработки",
                f"Не удалось выполнить автоматическую обработку: {error}",
            )

    def open_moving_median_dialog(self):
        if self.current_data is None:
            self.show_warning_message("Ошибка", "Сначала загрузите данные")
            return

        dialog = MovingMedianDialog(self)
        result = dialog.exec_()

        if result != dialog.Accepted:
            return

        params = dialog.get_params()
        self.apply_moving_median(params["window_size"])

    def _ensure_data_loaded(self):
        if self.current_data is None:
            self.show_warning_message("Ошибка", "Сначала загрузите данные")
            return False
        return True

    def _trim_history(self, history):
        while len(history) > self.max_history_size:
            history.pop(0)

    def _push_history_snapshot(self, clear_redo: bool = True):
        if self.current_data is None:
            return

        snapshot = self.current_data.copy(deep=True)
        self.data_history.append(snapshot)
        self._trim_history(self.data_history)

        if clear_redo:
            self.redo_history.clear()

        self._update_history_actions_state()

    def _pop_history_snapshot(self):
        if self.data_history:
            self.data_history.pop()
        self._update_history_actions_state()

    def clear_history(self):
        self.data_history.clear()
        self.redo_history.clear()
        self._update_history_actions_state()

    def _update_history_actions_state(self):
        if self.undo_action is not None:
            self.undo_action.setEnabled(bool(self.data_history))
        if self.redo_action is not None:
            self.redo_action.setEnabled(bool(self.redo_history))

    def undo_last_change(self):
        if not self.data_history:
            self.status_bar.showMessage("Нет изменений для отмены", 5000)
            self._update_history_actions_state()
            return

        if self.current_data is not None:
            self.redo_history.append(self.current_data.copy(deep=True))
            self._trim_history(self.redo_history)

        self.current_data = self.data_history.pop()
        self._refresh_after_processing()
        self._save_current_session()
        self.status_bar.showMessage("Последнее изменение отменено", 5000)

    def redo_last_change(self):
        if not self.redo_history:
            self.status_bar.showMessage("Нет изменений для повтора", 5000)
            self._update_history_actions_state()
            return

        if self.current_data is not None:
            self.data_history.append(self.current_data.copy(deep=True))
            self._trim_history(self.data_history)

        self.current_data = self.redo_history.pop()
        self._refresh_after_processing()
        self._save_current_session()
        self.status_bar.showMessage("Изменение повторно применено", 5000)

    def _execute_processing(self, method_key: str, success_status: str, success_message: str, parameters=None):
        if not self._ensure_data_loaded():
            return False

        try:
            self._push_history_snapshot()
            result = self.processing_service.apply_named_method(
                self.current_data,
                self.analysis_stats.get("outlier_mask"),
                method_key,
                parameters,
            )
            self.current_data = result["data"]
            self._refresh_after_processing()
            self.status_bar.showMessage(success_status, 5000)
            self._save_current_session()
            self.show_info_message("Обработка завершена", success_message)
            return True
        except Exception as error:
            self._pop_history_snapshot()
            self.show_error_message(
                "Ошибка обработки",
                f"Не удалось выполнить обработку: {error}",
            )
            return False

    def apply_moving_median(self, window_size: int):
        self._execute_processing(
            ProcessingService.METHOD_MOVING_MEDIAN,
            f"Применена скользящая медиана для пропусков и выбросов. Размер окна: {window_size}",
            "Скользящая медиана применена только к пропускам и выбросам.\n"
            f"Размер окна: {window_size}",
            {"window_size": window_size},
        )

    def apply_linear_interpolation(self):
        self._execute_processing(
            ProcessingService.METHOD_LINEAR,
            "Применена линейная интерполяция для пропусков и выбросов",
            "Линейная интерполяция применена только к пропускам и выбросам.",
        )

    def open_polynomial_interpolation_dialog(self):
        if self.current_data is None:
            self.show_warning_message("Ошибка", "Сначала загрузите данные")
            return

        dialog = PolynomialInterpolationDialog(self)
        result = dialog.exec_()

        if result != dialog.Accepted:
            return

        params = dialog.get_params()
        self.apply_polynomial_interpolation(params["degree"])

    def apply_polynomial_interpolation(self, degree: int):
        self._execute_processing(
            ProcessingService.METHOD_POLYNOMIAL,
            f"Применена полиномиальная интерполяция для пропусков и выбросов. Степень: {degree}",
            "Полиномиальная интерполяция применена только к пропускам и выбросам.\n"
            f"Степень полинома: {degree}",
            {"degree": degree},
        )

    def apply_cubic_spline_interpolation(self):
        self._execute_processing(
            ProcessingService.METHOD_CUBIC_SPLINE,
            "Применена кубическая сплайн-интерполяция для пропусков и выбросов",
            "Кубическая сплайн-интерполяция применена только к пропускам и выбросам.",
        )

    def on_graph_mode_changed(self):
        self.plot_graph()

    def set_graph_mode(self, mode_name: str):
        if not mode_name:
            return
        self.current_graph_mode = str(mode_name)
        if self.graph_mode_combo is not None and self.graph_mode_combo.currentText() != self.current_graph_mode:
            blocked = self.graph_mode_combo.blockSignals(True)
            self.graph_mode_combo.setCurrentText(self.current_graph_mode)
            self.graph_mode_combo.blockSignals(blocked)
        self._sync_graph_mode_actions()
        if self.graph_title_label is not None and getattr(self, "current_content_type", "csv") != "image":
            self.graph_title_label.setText(self.current_graph_mode)
        if self.current_data is not None and getattr(self, "current_content_type", "csv") != "image":
            self.plot_graph()

    def _sync_graph_mode_actions(self):
        actions = getattr(self, "graph_mode_actions", {}) or {}
        current_mode = getattr(self, "current_graph_mode", "После обработки")
        for mode_name, action in actions.items():
            if action is not None:
                block_state = action.blockSignals(True)
                action.setChecked(mode_name == current_mode)
                action.blockSignals(block_state)
        if self.graph_mode_combo is not None and self.graph_mode_combo.currentText() != current_mode:
            block_state = self.graph_mode_combo.blockSignals(True)
            self.graph_mode_combo.setCurrentText(current_mode)
            self.graph_mode_combo.blockSignals(block_state)

    def get_selected_outlier_method(self):
        return str(getattr(self.preprocessor, "outlier_method", DataPreprocessor.Z_SCORE_METHOD) or DataPreprocessor.Z_SCORE_METHOD)

    def _sync_outlier_parameter_control(self):
        return

    def _apply_selected_outlier_parameter(self):
        return

    def _recalculate_analysis_stats(self):
        selected_method = self.get_selected_outlier_method()
        self.preprocessor.set_outlier_method(selected_method)

        self.analysis_stats = self.preprocessor.analyze(self.current_data)

        if self.original_data is not None:
            self.original_analysis_stats = self.preprocessor.analyze(self.original_data.copy())
        else:
            self.original_analysis_stats = {
                "missing_count": 0,
                "outlier_count": 0,
                "outlier_mask": np.array([], dtype=bool),
                "valid_mask": np.array([], dtype=bool),
            }

        self.preprocessor.set_outlier_method(selected_method)

    def apply_outlier_settings(self, method: str, value: float):
        normalized_method = str(method or DataPreprocessor.Z_SCORE_METHOD)
        self.preprocessor.set_outlier_method(normalized_method)

        if normalized_method == DataPreprocessor.IQR_METHOD:
            self.preprocessor.set_iqr_multiplier(value)
            value_text = f"{self.preprocessor.iqr_multiplier:.2f}"
            method_name = "IQR"
        else:
            self.preprocessor.set_z_score_threshold(value)
            value_text = f"{self.preprocessor.threshold:.2f}"
            method_name = "Z-score"

        if self.current_data is not None:
            self._recalculate_analysis_stats()
            self.show_data_info()
            self.plot_graph()

        self._save_current_session()
        self.status_bar.showMessage(
            f"Настройки поиска выбросов обновлены: {method_name}, параметр {value_text}",
            5000,
        )

    def open_outlier_settings_dialog(self):
        dialog = OutlierSettingsDialog(self.preprocessor, self)
        if dialog.exec_() != QDialog.Accepted:
            return

        settings = dialog.get_settings()
        self.apply_outlier_settings(settings["method"], settings["value"])

    def _run_restoration_evaluation(self):
        dialog = EvaluationSettingsDialog(self)
        if dialog.exec_() != QDialog.Accepted:
            return None

        settings = dialog.get_settings()
        return self.metrics_evaluator.evaluate(
            self.current_data,
            self.preprocessor,
            settings["hidden_percent"],
            settings["runs"],
            scenario_key=settings["scenario_key"],
            candidate_configs=AutoMethodSelector.get_parameter_search_candidates(),
        )

    def _refresh_after_processing(self):
        self._recalculate_analysis_stats()

        self.set_graph_mode("После обработки")

        self._update_history_actions_state()
        self.display_data()
        self.show_data_info()
        self.plot_graph()

    def _apply_automatic_rule_based_processing(self):
        total_points = len(self.current_data) if self.current_data is not None else 0
        if total_points == 0:
            raise ValueError("Нет данных для автоматической обработки")

        stats = self.analysis_stats
        self._push_history_snapshot()
        try:
            result = self.processing_service.choose_and_apply_automatic_method(
                self.current_data,
                stats,
                preprocessor=self.preprocessor,
                evaluator=self.metrics_evaluator,
                hidden_percent=10,
                runs=5,
                scenario_key=RestorationMetricsEvaluator.SCENARIO_ALL,
            )
            self.current_data = result["data"]
        except Exception:
            self._pop_history_snapshot()
            raise

        method_name = result.get("method_name", "Неизвестный метод")
        details_text = result.get("reason", "Причина выбора не указана.")

        missing_count = int(stats.get("missing_count", 0))
        outlier_count = int(stats.get("outlier_count", 0))
        problematic_count = missing_count + outlier_count
        problematic_percent = (problematic_count / total_points) * 100.0 if total_points > 0 else 0.0
        missing_ratio = float(stats.get("missing_ratio", 0.0)) * 100.0
        outlier_ratio = float(stats.get("outlier_ratio", 0.0)) * 100.0
        max_missing_block = int(stats.get("max_missing_block", 0))
        avg_missing_block = float(stats.get("avg_missing_block", 0.0))

        self._refresh_after_processing()

        self.status_bar.showMessage(
            f"Автоматическая обработка: выбран метод — {method_name}",
            7000,
        )
        self._save_current_session()
        self.show_info_message(
            "Обработка завершена",
            "Автоматическая обработка завершена на основе встроенного авто-выбора.\n"
            f"Пропусков: {missing_count} ({missing_ratio:.2f}%).\n"
            f"Выбросов: {outlier_count} ({outlier_ratio:.2f}%).\n"
            f"Всего проблемных точек: {problematic_count} из {total_points} ({problematic_percent:.2f}%).\n"
            f"Количество блоков пропусков: {int(stats.get('missing_blocks_count', 0))}.\n"
            f"Максимальная длина блока пропусков: {max_missing_block}.\n"
            f"Средняя длина блока пропусков: {avg_missing_block:.2f}.\n\n"
            f"Выбранный метод: {method_name}.\n\n"
            f"{details_text}",
            dialog_size=(RESULTS_DIALOG_WIDTH, RESULTS_DIALOG_HEIGHT),
        )

    def show_metrics_dialog(self, evaluation_report):
        self.last_metrics_report = evaluation_report
        self._update_export_report_action_state()
        self._save_current_session()

        dialog = MetricsResultsDialog(evaluation_report, self)
        screen = QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            dialog.resize(available.width(), available.height())
            dialog.setWindowState(dialog.windowState() | Qt.WindowMaximized)
        self._save_current_session()
        dialog.exec_()

    def evaluate_restoration_methods(self):
        if self.current_data is None:
            self.show_warning_message("Ошибка", "Сначала загрузите данные")
            return

        evaluation_report = self._run_restoration_evaluation()
        if evaluation_report is None:
            return

        if evaluation_report.get("error"):
            self.show_warning_message("Оценка не выполнена", evaluation_report["error"])
            self.show_metrics_dialog(evaluation_report)
            return

        self.show_metrics_dialog(evaluation_report)

        best_method = evaluation_report.get("best_method")
        best_method_name = best_method["method"] if best_method is not None else "не определён"
        runs = int(evaluation_report.get("runs", 1) or 1)
        self.status_bar.showMessage(
            f"Оценка восстановления завершена. Лучший метод: {best_method_name}. Прогонов: {runs}",
            7000,
        )

    def _show_styled_message_box(self, icon, title, text, dialog_size=None):
        if dialog_size is not None:
            dialog = ThemedDialog(self)
            dialog.setWindowTitle(title)
            dialog.setModal(True)

            width, height = dialog_size
            dialog.setMinimumSize(int(width), int(height))
            dialog.resize(int(width), int(height))

            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(18, 18, 18, 14)
            layout.setSpacing(12)

            body_layout = QHBoxLayout()
            body_layout.setContentsMargins(0, 0, 0, 0)
            body_layout.setSpacing(14)

            icon_label = QLabel()
            icon_label.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
            icon_label.setFixedWidth(40)
            icon_map = {
                QMessageBox.Information: QStyle.SP_MessageBoxInformation,
                QMessageBox.Warning: QStyle.SP_MessageBoxWarning,
                QMessageBox.Critical: QStyle.SP_MessageBoxCritical,
            }
            icon_type = icon_map.get(icon, QStyle.SP_MessageBoxInformation)
            icon_pixmap = dialog.style().standardIcon(icon_type).pixmap(32, 32)
            icon_label.setPixmap(icon_pixmap)
            body_layout.addWidget(icon_label, 0, Qt.AlignTop)

            text_view = QTextEdit()
            text_view.setReadOnly(True)
            text_view.setObjectName("MessageTextView")
            text_view.setPlainText(text)
            text_view.setAcceptRichText(False)
            text_view.setLineWrapMode(QTextEdit.WidgetWidth)
            body_layout.addWidget(text_view, 1)

            layout.addLayout(body_layout, 1)

            button_box = QDialogButtonBox(QDialogButtonBox.Ok)
            ok_button = button_box.button(QDialogButtonBox.Ok)
            if ok_button is not None:
                ok_button.setText("OK")
                ok_button.setIcon(self.style().standardIcon(QStyle.SP_DialogApplyButton))
            button_box.accepted.connect(dialog.accept)
            layout.addWidget(button_box)

            dialog.exec_()
            return

        message_box = QMessageBox(self)
        message_box.setIcon(icon)
        message_box.setWindowTitle(title)
        message_box.setText(text)
        message_box.setTextFormat(Qt.PlainText)
        message_box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        message_box.setStandardButtons(QMessageBox.Ok)
        message_box.setDefaultButton(QMessageBox.Ok)
        message_box.setWindowFlags(message_box.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        message_box.setPalette(self.palette())
        message_box.setStyleSheet(self.styleSheet())

        ok_button = message_box.button(QMessageBox.Ok)
        if ok_button is not None:
            ok_button.setText("OK")
            ok_button.setIcon(self.style().standardIcon(QStyle.SP_DialogApplyButton))

        message_box.exec_()

    def show_info_message(self, title, text, dialog_size=None):
        self._show_styled_message_box(QMessageBox.Information, title, text, dialog_size=dialog_size)

    def show_warning_message(self, title, text):
        self._show_styled_message_box(QMessageBox.Warning, title, text)

    def show_error_message(self, title, text):
        self._show_styled_message_box(QMessageBox.Critical, title, text)

    def get_selected_graph_mode(self):
        return str(getattr(self, "current_graph_mode", "После обработки") or "После обработки")

    def display_data(self):
        if self.current_data is None:
            return

        rows_to_show = len(self.current_data)

        self.table.clear()
        self.table.setRowCount(rows_to_show)
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["№", "Ось X", "Значение"])

        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        header.setMinimumSectionSize(56)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setTextElideMode(Qt.ElideNone)

        for row in range(rows_to_show):
            number_text = str(row + 1)
            index_text = format_series_index_for_display(self.current_data.index[row])
            value_text = str(self.current_data.values[row])

            number_item = QTableWidgetItem(number_text)
            idx_item = QTableWidgetItem(index_text)
            val_item = QTableWidgetItem(value_text)

            number_item.setTextAlignment(Qt.AlignCenter)
            idx_item.setTextAlignment(Qt.AlignCenter)
            val_item.setTextAlignment(Qt.AlignCenter)
            number_item.setToolTip(number_text)
            idx_item.setToolTip(index_text)
            val_item.setToolTip(value_text)

            self.table.setItem(row, 0, number_item)
            self.table.setItem(row, 1, idx_item)
            self.table.setItem(row, 2, val_item)

    def plot_graph(self):
        self.graph_widget.clear()
        self.clear_hover_info()

        if self.current_data is None:
            return

        mode = self.get_selected_graph_mode()

        if mode == "До обработки":
            data_to_plot = self.original_data if self.original_data is not None else self.current_data
            stats = self.original_analysis_stats
            self.plot_single_series(
                data=data_to_plot,
                stats=stats,
                line_color=(112, 112, 112),
                normal_brush=(220, 220, 220),
                normal_pen=(220, 220, 220),
                outlier_brush=(255, 31, 31),
                outlier_pen=(255, 31, 31),
                title="До обработки",
            )
        elif mode == "Сравнение":
            self.plot_comparison_graph()
        else:
            self.plot_single_series(
                data=self.current_data,
                stats=self.analysis_stats,
                line_color=PLOT_STYLE["line_color"],
                normal_brush=PLOT_STYLE["point_brush"],
                normal_pen=PLOT_STYLE["point_pen"],
                outlier_brush=PLOT_STYLE["outlier_brush"],
                outlier_pen=PLOT_STYLE["outlier_pen"],
                title="После обработки",
            )

    def _calculate_projected_missing_positions(self, data, reference_values=None):
        if data is None:
            return []

        values = data.to_numpy(dtype=float)
        if reference_values is None:
            reference_values = values
        else:
            reference_values = np.asarray(reference_values, dtype=float)

        missing_indices = np.where(np.isnan(values))[0]
        if len(missing_indices) == 0:
            return []

        projected = []
        valid_reference_mask = ~np.isnan(reference_values)

        for idx in missing_indices:
            left_candidates = np.where(valid_reference_mask[:idx])[0]
            right_candidates = np.where(valid_reference_mask[idx + 1:])[0]

            left_idx = int(left_candidates[-1]) if len(left_candidates) > 0 else None
            right_idx = int(idx + 1 + right_candidates[0]) if len(right_candidates) > 0 else None

            y_value = None
            if left_idx is not None and right_idx is not None and right_idx != left_idx:
                x0, y0 = left_idx, float(reference_values[left_idx])
                x1, y1 = right_idx, float(reference_values[right_idx])
                ratio = (idx - x0) / (x1 - x0)
                y_value = y0 + ratio * (y1 - y0)
            elif left_idx is not None:
                y_value = float(reference_values[left_idx])
            elif right_idx is not None:
                y_value = float(reference_values[right_idx])

            if y_value is not None and not np.isnan(y_value):
                projected.append((int(idx), float(y_value)))

        return projected

    def _plot_line_with_gaps(self, indices, values, pen, name=None):
        if indices is None or values is None or len(indices) == 0:
            return

        base_color = pen.color()
        shadow_pen = pg.mkPen((base_color.red(), base_color.green(), base_color.blue(), 38), width=max(int(pen.widthF()) + 5, 5))

        start = None
        for i, value in enumerate(values):
            if np.isnan(value):
                if start is not None and i - start > 0:
                    segment_x = indices[start:i]
                    segment_y = values[start:i]
                    self.graph_widget.plot(segment_x, segment_y, pen=shadow_pen)
                    kwargs = {"pen": pen}
                    if name is not None and start == 0:
                        kwargs["name"] = name
                    self.graph_widget.plot(segment_x, segment_y, **kwargs)
                start = None
                continue

            if start is None:
                start = i

        if start is not None and len(values) - start > 0:
            segment_x = indices[start:]
            segment_y = values[start:]
            self.graph_widget.plot(segment_x, segment_y, pen=shadow_pen)
            kwargs = {"pen": pen}
            if name is not None and start == 0:
                kwargs["name"] = name
            self.graph_widget.plot(segment_x, segment_y, **kwargs)

    def _get_changed_mask(self):
        if self.original_data is None or self.current_data is None:
            return np.array([], dtype=bool)

        original_values = self.original_data.to_numpy(dtype=float)
        current_values = self.current_data.to_numpy(dtype=float)

        if len(original_values) != len(current_values):
            return np.array([], dtype=bool)

        original_nan = np.isnan(original_values)
        current_nan = np.isnan(current_values)

        same_nan = original_nan & current_nan
        comparable = (~original_nan) & (~current_nan)

        changed_mask = np.zeros(len(original_values), dtype=bool)
        changed_mask[comparable] = ~np.isclose(
            original_values[comparable],
            current_values[comparable],
            rtol=1e-9,
            atol=1e-12,
        )
        changed_mask[original_nan ^ current_nan] = True
        changed_mask[same_nan] = False
        return changed_mask

    def _apply_consistent_graph_ranges(self):
        datasets = []
        if self.original_data is not None:
            datasets.append(self.original_data)
        if self.current_data is not None:
            datasets.append(self.current_data)

        if not datasets:
            return

        max_len = max(len(dataset) for dataset in datasets)
        all_valid_values = []

        for dataset in datasets:
            values = dataset.to_numpy(dtype=float)
            valid_values = values[~np.isnan(values)]
            if len(valid_values) > 0:
                all_valid_values.extend(valid_values.tolist())

        for stats in (self.original_analysis_stats, self.analysis_stats):
            if not isinstance(stats, dict):
                continue
            for bound_key in ("lower_bound", "upper_bound"):
                bound_value = stats.get(bound_key)
                if bound_value is None:
                    continue
                try:
                    numeric_bound = float(bound_value)
                except (TypeError, ValueError):
                    continue
                if np.isnan(numeric_bound) or np.isinf(numeric_bound):
                    continue
                all_valid_values.append(numeric_bound)

        self.graph_widget.enableAutoRange(x=False, y=False)

        if max_len > 1:
            self.graph_widget.setXRange(0, max_len - 1, padding=0.03)
        else:
            self.graph_widget.setXRange(-0.5, 0.5, padding=0.0)

        if len(all_valid_values) > 0:
            y_min = float(min(all_valid_values))
            y_max = float(max(all_valid_values))

            if y_min == y_max:
                padding = max(abs(y_min) * 0.1, 1.0)
            else:
                padding = (y_max - y_min) * 0.1

            self.graph_widget.setYRange(y_min - padding, y_max + padding, padding=0.0)

    def _add_outlier_threshold_lines(self, stats, *, subtle=False):
        if not isinstance(stats, dict) or self.graph_widget is None:
            return

        lower_bound = stats.get("lower_bound")
        upper_bound = stats.get("upper_bound")
        if lower_bound is None and upper_bound is None:
            return

        try:
            lower_value = None if lower_bound is None else float(lower_bound)
            upper_value = None if upper_bound is None else float(upper_bound)
        except (TypeError, ValueError):
            return

        line_color = (255, 92, 92, 135) if subtle else (255, 74, 74, 205)
        line_pen = pg.mkPen(color=line_color, width=1.2 if subtle else 1.6, style=Qt.DashLine)

        if lower_value is not None and not np.isnan(lower_value) and not np.isinf(lower_value):
            self.graph_widget.addItem(pg.InfiniteLine(pos=lower_value, angle=0, pen=line_pen, movable=False))

        if upper_value is not None and not np.isnan(upper_value) and not np.isinf(upper_value):
            if lower_value is None or not np.isclose(upper_value, lower_value):
                self.graph_widget.addItem(pg.InfiniteLine(pos=upper_value, angle=0, pen=line_pen, movable=False))

    def plot_single_series(
        self,
        data,
        stats,
        line_color,
        normal_brush,
        normal_pen,
        outlier_brush,
        outlier_pen,
        title,
    ):
        if data is None:
            return

        self.graph_widget.setTitle(title, color=PLOT_STYLE["label_color"], size="12pt")

        indices = np.arange(len(data))
        values = data.to_numpy(dtype=float)

        outlier_mask = stats.get("outlier_mask", np.zeros(len(values), dtype=bool))
        if outlier_mask is None or len(outlier_mask) != len(values):
            outlier_mask = np.zeros(len(values), dtype=bool)

        valid_mask = ~np.isnan(values)
        changed_mask = self._get_changed_mask()
        if len(changed_mask) != len(values):
            changed_mask = np.zeros(len(values), dtype=bool)

        normal_mask = valid_mask & ~outlier_mask & ~changed_mask
        changed_normal_mask = valid_mask & ~outlier_mask & changed_mask
        outlier_indices = indices[outlier_mask]
        outlier_values = values[outlier_mask]

        self._plot_line_with_gaps(
            indices,
            values,
            pen=pg.mkPen(color=line_color, width=2),
        )
        self._add_outlier_threshold_lines(stats)

        if np.any(normal_mask):
            normal_scatter = HoverScatterPlotItem(hover_callback=self.on_point_hover)
            normal_points = []

            for array_index in indices[normal_mask]:
                value = values[array_index]
                point_data = {
                    "series_index": data.index[array_index],
                    "value": float(value),
                    "table_row": int(array_index),
                    "point_number": int(array_index) + 1,
                    "is_outlier": False,
                }

                normal_points.append(
                    {
                        "pos": (int(array_index), float(value)),
                        "data": point_data,
                        "brush": pg.mkBrush(normal_brush),
                        "pen": pg.mkPen(normal_pen),
                        "size": 8,
                    }
                )

            normal_scatter.addPoints(normal_points)
            self.graph_widget.addItem(normal_scatter)

        if np.any(changed_normal_mask):
            changed_scatter = HoverScatterPlotItem(hover_callback=self.on_point_hover)
            changed_points = []

            for array_index in indices[changed_normal_mask]:
                value = values[array_index]
                point_data = {
                    "series_index": data.index[array_index],
                    "value": float(value),
                    "table_row": int(array_index),
                    "point_number": int(array_index) + 1,
                    "is_outlier": False,
                }

                changed_points.append(
                    {
                        "pos": (int(array_index), float(value)),
                        "data": point_data,
                        "brush": pg.mkBrush(PLOT_STYLE["changed_brush"]),
                        "pen": pg.mkPen(PLOT_STYLE["changed_pen"]),
                        "size": 9,
                    }
                )

            changed_scatter.addPoints(changed_points)
            self.graph_widget.addItem(changed_scatter)

        if len(outlier_indices) > 0:
            outlier_scatter = HoverScatterPlotItem(hover_callback=self.on_point_hover)
            outlier_points = []

            for array_index, value in zip(outlier_indices, outlier_values):
                point_data = {
                    "series_index": data.index[array_index],
                    "value": float(value),
                    "table_row": int(array_index),
                    "point_number": int(array_index) + 1,
                    "is_outlier": True,
                }

                outlier_points.append(
                    {
                        "pos": (int(array_index), float(value)),
                        "data": point_data,
                        "brush": pg.mkBrush(outlier_brush),
                        "pen": pg.mkPen(outlier_pen),
                        "size": 10,
                    }
                )

            outlier_scatter.addPoints(outlier_points)
            self.graph_widget.addItem(outlier_scatter)

        projected_missing_positions = self._calculate_projected_missing_positions(data)
        if projected_missing_positions:
            missing_points = []
            for idx, y_value in projected_missing_positions:
                missing_points.append(
                    {
                        "pos": (int(idx), float(y_value)),
                        "brush": pg.mkBrush(PLOT_STYLE["missing_brush"]),
                        "pen": pg.mkPen(PLOT_STYLE["missing_pen"], width=2),
                        "size": 12,
                        "symbol": "x",
                    }
                )

            missing_scatter = pg.ScatterPlotItem()
            missing_scatter.addPoints(missing_points)
            self.graph_widget.addItem(missing_scatter)

        self._apply_consistent_graph_ranges()

    def plot_comparison_graph(self):
        if self.original_data is None or self.current_data is None:
            self.plot_single_series(
                data=self.current_data,
                stats=self.analysis_stats,
                line_color=PLOT_STYLE["line_color"],
                normal_brush=PLOT_STYLE["point_brush"],
                normal_pen=PLOT_STYLE["point_pen"],
                outlier_brush=PLOT_STYLE["outlier_brush"],
                outlier_pen=PLOT_STYLE["outlier_pen"],
                title="После обработки",
            )
            return

        self.graph_widget.setTitle("Сравнение данных", color=PLOT_STYLE["label_color"], size="12pt")

        original_indices = np.arange(len(self.original_data))
        original_values = self.original_data.to_numpy(dtype=float)

        current_indices = np.arange(len(self.current_data))
        current_values = self.current_data.to_numpy(dtype=float)
        current_valid_mask = ~np.isnan(current_values)
        changed_mask = self._get_changed_mask()
        if len(changed_mask) != len(current_values):
            changed_mask = np.zeros(len(current_values), dtype=bool)

        self._plot_line_with_gaps(
            original_indices,
            original_values,
            pen=pg.mkPen(color=(120, 120, 120, 110), width=2),
            name="До обработки",
        )

        self._plot_line_with_gaps(
            current_indices,
            current_values,
            pen=pg.mkPen(color=PLOT_STYLE["line_color"], width=3.2),
            name="После обработки",
        )
        self._add_outlier_threshold_lines(self.original_analysis_stats or self.analysis_stats, subtle=True)

        original_valid_mask = ~np.isnan(original_values)
        original_scatter = pg.ScatterPlotItem(
            x=original_indices[original_valid_mask],
            y=original_values[original_valid_mask],
            pen=pg.mkPen((200, 200, 200, 80)),
            brush=pg.mkBrush(200, 200, 200, 80),
            size=6,
        )
        self.graph_widget.addItem(original_scatter)

        unchanged_mask = current_valid_mask & ~changed_mask
        changed_valid_mask = current_valid_mask & changed_mask

        if np.any(unchanged_mask):
            new_scatter = HoverScatterPlotItem(hover_callback=self.on_point_hover)
            new_points = []

            for array_index in current_indices[unchanged_mask]:
                value = current_values[array_index]
                new_points.append(
                    {
                        "pos": (int(array_index), float(value)),
                        "data": {
                            "series_index": self.current_data.index[array_index],
                            "value": float(value),
                            "table_row": int(array_index),
                            "point_number": int(array_index) + 1,
                            "is_outlier": False,
                        },
                        "brush": pg.mkBrush(PLOT_STYLE["point_brush"]),
                        "pen": pg.mkPen(PLOT_STYLE["point_pen"]),
                        "size": 8,
                    }
                )

            new_scatter.addPoints(new_points)
            self.graph_widget.addItem(new_scatter)

        if np.any(changed_valid_mask):
            changed_scatter = HoverScatterPlotItem(hover_callback=self.on_point_hover)
            changed_points = []

            for array_index in current_indices[changed_valid_mask]:
                value = current_values[array_index]
                changed_points.append(
                    {
                        "pos": (int(array_index), float(value)),
                        "data": {
                            "series_index": self.current_data.index[array_index],
                            "value": float(value),
                            "table_row": int(array_index),
                            "point_number": int(array_index) + 1,
                            "is_outlier": False,
                        },
                        "brush": pg.mkBrush(PLOT_STYLE["changed_brush"]),
                        "pen": pg.mkPen(PLOT_STYLE["changed_pen"]),
                        "size": 9,
                    }
                )

            changed_scatter.addPoints(changed_points)
            self.graph_widget.addItem(changed_scatter)

        original_missing_mask = np.isnan(original_values)
        former_missing_indices = original_indices[original_missing_mask]
        if len(former_missing_indices) > 0:
            former_missing_points = []
            projected_positions = dict(
                self._calculate_projected_missing_positions(
                    self.original_data,
                    reference_values=current_values,
                )
            )
            for idx in former_missing_indices:
                if idx < len(current_values) and not np.isnan(current_values[idx]):
                    marker_y = float(current_values[idx])
                else:
                    marker_y = projected_positions.get(int(idx))

                if marker_y is None or np.isnan(marker_y):
                    continue

                former_missing_points.append(
                    {
                        "pos": (int(idx), float(marker_y)),
                        "brush": pg.mkBrush(0, 0, 0, 0),
                        "pen": pg.mkPen(PLOT_STYLE["missing_pen"], width=2),
                        "size": 14,
                        "symbol": "x",
                    }
                )

            if former_missing_points:
                former_missing_scatter = pg.ScatterPlotItem()
                former_missing_scatter.addPoints(former_missing_points)
                self.graph_widget.addItem(former_missing_scatter)

        self._apply_consistent_graph_ranges()

    def apply_graph_ranges(self, data):
        self._apply_consistent_graph_ranges()

    def apply_graph_ranges_for_comparison(self):
        self._apply_consistent_graph_ranges()

    def on_point_hover(self, point):
        if point is None:
            self.clear_hover_info()
            return

        data = point.data()
        if not data:
            self.clear_hover_info()
            return

        x, y = point.pos()

        self.show_hover_info(
            x=float(x),
            y=float(y),
            point_number=data["point_number"],
            series_index=data["series_index"],
            value=data["value"],
            is_outlier=data["is_outlier"],
        )
        self.highlight_table_row(data["table_row"])

    def show_hover_info(self, x, y, point_number, series_index, value, is_outlier):
        self.clear_hover_info()

        x_offset = max(len(self.current_data) * 0.01, 0.5) if self.current_data is not None else 0.5
        y_offset = max(abs(value) * 0.03, 0.5)

        point_type = "Выброс" if is_outlier else "Обычная точка"

        display_index = format_series_index_for_display(series_index)
        text = (
            f"№: {point_number}\n"
            f"Индекс: {display_index}\n"
            f"Значение: {value:.4f}\n"
            f"Тип: {point_type}"
        )

        self.hover_label = pg.TextItem(
            text=text,
            color=PLOT_STYLE["hover_text_color"],
            border=pg.mkPen(PLOT_STYLE["hover_border_color"]),
            fill=pg.mkBrush(*PLOT_STYLE["hover_fill"]),
            anchor=(0, 1),
        )
        self.hover_label.setPos(x + x_offset, y + y_offset)
        self.graph_widget.addItem(self.hover_label)

    def clear_hover_info(self):
        if self.hover_label is not None:
            try:
                self.graph_widget.removeItem(self.hover_label)
            except Exception:
                pass
            self.hover_label = None
        self.table.clearSelection()

    def highlight_table_row(self, row):
        if row >= self.table.rowCount():
            return

        self.table.selectRow(row)
        item = self.table.item(row, 0)
        if item is not None:
            self.table.scrollToItem(item)

    def show_data_info(self):
        if self.current_data is None:
            self.info_label.setText("Нет данных")
            self._update_stat_cards()
            return

        total_points = len(self.current_data)
        missing = self.analysis_stats["missing_count"]
        outliers = self.analysis_stats["outlier_count"]
        outlier_method = self.analysis_stats.get("outlier_method", DataPreprocessor.Z_SCORE_METHOD)

        missing_pct = (missing / total_points) * 100 if total_points > 0 else 0
        outlier_pct = (outliers / total_points) * 100 if total_points > 0 else 0

        method_label = "Z-score" if outlier_method == DataPreprocessor.Z_SCORE_METHOD else "IQR"
        parameter_value = self.analysis_stats.get("threshold") if outlier_method == DataPreprocessor.Z_SCORE_METHOD else self.analysis_stats.get("iqr_multiplier")
        parameter_label = "Порог Z" if outlier_method == DataPreprocessor.Z_SCORE_METHOD else "Множитель IQR"

        details = [
            f"<b>Всего точек:</b> {total_points}",
            f"<b>Пропуски:</b> {missing} <span style='color:{THEME['text_muted']};'>({missing_pct:.2f}%)</span>",
            f"<b>Выбросы ({method_label}):</b> {outliers} <span style='color:{THEME['text_muted']};'>({outlier_pct:.2f}%)</span>",
        ]

        if parameter_value is not None:
            details.append(f"<b>{parameter_label}:</b> {float(parameter_value):.2f}")

        self.info_label.setText("<br>".join(details))
        self._update_stat_cards()

    def show_about(self):
        self.show_info_message(
            "О программе",
            f"{APP_TITLE}\n\n"
            "Версия: 1.0\n\n"
            "Программа для фильтрации шума и восстановления пропусков\n"
            "в одномерных временных рядах\n\n"
            "Поддерживаются файлы CSV, XLSX и XLS\n\n"
            "Разработана с использованием PyQt5, Pandas, NumPy и PyQtGraph",
        )
