from pathlib import Path

from PyQt5.QtGui import QColor, QPalette
import pyqtgraph as pg


THEME = {
    "bg": "#202123",
    "surface": "#2a2b32",
    "surface_alt": "#31343b",
    "surface_soft": "#26282f",
    "surface_hover": "#383c45",
    "surface_pressed": "#24262d",
    "border": "#444954",
    "border_soft": "#363a44",
    "text": "#f2f4f8",
    "text_muted": "#b8bec9",
    "text_dim": "#8e95a1",
    "accent": "#9aa1ad",
    "accent_hover": "#ffffff",
    "accent_pressed": "#d8dde6",
    "selection": "#3a3f49",
    "success": "#2fd06f",
    "warning": "#ff5252",
    "danger": "#ff3b3b",
    "shadow": "#141517",
}


PLOT_STYLE = {
    "background": THEME["bg"],
    "foreground": THEME["text"],
    "line_color": "#f2f2f2",
    "point_brush": "#d8d8d8",
    "point_pen": "#d8d8d8",
    "changed_brush": THEME["success"],
    "changed_pen": THEME["success"],
    "missing_brush": THEME["warning"],
    "missing_pen": THEME["warning"],
    "outlier_brush": THEME["danger"],
    "outlier_pen": THEME["danger"],
    "label_color": THEME["text_muted"],
    "hover_text_color": THEME["text"],
    "hover_border_color": THEME["border"],
    "hover_fill": (38, 41, 47, 236),
}


def get_dark_palette():
    dark_palette = QPalette()

    dark_palette.setColor(QPalette.Window, QColor(THEME["bg"]))
    dark_palette.setColor(QPalette.WindowText, QColor(THEME["text"]))
    dark_palette.setColor(QPalette.Base, QColor(THEME["surface_soft"]))
    dark_palette.setColor(QPalette.AlternateBase, QColor(THEME["surface_alt"]))
    dark_palette.setColor(QPalette.ToolTipBase, QColor(THEME["surface_alt"]))
    dark_palette.setColor(QPalette.ToolTipText, QColor(THEME["text"]))
    dark_palette.setColor(QPalette.Text, QColor(THEME["text"]))
    dark_palette.setColor(QPalette.Button, QColor(THEME["surface_alt"]))
    dark_palette.setColor(QPalette.ButtonText, QColor(THEME["text"]))
    dark_palette.setColor(QPalette.BrightText, QColor(THEME["danger"]))
    dark_palette.setColor(QPalette.Link, QColor(THEME["accent"]))
    dark_palette.setColor(QPalette.Highlight, QColor(THEME["selection"]))
    dark_palette.setColor(QPalette.HighlightedText, QColor(THEME["text"]))
    dark_palette.setColor(QPalette.PlaceholderText, QColor(THEME["text_dim"]))

    return dark_palette


def apply_plot_style():
    pg.setConfigOptions(
        background=PLOT_STYLE["background"],
        foreground=PLOT_STYLE["foreground"],
        antialias=True,
    )
    pg.setConfigOption("background", PLOT_STYLE["background"])
    pg.setConfigOption("foreground", PLOT_STYLE["foreground"])


