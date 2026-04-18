import numpy as np
import pyqtgraph as pg
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...constants import RESULTS_DIALOG_HEIGHT, RESULTS_DIALOG_WIDTH
from ...processing.preprocessing import DataPreprocessor
from ...styles import PLOT_STYLE
from ...utils.formatting import wrap_method_name_for_display
from ..plotting import HoverBarGraphItem, apply_plot_widget_theme
from .processing_dialogs import ThemedDialog


def build_metrics_chart_variants(evaluation_report: dict):
    report = evaluation_report or {}
    if report.get("error"):
        return []

    scenario_reports = report.get("scenario_reports", []) or []
    if not scenario_reports:
        scenario_reports = [report]

    has_multiple_scenarios = len(scenario_reports) > 1

    summary_title = "Сводный график сравнения методов"
    if has_multiple_scenarios:
        summary_title = "Сводный график сравнения методов по всем сценариям"

    variants = [{
        "key": "summary",
        "selector_label": "Сводный график",
        "title": summary_title,
        "results": report.get("results", []) or [],
    }]

    if not has_multiple_scenarios:
        return variants

    for scenario_index, scenario_report in enumerate(scenario_reports, start=1):
        scenario_name = str(scenario_report.get("scenario_name", f"Сценарий {scenario_index}"))
        variants.append({
            "key": f"scenario_{scenario_index}",
            "selector_label": scenario_name,
            "title": f"Сравнение методов: {scenario_name}",
            "results": scenario_report.get("results", []) or [],
        })

    return variants


