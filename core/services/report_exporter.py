from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from ..utils.formatting import wrap_method_name_for_display


class PdfReportExporter:
    PAGE_WIDTH = A4[0]
    HORIZONTAL_MARGIN = 18 * mm
    CONTENT_WIDTH = PAGE_WIDTH - 2 * HORIZONTAL_MARGIN

    def __init__(self):
        self._register_fonts()
        self.styles = self._build_styles()

    def _register_fonts(self):
        font_candidates = [
            ("DejaVuSans", "DejaVuSans-Bold", Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
            ("NotoSans", "NotoSans-Bold", Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"), Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf")),
            ("Arial", "Arial-Bold", Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")),
            ("Tahoma", "Tahoma-Bold", Path("C:/Windows/Fonts/tahoma.ttf"), Path("C:/Windows/Fonts/tahomabd.ttf")),
            ("Verdana", "Verdana-Bold", Path("C:/Windows/Fonts/verdana.ttf"), Path("C:/Windows/Fonts/verdanab.ttf")),
            ("LiberationSans", "LiberationSans-Bold", Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"), Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf")),
            ("ArialUnicodeMS", "ArialUnicodeMS", Path("C:/Windows/Fonts/ARIALUNI.TTF"), Path("C:/Windows/Fonts/ARIALUNI.TTF")),
        ]

        for regular_name, bold_name, regular_font, bold_font in font_candidates:
            if regular_font.exists() and bold_font.exists():
                pdfmetrics.registerFont(TTFont(regular_name, str(regular_font)))
                if bold_name == regular_name:
                    self.font_name = regular_name
                    self.font_name_bold = regular_name
                else:
                    pdfmetrics.registerFont(TTFont(bold_name, str(bold_font)))
                    self.font_name = regular_name
                    self.font_name_bold = bold_name
                return

        raise RuntimeError(
            "Не найден подходящий TTF-шрифт с поддержкой кириллицы для PDF. "
            "Установите, например, DejaVu Sans, Noto Sans, Arial, Tahoma или Verdana."
        )

    def _build_styles(self):
        sample = getSampleStyleSheet()
        return {
            "title": ParagraphStyle(
                "CustomTitle",
                parent=sample["Title"],
                fontName=self.font_name_bold,
                fontSize=18,
                leading=22,
                textColor=colors.HexColor("#1f3b5b"),
                alignment=TA_CENTER,
                spaceAfter=8,
            ),
            "subtitle": ParagraphStyle(
                "CustomSubtitle",
                parent=sample["BodyText"],
                fontName=self.font_name,
                fontSize=9,
                leading=12,
                textColor=colors.HexColor("#5a6472"),
                alignment=TA_CENTER,
                spaceAfter=14,
            ),
            "heading": ParagraphStyle(
                "CustomHeading",
                parent=sample["Heading2"],
                fontName=self.font_name_bold,
                fontSize=12,
                leading=15,
                textColor=colors.HexColor("#1f3b5b"),
                spaceBefore=8,
                spaceAfter=6,
            ),
            "body": ParagraphStyle(
                "CustomBody",
                parent=sample["BodyText"],
                fontName=self.font_name,
                fontSize=10,
                leading=14,
                textColor=colors.HexColor("#1f1f1f"),
                spaceAfter=5,
            ),
            "small": ParagraphStyle(
                "CustomSmall",
                parent=sample["BodyText"],
                fontName=self.font_name,
                fontSize=8.3,
                leading=10,
                textColor=colors.HexColor("#1f1f1f"),
            ),
            "table_header": ParagraphStyle(
                "TableHeader",
                parent=sample["BodyText"],
                fontName=self.font_name_bold,
                fontSize=7.4,
                leading=8.6,
                alignment=TA_CENTER,
                textColor=colors.white,
            ),
        }

    @staticmethod
    def _fmt_number(value: Optional[float], suffix: str = "") -> str:
        if value is None:
            return "н/д"
        try:
            numeric_value = float(value)
        except (TypeError, ValueError):
            return "н/д"
        if numeric_value != numeric_value or numeric_value in (float("inf"), float("-inf")):
            return "н/д"
        return f"{numeric_value:.6f}{suffix}"

    @staticmethod
    def _fmt_percent(value: Optional[float]) -> str:
        if value is None:
            return "н/д"
        try:
            numeric_value = float(value)
        except (TypeError, ValueError):
            return "н/д"
        if numeric_value != numeric_value or numeric_value in (float("inf"), float("-inf")):
            return "н/д"
        return f"{numeric_value:.4f}%"

    @staticmethod
    def _safe_text(value) -> str:
        if value is None:
            return "—"
        return str(value)


    def _paragraph(self, text: str, style_name: str = "body") -> Paragraph:
        safe_text = (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br/>")
        )
        return Paragraph(safe_text, self.styles[style_name])

    def _build_dataset_table(self, source_name: str, total_points: int, analysis_stats: dict):
        rows = [
            ["Источник данных", self._safe_text(source_name)],
            ["Количество точек", self._safe_text(total_points)],
            ["Пропуски", self._safe_text(analysis_stats.get("missing_count", 0))],
            ["Выбросы", self._safe_text(analysis_stats.get("outlier_count", 0))],
            ["Метод поиска выбросов", self._safe_text(analysis_stats.get("outlier_method", "zscore"))],
        ]
        return self._styled_kv_table(rows, col_widths=[55 * mm, 115 * mm])

    def _styled_kv_table(self, rows: Iterable[list], col_widths=None):
        processed_rows = []
        for row in rows:
            processed_rows.append([
                self._paragraph(self._safe_text(row[0]), "small"),
                self._paragraph(self._safe_text(row[1]), "small"),
            ])

        table = Table(processed_rows, colWidths=col_widths, hAlign="LEFT", splitByRow=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#edf3f9")),
                    ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#222222")),
                    ("FONTNAME", (0, 0), (0, -1), self.font_name_bold),
                    ("FONTNAME", (1, 0), (1, -1), self.font_name),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.6),
                    ("LEADING", (0, 0), (-1, -1), 10),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#c7d4e2")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d7e1eb")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        return table

    @staticmethod
    def _chunk_list(items: list, chunk_size: int) -> list[list]:
        if chunk_size <= 0:
            chunk_size = 1
        return [items[index:index + chunk_size] for index in range(0, len(items), chunk_size)] or [[]]

    def _build_standard_table(self, rows: Iterable[list], col_widths=None, center_columns=None, word_wrap: bool = False):
        def _cell(value, is_header: bool = False):
            text = self._safe_text(value)
            if word_wrap:
                return self._paragraph(text, "table_header" if is_header else "small")
            return text

        processed_rows = []
        for row_index, row in enumerate(rows):
            processed_rows.append([_cell(cell, is_header=(row_index == 0)) for cell in row])
        table = Table(processed_rows, colWidths=col_widths, repeatRows=1, hAlign="LEFT", splitByRow=1)

        style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3b5b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), self.font_name_bold),
            ("FONTNAME", (0, 1), (-1, -1), self.font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 8.3),
            ("LEADING", (0, 0), (-1, -1), 10),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d7e1eb")),
            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#c7d4e2")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7fbff")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]

        center_columns = center_columns or []
        for col in center_columns:
            style.append(("ALIGN", (col, 0), (col, -1), "CENTER"))

        table.setStyle(TableStyle(style))
        return table
    def _build_results_table(self, evaluation_report: dict):
        rows = [["Метод", "MAE", "RMSE", "MAPE"]]
        for result in evaluation_report.get("results", []):
            if "error" in result:
                rows.append([
                    wrap_method_name_for_display(self._safe_text(result.get("method"))),
                    f"Ошибка: {self._safe_text(result.get('error'))}",
                    "—",
                    "—",
                ])
                continue

            rows.append([
                wrap_method_name_for_display(self._safe_text(result.get("method"))),
                self._fmt_number(result.get("mae")),
                self._fmt_number(result.get("rmse")),
                self._fmt_percent(result.get("mape")),
            ])

        col_widths = [92 * mm, 24 * mm, 24 * mm, 30 * mm]
        return self._build_standard_table(rows, col_widths=col_widths, center_columns=[1, 2, 3], word_wrap=True)

    def _build_hidden_points_tables(self, hidden_points: list, method_names: list):
        abbreviated_method_names = []
        for name in method_names:
            normalized = str(name)
            normalized = normalized.replace("Кубическая сплайн-интерполяция", "Кубический\nсплайн")
            normalized = normalized.replace("Полиномиальная интерполяция", "Полиномиальная\nинтерполяция")
            normalized = normalized.replace("Линейная интерполяция", "Линейная\nинтерполяция")
            normalized = normalized.replace("Скользящая медиана", "Скользящая\nмедиана")
            abbreviated_method_names.append(normalized)

        has_damage_type = any(point.get("damage_type") for point in (hidden_points or []))
        total_width = self.CONTENT_WIDTH
        index_col_width = 18 * mm
        type_col_width = 28 * mm if has_damage_type else 0
        original_value_col_width = 26 * mm
        fixed_width = index_col_width + type_col_width + original_value_col_width

        available_for_methods = max(30 * mm, total_width - fixed_width)
        min_method_col_width = 24 * mm
        max_methods_per_table = max(1, int(available_for_methods // min_method_col_width))

        method_columns = list(zip(method_names, abbreviated_method_names))
        tables = []

        for chunk_index, method_chunk in enumerate(self._chunk_list(method_columns, max_methods_per_table), start=1):
            chunk_method_names = [item[0] for item in method_chunk]
            chunk_headers = [item[1] for item in method_chunk]

            header = ["Индекс"]
            if has_damage_type:
                header.append("Тип\nповреждения")
            header.extend(["Исходное\nзначение", *chunk_headers])
            rows = [header]

            for point in hidden_points or []:
                row = [self._safe_text(point.get("index"))]
                if has_damage_type:
                    row.append(self._safe_text(point.get("damage_type")))
                row.append(self._fmt_number(point.get("original_value")))
                predictions = point.get("predictions", {}) or {}
                for method_name in chunk_method_names:
                    row.append(self._fmt_number(predictions.get(method_name)))
                rows.append(row)

            method_col_width = available_for_methods / max(1, len(chunk_method_names))
            col_widths = [index_col_width]
            if has_damage_type:
                col_widths.append(type_col_width)
            col_widths.append(original_value_col_width)
            col_widths.extend([method_col_width] * len(chunk_method_names))

            table = self._build_standard_table(
                rows,
                col_widths=col_widths,
                center_columns=list(range(len(header))),
                word_wrap=True,
            )
            tables.append((chunk_index, len(self._chunk_list(method_columns, max_methods_per_table)), table))

        return tables

    def _build_hidden_points_section(self, evaluation_report: dict):
        scenario_reports = evaluation_report.get("scenario_reports", []) or []
        if not scenario_reports:
            scenario_reports = [evaluation_report]

        available_scenario_reports = [report for report in scenario_reports if report.get("run_summaries")]
        if not available_scenario_reports:
            return [self._paragraph("Детализация по повреждённым точкам отсутствует.", "body")]

        blocks = [
            self._paragraph(
                "В таблицах показано, какие точки искусственно повреждались в каждом испытании, их исходные значения и значения, восстановленные каждым методом.",
                "body",
            )
        ]

        for scenario_report in available_scenario_reports:
            scenario_name = self._safe_text(scenario_report.get("scenario_name", "Сценарий"))
            method_names = [
                result.get("method")
                for result in scenario_report.get("results", [])
                if result.get("method")
            ]
            blocks.extend([
                Spacer(1, 4 * mm),
                self._paragraph(f"Сценарий: {scenario_name}", "body"),
            ])
            for run_summary in scenario_report.get("run_summaries", []) or []:
                hidden_points = run_summary.get("damaged_points", []) or run_summary.get("hidden_points", []) or []
                table_chunks = self._build_hidden_points_tables(hidden_points, method_names)

                blocks.extend([
                    Spacer(1, 3 * mm),
                    self._paragraph(f"Испытание {self._safe_text(run_summary.get('run_index'))}", "body"),
                ])

                for chunk_index, total_chunks, table in table_chunks:
                    if total_chunks > 1:
                        blocks.extend([
                            self._paragraph(f"Методы {chunk_index} из {total_chunks}", "small"),
                            table,
                        ])
                    else:
                        blocks.append(table)

                    if chunk_index < total_chunks:
                        blocks.append(Spacer(1, 2 * mm))

        return blocks

    def _build_image_block(self, title: str, image_path: str):
        image_file = Path(image_path)
        if not image_file.exists():
            return self._paragraph(f"График «{title}» не найден: {image_path}", "small")

        max_width = 170 * mm
        max_height = 135 * mm
        image = Image(str(image_file))

        try:
            original_width, original_height = image.imageWidth, image.imageHeight
        except Exception:
            original_width, original_height = max_width, max_height

        if original_width and original_height:
            scale = min(max_width / original_width, max_height / original_height)
            image.drawWidth = original_width * scale
            image.drawHeight = original_height * scale
        else:
            image.drawWidth = max_width
            image.drawHeight = max_height

        return KeepTogether([
            self._paragraph(title, "body"),
            Spacer(1, 3 * mm),
            image,
        ])

    def export(
        self,
        output_path: str,
        evaluation_report: dict,
        source_name: str,
        total_points: int,
        analysis_stats: Optional[dict] = None,
        chart_images: Optional[list] = None,
    ) -> str:
        if not evaluation_report:
            raise ValueError("Нет данных оценки для формирования PDF-отчёта")

        analysis_stats = analysis_stats or {}
        output_file = Path(output_path).with_suffix(".pdf")
        output_file.parent.mkdir(parents=True, exist_ok=True)

        doc = SimpleDocTemplate(
            str(output_file),
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=16 * mm,
            bottomMargin=16 * mm,
            title="Отчёт по качеству восстановления временного ряда",
        )

        best_method = evaluation_report.get("best_method")
        generated_at = datetime.now().strftime("%d.%m.%Y %H:%M")

        scenario_reports = evaluation_report.get("scenario_reports", []) or []
        scenario_count = len(scenario_reports) if scenario_reports else 1

        story = [
            self._paragraph("Отчёт по качеству восстановления временного ряда", "title"),
            self._paragraph(f"Сформировано автоматически: {generated_at}", "subtitle"),
            self._paragraph("1. Общие сведения", "heading"),
            self._build_dataset_table(source_name, total_points, analysis_stats),
            Spacer(1, 6 * mm),
            self._paragraph("2. Параметры эксперимента", "heading"),
            self._styled_kv_table(
                [
                    ["Сценарий оценки", self._safe_text(evaluation_report.get('scenario_name', 'Случайные пропуски'))],
                    ["Повреждено точек за испытание", f"{evaluation_report.get('hidden_count', 0)} из {evaluation_report.get('valid_count', 0)}"],
                    ["Доля повреждения", f"{evaluation_report.get('hidden_percent', 0)}%"],
                    ["Количество испытаний", self._safe_text(evaluation_report.get('runs', 1))],
                    ["Количество сценариев", self._safe_text(scenario_count)],
                    [
                        "Лучший метод по RMSE",
                        self._safe_text(best_method.get('method') if best_method is not None else "не определён"),
                    ],
                ],
                col_widths=[55 * mm, 115 * mm],
            ),
            Spacer(1, 6 * mm),
            self._paragraph("3. Повреждённые точки и восстановленные значения", "heading"),
        ]

        story.extend(self._build_hidden_points_section(evaluation_report))
        story.extend([
            Spacer(1, 6 * mm),
            self._paragraph("4. Сравнение методов восстановления", "heading"),
        ])

        if scenario_count > 1:
            story.extend([
                self._paragraph("Сводные результаты по всем сценариям", "body"),
                self._build_results_table(evaluation_report),
            ])
            for scenario_report in scenario_reports:
                story.extend([
                    Spacer(1, 4 * mm),
                    self._paragraph(f"Результаты для сценария: {self._safe_text(scenario_report.get('scenario_name', 'Сценарий'))}", "body"),
                    self._build_results_table(scenario_report),
                ])
        else:
            story.append(self._build_results_table(evaluation_report))

        if chart_images:
            for item in chart_images:
                title = self._safe_text(item.get("title", "График"))
                image_path = item.get("path")
                if not image_path:
                    continue
                story.extend([
                    Spacer(1, 4 * mm),
                    self._build_image_block(title, image_path),
                ])

        interpretation_lines = [
            "Оценка выполнена на искусственно повреждённых точках ряда.",
            "В таблицах и на графиках показаны усреднённые значения метрик по всем испытаниям.",
        ]
        if scenario_count > 1:
            interpretation_lines.append("Дополнительно приведено сравнение методов отдельно для каждого сценария повреждения.")
        if best_method is not None:
            interpretation_lines.append(
                "Наименьшее среднее значение RMSE показал метод “{}”.".format(best_method.get("method", "неизвестный метод"))
            )
        else:
            interpretation_lines.append("Определить лучший метод автоматически не удалось.")

        story.extend([
            Spacer(1, 6 * mm),
            self._paragraph("5. Интерпретация результатов", "heading"),
            self._paragraph(" ".join(interpretation_lines), "body"),
        ])

        doc.build(story)
        return str(output_file)