def get_stylesheet():
    arrow_path = (Path(__file__).resolve().parent / "assets" / "combo_arrow.svg").as_posix()
    theme = THEME
    stylesheet = f"""
        QWidget {{
            background-color: {theme['bg']};
            color: {theme['text']};
            selection-background-color: {theme['selection']};
            selection-color: {theme['text']};
            outline: 0;
            font-size: 13px;
            font-family: 'Segoe UI', 'Inter', 'Arial';
        }}

        QMainWindow, QDialog, QFileDialog, QInputDialog, QMessageBox {{
            background-color: {theme['bg']};
            color: {theme['text']};
        }}

        QWidget#CentralCanvas {{
            background-color: {theme['bg']};
        }}

        QWidget#TopBarPanel,
        QWidget#StatCard {{
            background-color: {theme['surface']};
            border: 1px solid {theme['border']};
            border-radius: 18px;
        }}

        QWidget#ContentPanel {{
            background-color: transparent;
        }}

        QWidget#SidebarPanel,
        QWidget#DataSidebarPanel {{
            background-color: transparent;
        }}

        QWidget#MetricsTablePanel {{
            background-color: {theme['surface']};
            border: 1px solid {theme['border']};
            border-radius: 18px;
        }}

        QWidget#TopBarActions {{
            background: transparent;
        }}

        QWidget#GraphControlsPanel {{
            background-color: {theme['surface']};
            border: none;
            border-radius: 0;
        }}

        QStackedWidget#FileExplorerStack,
        QWidget#FileExplorerPlaceholder {{
            background-color: {theme['surface']};
            border: 1px solid {theme['border']};
            border-radius: 16px;
        }}

        QLabel#FolderPathLabel {{
            color: {theme['text_muted']};
            font-size: 11px;
        }}

        QLabel {{
            color: {theme['text']};
            background: transparent;
        }}

        QLabel#WindowTitleLabel {{
            font-size: 24px;
            font-weight: 600;
            letter-spacing: 0.35px;
        }}

        QLabel#WindowSubtitleLabel,
        QLabel#InfoLabel,
        QLabel#MutedTextLabel,
        QLabel#TopBarMetaLabel,
        QLabel#StatCaptionLabel {{
            color: {theme['text_muted']};
            font-size: 11px;
        }}

        QLabel#SectionTitleLabel,
        QLabel#FormulaTitleLabel {{
            color: {theme['text']};
            font-size: 13px;
            font-family: 'Segoe UI', 'Inter', 'Arial';
            font-weight: 600;
            letter-spacing: 0.2px;
        }}

        QLabel#TopBarBadge {{
            background-color: {theme['surface_soft']};
            border: 1px solid {theme['border']};
            border-radius: 13px;
            padding: 8px 13px;
            color: {theme['text']};
            font-weight: 600;
        }}

        QLabel#StatValueLabel {{
            color: {theme['text']};
            font-size: 24px;
            font-weight: 600;
        }}

        QLabel#FormulaCardLabel,
        QLabel#ImagePreviewLabel {{
            background-color: {theme['surface_soft']};
            color: {theme['text_muted']};
            border: 1px solid {theme['border']};
            border-radius: 16px;
            padding: 14px;
        }}


        QTextEdit#MessageTextView {{
            background-color: {theme['surface']};
            color: {theme['text']};
            border: 1px solid {theme['border']};
            border-radius: 16px;
            padding: 14px 16px;
            selection-background-color: {theme['selection']};
        }}

        QMenuBar {{
            background-color: {theme['bg']};
            color: {theme['text_muted']};
            border-bottom: 1px solid {theme['border_soft']};
            padding: 4px 8px;
        }}

        QMenuBar::item {{
            background-color: transparent;
            color: {theme['text_muted']};
            padding: 8px 10px;
            border-radius: 8px;
            margin: 0 2px;
        }}

        QMenuBar::item:selected {{
            background-color: {theme['surface_hover']};
            color: {theme['text']};
        }}

        QMenu {{
            background-color: {theme['surface']};
            color: {theme['text']};
            border: 1px solid {theme['border']};
            border-radius: 12px;
            padding: 8px;
        }}

        QMenu::separator {{
            height: 1px;
            background: {theme['border_soft']};
            margin: 6px 10px;
        }}

        QMenu::item {{
            padding: 8px 12px;
            border-radius: 8px;
        }}

        QMenu::item:selected {{
            background-color: {theme['surface_hover']};
        }}

        QGroupBox {{
            background-color: {theme['surface']};
            color: {theme['text']};
            border: 1px solid {theme['border']};
            border-radius: 18px;
            margin-top: 16px;
            padding: 13px 12px 11px 12px;
            font-weight: 600;
        }}

        QGroupBox::title {{
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 14px;
            padding: 2px 8px 2px 8px;
            min-height: 16px;
            color: {theme['text_muted']};
            background-color: transparent;
            border: none;
        }}

        QLineEdit,
        QPlainTextEdit,
        QTextEdit,
        QAbstractSpinBox,
        QDateEdit,
        QTimeEdit,
        QDateTimeEdit {{
            background-color: {theme['surface_soft']};
            color: {theme['text']};
            border: 1px solid {theme['border']};
            border-radius: 12px;
            padding: 8px 10px;
            selection-background-color: {theme['selection']};
        }}

        QLineEdit:hover,
        QPlainTextEdit:hover,
        QTextEdit:hover,
        QAbstractSpinBox:hover,
        QDateEdit:hover,
        QTimeEdit:hover,
        QDateTimeEdit:hover,
        QComboBox:hover {{
            border-color: {theme['accent']};
        }}

        QLineEdit:focus,
        QPlainTextEdit:focus,
        QTextEdit:focus,
        QAbstractSpinBox:focus,
        QDateEdit:focus,
        QTimeEdit:focus,
        QDateTimeEdit:focus,
        QComboBox:focus {{
            border: 1px solid {theme['accent']};
        }}

        QComboBox {{
            background-color: {theme['surface_soft']};
            color: {theme['text']};
            border: 1px solid {theme['border']};
            border-radius: 12px;
            padding: 8px 34px 8px 10px;
            min-height: 22px;
        }}

        QComboBox::drop-down {{
            subcontrol-origin: padding;
            subcontrol-position: top right;
            width: 28px;
            border-left: 1px solid {theme['border_soft']};
            background-color: transparent;
        }}

        QComboBox::down-arrow {{
            image: url({arrow_path});
            width: 12px;
            height: 12px;
            margin-right: 8px;
        }}

        QComboBox#CompactModeCombo {{
            min-width: 168px;
            padding: 6px 28px 6px 12px;
            border-radius: 13px;
            background-color: {theme['surface']};
            border: 1px solid {theme['border']};
        }}

        QComboBox#CompactModeCombo:hover {{
            background-color: {theme['surface_hover']};
            border-color: {theme['accent']};
        }}

        QComboBox QAbstractItemView,
        QAbstractItemView,
        QListView,
        QTreeView {{
            background-color: {theme['surface_soft']};
            color: {theme['text']};
            border: 1px solid {theme['border']};
            selection-background-color: {theme['selection']};
            selection-color: {theme['text']};
            alternate-background-color: {theme['surface_alt']};
        }}

        QListView::item:hover,
        QTreeView::item:hover {{
            background-color: {theme['surface_hover']};
        }}

        QTreeView#FileTree {{
            border-radius: 16px;
            padding: 6px;
            background-color: {theme['surface']};
        }}

        QTreeView#FileTree::item {{
            height: 28px;
            border-radius: 8px;
            padding-left: 6px;
        }}

        QTableWidget {{
            background-color: {theme['surface_soft']};
            color: {theme['text']};
            gridline-color: {theme['border_soft']};
            selection-background-color: {theme['selection']};
            border: 1px solid {theme['border']};
            border-radius: 16px;
        }}

        QTableWidget#DataTable {{
            background-color: {theme['surface']};
            alternate-background-color: {theme['surface_alt']};
            border: 1px solid {theme['border']};
            border-radius: 14px;
        }}

        QTableWidget#MetricsTable {{
            background-color: {theme['surface']};
            alternate-background-color: {theme['surface_alt']};
            border: none;
            border-radius: 12px;
        }}

        QTableWidget::item {{
            padding: 8px 10px;
        }}

        QTableWidget::item:selected {{
            background-color: {theme['selection']};
            color: {theme['text']};
        }}

        QHeaderView::section {{
            background-color: {theme['surface_alt']};
            color: {theme['text_muted']};
            padding: 9px 12px;
            border: none;
            border-bottom: 1px solid {theme['border_soft']};
            border-right: 1px solid {theme['border_soft']};
            font-weight: 600;
        }}

        QTableWidget#MetricsTable QHeaderView::section {{
            padding: 8px 10px;
        }}

        QTableWidget#MetricsTable QTableCornerButton::section {{
            background-color: {theme['surface_alt']};
            border: none;
            border-bottom: 1px solid {theme['border_soft']};
            border-right: 1px solid {theme['border_soft']};
        }}

        QStatusBar {{
            background-color: {theme['bg']};
            color: {theme['text_muted']};
            border-top: 1px solid {theme['border_soft']};
        }}

        QPushButton {{
            background-color: {theme['surface_alt']};
            color: {theme['text']};
            border: 1px solid {theme['border']};
            border-radius: 12px;
            padding: 8px 14px;
            min-height: 20px;
        }}

        QPushButton:hover {{
            background-color: {theme['surface_hover']};
            border-color: {theme['accent']};
        }}

        QPushButton:pressed {{
            background-color: {theme['surface_pressed']};
        }}

        QPushButton#TopBarActionButton,
        QPushButton#TopBarPrimaryButton {{
            border-radius: 13px;
            padding: 7px 13px;
            min-height: 16px;
            font-size: 12px;
        }}

        QPushButton#TopBarActionButton {{
            background-color: {theme['surface']};
            color: {theme['text_muted']};
        }}

        QPushButton#TopBarActionButton:hover {{
            color: {theme['text']};
            background-color: {theme['surface_hover']};
            border-color: {theme['accent']};
        }}

        QPushButton#TopBarPrimaryButton {{
            background-color: {theme['text']};
            color: {theme['bg']};
            border: 1px solid {theme['text']};
            font-weight: 600;
        }}

        QPushButton#TopBarPrimaryButton:hover {{
            background-color: {theme['accent_hover']};
            border-color: {theme['accent_hover']};
            color: {theme['bg']};
        }}

        QPushButton#TopBarPrimaryButton:pressed {{
            background-color: {theme['accent_pressed']};
            border-color: {theme['accent_pressed']};
        }}

        QPushButton#FileDropPlaceholder {{
            background-color: {theme['surface_soft']};
            color: {theme['text_muted']};
            border: 1px dashed {theme['border']};
            border-radius: 18px;
            padding: 10px 26px;
            min-height: 0;
            font-size: 14px;
            text-align: center;
        }}

        QPushButton#FileDropPlaceholder:hover {{
            background-color: {theme['surface_alt']};
            color: {theme['text']};
            border-color: {theme['accent']};
        }}

        QFileDialog QListView,
        QFileDialog QTreeView,
        QInputDialog QListView,
        QInputDialog QComboBox QAbstractItemView {{
            background-color: {theme['surface_soft']};
            color: {theme['text']};
            border: 1px solid {theme['border']};
        }}

        QScrollArea {{
            background-color: {theme['surface_soft']};
            border: 1px solid {theme['border']};
            border-radius: 14px;
        }}

        QScrollBar:vertical {{
            background-color: {theme['surface']};
            width: 12px;
            border: none;
        }}

        QScrollBar::handle:vertical {{
            background-color: {theme['border']};
            min-height: 28px;
            border-radius: 6px;
        }}

        QScrollBar::handle:vertical:hover {{
            background-color: {theme['text_dim']};
        }}

        QScrollBar:horizontal {{
            background-color: {theme['surface']};
            height: 12px;
            border: none;
        }}

        QScrollBar::handle:horizontal {{
            background-color: {theme['border']};
            min-width: 28px;
            border-radius: 6px;
        }}

        QScrollBar::handle:horizontal:hover {{
            background-color: {theme['text_dim']};
        }}

        QSplitter#WorkspaceSplitter::handle {{
            background-color: transparent;
            border: none;
            margin: 0;
        }}

        QSplitter#WorkspaceSplitter::handle:hover {{
            background-color: transparent;
        }}

        QSplitter#WorkspaceSplitter::handle:pressed {{
            background-color: transparent;
        }}

        QSplitter::handle {{
            background-color: {theme['border_soft']};
            border: none;
        }}

        QSplitter::handle:hover {{
            background-color: {theme['border']};
        }}

        QSplitter::handle:pressed {{
            background-color: {theme['text_dim']};
        }}
    """
    return stylesheet