class MetricsResultsDialog(ThemedDialog):
    def __init__(self, evaluation_report, parent=None):
        super().__init__(parent)
        self.evaluation_report = evaluation_report or {}
        self.setWindowTitle("Оценка качества восстановления")
        self.resize(RESULTS_DIALOG_WIDTH, RESULTS_DIALOG_HEIGHT)
        self.chart_hover_label = None
        self.chart_hover_regions = []
        self.chart_scene_connected = False
        self.chart_legend = None
        self.chart_variants = build_metrics_chart_variants(self.evaluation_report)
        self.chart_selector_combo = None
        self.chart_title_label = None
        self.results_table = None
        self.summary_label = None
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        self.summary_label = QLabel(self._build_summary_text())
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        results = self.evaluation_report.get("results", [])

        body_layout = QHBoxLayout()
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(10)

        chart_container = QWidget()
        chart_layout = QVBoxLayout(chart_container)
        chart_layout.setContentsMargins(4, 0, 4, 4)
        chart_layout.setSpacing(8)

        chart_label = QLabel("График сравнения методов по метрикам")
        chart_label.setWordWrap(True)
        chart_layout.addWidget(chart_label)

        if len(self.chart_variants) > 1:
            self.chart_selector_combo = QComboBox()
            for variant in self.chart_variants:
                self.chart_selector_combo.addItem(variant.get("selector_label", variant.get("title", "График")))
            self.chart_selector_combo.currentIndexChanged.connect(self._on_chart_variant_changed)
            chart_layout.addWidget(self.chart_selector_combo, 0, Qt.AlignLeft)

        self.chart_title_label = QLabel()
        self.chart_title_label.setWordWrap(True)
        self.chart_title_label.setObjectName("SectionTitleLabel")
        chart_layout.addWidget(self.chart_title_label)

        self.chart_widget = pg.PlotWidget()
        apply_plot_widget_theme(self.chart_widget)
        self.chart_widget.setMinimumHeight(420)
        chart_layout.addWidget(self.chart_widget, 1)

        body_layout.addWidget(chart_container, 1)

        table_container = QWidget()
        table_layout = QVBoxLayout(table_container)
        table_layout.setContentsMargins(8, 0, 8, 8)
        table_layout.setSpacing(8)

        table_label = QLabel("Таблица метрик")
        table_label.setObjectName("SectionTitleLabel")
        table_layout.addWidget(table_label)

        table_panel = QWidget()
        table_panel.setObjectName("MetricsTablePanel")
        table_panel_layout = QVBoxLayout(table_panel)
        table_panel_layout.setContentsMargins(14, 14, 14, 14)
        table_panel_layout.setSpacing(0)

        self.results_table = QTableWidget()
        self.results_table.setObjectName("MetricsTable")
        self.results_table.setMinimumWidth(0)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.setWordWrap(False)
        self.results_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.results_table.verticalHeader().setVisible(False)
        self.results_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.results_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.results_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.results_table.setColumnCount(4)
        self.results_table.setHorizontalHeaderLabels(["Метод", "MAE", "RMSE", "MAPE"])
        header = self.results_table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(68)
        header.setDefaultAlignment(Qt.AlignCenter)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        self.results_table.setTextElideMode(Qt.ElideNone)
        self._populate_results_table(results)
        table_panel_layout.addWidget(self.results_table, 1)
        table_layout.addWidget(table_panel, 1)

        body_layout.addWidget(table_container, 0)
        body_layout.setStretch(0, 6)
        body_layout.setStretch(1, 5)
        layout.addLayout(body_layout, 1)

        default_variant = self.chart_variants[0] if self.chart_variants else {
            "title": "Сравнение методов восстановления",
            "results": results,
        }
        self._render_chart_variant(default_variant)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok)
        ok_button = button_box.button(QDialogButtonBox.Ok)
        if ok_button is not None:
            ok_button.setText("OK")
        button_box.accepted.connect(self.accept)
        layout.addWidget(button_box)

    def _populate_results_table(self, results):
        if self.results_table is None:
            return

        results = results or []
        self.results_table.clearContents()
        self.results_table.setRowCount(len(results))

        for row, result in enumerate(results):
            method_text = str(result.get("method", "Неизвестный метод"))
            method_display_text = wrap_method_name_for_display(method_text)
            method_item = QTableWidgetItem(method_display_text)
            method_item.setTextAlignment(Qt.AlignCenter)
            method_item.setToolTip(method_text)
            self.results_table.setItem(row, 0, method_item)

            if "error" in result:
                error_item = QTableWidgetItem(f"Ошибка: {result['error']}")
                error_item.setTextAlignment(Qt.AlignCenter)
                self.results_table.setItem(row, 1, error_item)
                for column in range(2, 4):
                    item = QTableWidgetItem("—")
                    item.setTextAlignment(Qt.AlignCenter)
                    self.results_table.setItem(row, column, item)
                continue

            values = [
                f"{float(result['mae']):.6f}" if result.get("mae") is not None else "н/д",
                f"{float(result['rmse']):.6f}" if result.get("rmse") is not None else "н/д",
                f"{float(result['mape']):.4f}%" if result.get("mape") is not None else "н/д",
            ]
            for column, value in enumerate(values, start=1):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignCenter)
                item.setToolTip(value)
                self.results_table.setItem(row, column, item)

        self.results_table.resizeRowsToContents()

    def _on_chart_variant_changed(self, index):
        if index < 0 or index >= len(self.chart_variants):
            return
        self._render_chart_variant(self.chart_variants[index])

    def _render_chart_variant(self, variant):
        title = variant.get("title", "Сравнение методов восстановления")
        results = variant.get("results", [])
        if self.chart_title_label is not None:
            self.chart_title_label.setText(title)
        self._populate_results_table(results)
        self._populate_chart(self.chart_widget, results, title)

    def _populate_chart(self, chart_widget, results, chart_title):
        self.clear_chart_hover_info()
        self.chart_hover_regions = []

        apply_plot_widget_theme(chart_widget)
        plot_item = chart_widget.getPlotItem()
        chart_widget.clear()
        plot_item.setLabel("left", "Значение метрики", color=PLOT_STYLE["label_color"])
        plot_item.setLabel("bottom", "Метрика", color=PLOT_STYLE["label_color"])
        plot_item.setTitle(chart_title, color=PLOT_STYLE["label_color"], size="11pt")
        chart_widget.showGrid(x=True, y=True, alpha=0.3)

        if self.chart_legend is not None:
            try:
                self.chart_legend.scene().removeItem(self.chart_legend)
            except Exception:
                try:
                    self.chart_legend.setParentItem(None)
                except Exception:
                    pass
            self.chart_legend = None

        successful_results = [result for result in results if "error" not in result]
        if not successful_results:
            return

        method_names = [
            str(result.get("method", f"Метод {index + 1}"))
            for index, result in enumerate(successful_results)
        ]

        metric_groups = [
            ("MAE", "mae", False),
            ("RMSE", "rmse", False),
            ("MAPE", "mape", True),
        ]

        available_groups = []
        for metric_label, metric_key, is_percent in metric_groups:
            values = np.array([
                np.nan if result.get(metric_key) is None else result.get(metric_key, np.nan)
                for result in successful_results
            ], dtype=float)
            if np.all(np.isnan(values)):
                continue
            available_groups.append((metric_label, metric_key, is_percent, values))

        if not available_groups:
            return

        group_centers = np.arange(len(available_groups), dtype=float)
        axis = plot_item.getAxis("bottom")
        axis.setTicks([[(float(index), metric_label) for index, (metric_label, _, _, _) in enumerate(available_groups)]])

        self.chart_legend = plot_item.addLegend(offset=(0, 0))
        try:
            self.chart_legend.setParentItem(plot_item)
            self.chart_legend.anchor(itemPos=(1, 0), parentPos=(1, 0), offset=(-16, 12))
            self.chart_legend.setFlag(self.chart_legend.GraphicsItemFlag.ItemIsMovable, False)
        except Exception:
            pass

        method_count = len(method_names)
        if method_count == 1:
            bar_width = 0.36
            offsets = np.array([0.0], dtype=float)
        else:
            total_group_width = min(0.8, 0.18 * method_count)
            bar_width = total_group_width / method_count
            offsets = (np.arange(method_count, dtype=float) - (method_count - 1) / 2.0) * bar_width

        brushes = [
            (84, 168, 255),
            (255, 176, 64),
            (78, 201, 136),
            (186, 132, 255),
            (255, 110, 163),
            (76, 221, 214),
        ]

        max_value = 0.0

        for method_index, method_name in enumerate(method_names):
            x_positions = []
            heights = []
            payloads = []

            for group_index, (metric_label, metric_key, is_percent, values) in enumerate(available_groups):
                value = float(values[method_index])
                if np.isnan(value):
                    continue

                x_position = float(group_centers[group_index] + offsets[method_index])
                x_positions.append(x_position)
                heights.append(value)
                payloads.append({
                    "method": method_name,
                    "metric": metric_label,
                    "value": value,
                    "is_percent": is_percent,
                })
                max_value = max(max_value, value)

            if not x_positions:
                continue

            bar_item = HoverBarGraphItem(
                x=np.array(x_positions, dtype=float),
                height=np.array(heights, dtype=float),
                width=bar_width * 0.9,
                brush=brushes[method_index % len(brushes)],
                pen=pg.mkPen((30, 30, 30, 180), width=1),
                name=wrap_method_name_for_display(method_name),
            )
            chart_widget.addItem(bar_item)

            actual_width = bar_width * 0.9
            for x_position, height, payload in zip(x_positions, heights, payloads):
                self.chart_hover_regions.append({
                    "left": float(x_position - actual_width / 2.0),
                    "right": float(x_position + actual_width / 2.0),
                    "bottom": min(0.0, float(height)),
                    "top": max(0.0, float(height)),
                    "payload": {
                        "x": float(x_position),
                        "y": float(height),
                        **payload,
                    },
                })

        left_bound = -0.6
        right_bound = max(len(available_groups) - 0.4, 0.6)
        chart_widget.setXRange(left_bound, right_bound, padding=0.02)

        if max_value <= 0:
            chart_widget.setYRange(0, 1, padding=0.05)
        else:
            chart_widget.setYRange(0, max_value * 1.15, padding=0.02)

        if not self.chart_scene_connected:
            chart_widget.scene().sigMouseMoved.connect(self.on_chart_mouse_moved)
            self.chart_scene_connected = True

    def on_chart_mouse_moved(self, pos):
        if not hasattr(self, "chart_widget") or self.chart_widget is None:
            return

        plot_item = self.chart_widget.getPlotItem()
        vb = plot_item.vb
        if vb is None:
            return

        scene_rect = vb.sceneBoundingRect()
        if not scene_rect.contains(pos):
            self.clear_chart_hover_info()
            return

        mouse_point = vb.mapSceneToView(pos)
        px = float(mouse_point.x())
        py = float(mouse_point.y())

        for region in self.chart_hover_regions:
            if region["left"] <= px <= region["right"] and region["bottom"] <= py <= region["top"]:
                self.show_chart_hover_info(region["payload"])
                return

        self.clear_chart_hover_info()

    def show_chart_hover_info(self, payload):
        if not payload:
            self.clear_chart_hover_info()
            return

        self.clear_chart_hover_info()

        value_text = f"{payload['value']:.4f}%" if payload.get("is_percent") else f"{payload['value']:.6f}"
        text = (
            f"Метод: {payload['method']}\n"
            f"Метрика: {payload['metric']}\n"
            f"Значение: {value_text}"
        )

        x = float(payload.get("x", 0.0))
        y = float(payload.get("y", 0.0))
        x_offset = 0.08
        y_offset = max(abs(y) * 0.05, 0.05)

        self.chart_hover_label = pg.TextItem(
            text=text,
            color=PLOT_STYLE["hover_text_color"],
            border=pg.mkPen(PLOT_STYLE["hover_border_color"]),
            fill=pg.mkBrush(*PLOT_STYLE["hover_fill"]),
            anchor=(0, 1),
        )
        self.chart_hover_label.setPos(x + x_offset, y + y_offset)
        if hasattr(self, "chart_widget") and self.chart_widget is not None:
            self.chart_widget.addItem(self.chart_hover_label)

    def clear_chart_hover_info(self):
        if self.chart_hover_label is not None:
            try:
                if hasattr(self, "chart_widget") and self.chart_widget is not None:
                    self.chart_widget.removeItem(self.chart_hover_label)
            except Exception:
                pass
            self.chart_hover_label = None

    def _build_summary_text(self):
        if not self.evaluation_report or self.evaluation_report.get("error"):
            return self.evaluation_report.get("error", "Нет данных для оценки")

        best_method = self.evaluation_report.get("best_method")
        hidden_count = self.evaluation_report.get("hidden_count", 0)
        valid_count = self.evaluation_report.get("valid_count", 0)
        hidden_percent = self.evaluation_report.get("hidden_percent", 0)
        runs = int(self.evaluation_report.get("runs", 1) or 1)

        lines = [
            "Оценка качества восстановления выполнена на искусственно скрытых точках.",
            f"Скрыто точек за прогон: {hidden_count} из {valid_count} ({hidden_percent}%).",
            f"Количество прогонов: {runs}.",
            "В таблице и на графике показаны усреднённые значения метрик.",
        ]

        if best_method is not None:
            lines.append(f"Лучший метод по RMSE: {best_method['method']}.")
        else:
            lines.append("Лучший метод определить не удалось.")

        return "\n".join(lines)


class OutlierSettingsDialog(ThemedDialog):
    def __init__(self, preprocessor, parent=None):
        super().__init__(parent)
        self.preprocessor = preprocessor
        self.setWindowTitle("Настройки поиска выбросов")
        self.setModal(True)
        self.resize(520, 280)

        self.method_combo = QComboBox()
        self.method_combo.addItem("Z-score", DataPreprocessor.Z_SCORE_METHOD)
        self.method_combo.addItem("IQR", DataPreprocessor.IQR_METHOD)

        self.parameter_spin = QDoubleSpinBox()
        self.parameter_spin.setDecimals(2)
        self.parameter_spin.setRange(0.1, 1000.0)
        self.parameter_spin.setSingleStep(0.1)

        self.parameter_label = QLabel()
        self.parameter_label.setWordWrap(True)

        self.formula_title_label = QLabel()
        self.formula_title_label.setWordWrap(True)
        self.formula_title_label.setObjectName("FormulaTitleLabel")

        self.formula_label = QLabel()
        self.formula_label.setWordWrap(True)
        self.formula_label.setTextFormat(Qt.RichText)
        self.formula_label.setObjectName("FormulaCardLabel")

        self.explanation_label = QLabel()
        self.explanation_label.setWordWrap(True)
        self.explanation_label.setObjectName("MutedTextLabel")

        form_layout = QFormLayout()
        form_layout.setLabelAlignment(Qt.AlignTop)
        form_layout.addRow("Метод:", self.method_combo)
        form_layout.addRow(self.parameter_label, self.parameter_spin)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok_button = button_box.button(QDialogButtonBox.Ok)
        cancel_button = button_box.button(QDialogButtonBox.Cancel)
        if ok_button is not None:
            ok_button.setText("Применить")
        if cancel_button is not None:
            cancel_button.setText("Отмена")
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form_layout)
        layout.addWidget(self.formula_title_label)
        layout.addWidget(self.formula_label)
        layout.addWidget(self.explanation_label)
        layout.addWidget(button_box)

        current_method = getattr(self.preprocessor, "outlier_method", DataPreprocessor.Z_SCORE_METHOD)
        index = self.method_combo.findData(current_method)
        if index >= 0:
            self.method_combo.setCurrentIndex(index)

        self.method_combo.currentIndexChanged.connect(self._sync_parameter_control)
        self._sync_parameter_control()

    def _sync_parameter_control(self):
        method = self.method_combo.currentData() or DataPreprocessor.Z_SCORE_METHOD
        if method == DataPreprocessor.IQR_METHOD:
            multiplier = float(self.preprocessor.iqr_multiplier)
            self.parameter_label.setText("Множитель k для IQR:")
            self.parameter_spin.setPrefix("k = ")
            self.parameter_spin.setSuffix("")
            self.parameter_spin.setToolTip(
                "Правило IQR: выбросами считаются точки ниже Q1 − k·IQR или выше Q3 + k·IQR"
            )
            self.parameter_spin.setValue(multiplier)
            self.formula_title_label.setText("Как работает метод IQR")
            self.formula_label.setText(
                "<b>IQR = Q3 − Q1</b><br>"
                "<b>Q1</b> — первый квартиль, 25% значений ниже него.<br>"
                "<b>Q3</b> — третий квартиль, 75% значений ниже него.<br><br>"
                "Нижняя граница: <b>Q1 − k · IQR</b><br>"
                "Верхняя граница: <b>Q3 + k · IQR</b>"
            )
            self.explanation_label.setText(
                "Значения за пределами этих границ считаются выбросами. Параметр k задаёт ширину допустимого диапазона."
            )
        else:
            threshold = float(self.preprocessor.threshold)
            self.parameter_label.setText("Порог для |z|:")
            self.parameter_spin.setPrefix("порог = ")
            self.parameter_spin.setSuffix("")
            self.parameter_spin.setToolTip(
                "Z-score: выбросами считаются точки, для которых |z| больше выбранного порога"
            )
            self.parameter_spin.setValue(threshold)
            self.formula_title_label.setText("Как работает метод Z-score")
            self.formula_label.setText(
                "<div style='text-align:center;'>"
                "<b>&nbsp;x − μ&nbsp;</b><br>"
                "z = ──────<br>"
                "<b>&nbsp;&nbsp;&sigma;&nbsp;&nbsp;</b>"
                "</div><br>"
                "<b>x</b> — значение точки.<br>"
                "<b>μ</b> — среднее значение ряда.<br>"
                "<b>σ</b> — стандартное отклонение.<br><br>"
                f"Точка считается выбросом, если: <b>|z| &gt; {threshold:.2f}</b>"
            )
            self.explanation_label.setText(
                "Метод показывает, насколько сильно значение отклоняется от среднего относительно стандартного отклонения."
            )

    def get_settings(self):
        method = self.method_combo.currentData() or DataPreprocessor.Z_SCORE_METHOD
        value = float(self.parameter_spin.value())
        return {"method": str(method), "value": value}