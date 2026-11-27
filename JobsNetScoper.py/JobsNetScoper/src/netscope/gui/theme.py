"""Central Qt palette and widget styling for light, dark and system appearance."""

from __future__ import annotations

import atexit
from pathlib import Path
import tempfile

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication


LIGHT = {
    "bg": "#edf1f5", "surface": "#ffffff", "surface_alt": "#f5f7fa",
    "border": "#dce3eb", "text": "#172b3b", "muted": "#5c6e7d",
    "accent": "#087f8c", "accent_soft": "#e2f3f3", "accent_text": "#ffffff",
    "positive": "#11764b", "warning": "#946009", "danger": "#bc3646",
    "grid": "#e1e7ef", "terminal": "#f7f9fc", "selection": "#d8eeef",
    "disabled": "#7d8996", "disabled_bg": "#ecf0f4", "dark": False,
}
DARK = {
    "bg": "#111820", "surface": "#18222d", "surface_alt": "#1d2a37",
    "border": "#334454", "text": "#e6edf4", "muted": "#a8b8c7",
    "accent": "#55cdd0", "accent_soft": "#193f46", "accent_text": "#10272b",
    "positive": "#75d6a5", "warning": "#efc16a", "danger": "#ff8894",
    "grid": "#263747", "terminal": "#111a24", "selection": "#234b56",
    "disabled": "#7c8d9e", "disabled_bg": "#273443", "dark": True,
}

_GLYPHS = None


def control_glyphs(tokens: dict) -> dict[str, str]:
    """Give styled Qt controls visible arrows/checks in source, zipapp and frozen apps."""
    global _GLYPHS
    if _GLYPHS is None:
        _GLYPHS = tempfile.TemporaryDirectory(prefix="JobsNetScoper-ui-")
        atexit.register(_GLYPHS.cleanup)
    mode = "dark" if tokens["dark"] else "light"
    shapes = {"down": "M3 5L8 10L13 5", "up": "M3 10L8 5L13 10", "check": "M3 8L6.5 11.5L13 4.5",
              "select": "M4.5 5.5L8 2L11.5 5.5M4.5 10.5L8 14L11.5 10.5"}
    paths = {}
    for name, shape in shapes.items():
        path = Path(_GLYPHS.name) / f"{mode}-{name}.svg"
        if not path.exists():
            color = tokens["accent_text"] if name == "check" else tokens["text"]
            path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16"><path d="{shape}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")
        paths[name] = path.as_posix()
    return paths


def tokens_for(mode: str) -> dict:
    """Return a detached palette so widgets cannot mutate global theme state."""
    return dict(DARK if mode == "dark" else LIGHT)


def choose_ui_font() -> QFont:
    """Use an installed CJK-capable native font without remote font loading."""
    available = set(QFontDatabase.families())
    families = ("PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC")
    font = QFont(next((name for name in families if name in available), QApplication.font().family()))
    font.setPointSizeF(10.5)
    return font


def stylesheet(t: dict) -> str:
    """Style actual Qt controls, including popup menus, headers and disabled states."""
    glyph = control_glyphs(t)
    header_fill = "#30363d" if t["dark"] else "#eff2f5"
    return f"""
QMainWindow, QDialog {{ background: {t['bg']}; color: {t['text']}; }}
QWidget {{ color: {t['text']}; }}
QWidget#appBody, QWidget#workspace {{ background: {t['bg']}; }}
QFrame#header {{ background: {t['surface']}; border-bottom: 1px solid {t['border']}; }}
QFrame#controlPanel, QFrame#detailsPanel, QFrame#contentPanel, QFrame#logPanel {{
    background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px;
}}
QFrame#sideInner {{ background: {t['surface']}; border: none; }}
QLabel {{ background: transparent; border: none; }}
QLabel#brandTitle {{ font-size: 23px; font-weight: 700; }}
QLabel#brandSub, QLabel#muted, QLabel#legendLabel {{ color: {t['muted']}; }}
QLabel#sectionTitle {{ font-size: 14px; font-weight: 650; }}
QLabel#detailTitle {{ font-size: 19px; font-weight: 650; }}
QLabel#badge {{ color: {t['accent']}; background: {t['accent_soft']}; padding: 4px 9px; border-radius: 5px; }}
QFrame#modeBadge {{ color: {t['accent']}; background: {t['accent_soft']}; border: 1px solid {t['accent_soft']}; border-radius: 6px; font-size: 16px; font-weight: 600; }}
QLabel#headerFieldLabel {{ color: {t['text']}; font-size: 16px; font-weight: 650; }}
QLabel#banner {{ background: {t['surface_alt']}; color: {t['muted']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 7px 10px; }}
QLabel#banner[severity="warning"] {{ color: {t['warning']}; }}
QLabel#banner[severity="error"] {{ color: {t['danger']}; }}
QPushButton, QToolButton {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 7px 11px; min-height: 20px; }}
QPushButton[dataTool="true"] {{ padding: 7px 5px; }}
QPushButton[dataTool="true"]::menu-indicator {{ width: 8px; subcontrol-position: right center; right: 3px; }}
QPushButton:hover, QToolButton:hover {{ background: {t['surface_alt']}; border-color: {t['accent']}; }}
QPushButton:pressed, QToolButton:pressed, QToolButton:checked {{ background: {t['accent_soft']}; color: {t['accent']}; }}
QPushButton:focus, QToolButton:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 2px solid {t['accent']}; }}
QPushButton#primary {{ background: {t['accent']}; color: {t['accent_text']}; border-color: {t['accent']}; font-weight: 650; min-height: 28px; }}
QPushButton#primary:hover {{ background: {t['positive']}; border-color: {t['positive']}; }}
QPushButton#danger {{ color: {t['danger']}; }}
QPushButton:disabled, QToolButton:disabled {{ background: {t['disabled_bg']}; color: {t['disabled']}; border-color: {t['border']}; }}
QPushButton#primary:disabled {{ background: {t['disabled_bg']}; color: {t['disabled']}; border-color: {t['border']}; }}
QPushButton#danger:disabled {{ color: {t['disabled']}; }}
QToolButton::menu-indicator {{ width: 8px; height: 8px; subcontrol-position: right center; right: 4px; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 5px; padding: 6px 8px; min-height: 21px; selection-background-color: {t['selection']}; selection-color: {t['text']}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ background: {t['disabled_bg']}; color: {t['disabled']}; }}
QComboBox {{ padding-right: 28px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: top right; width: 24px; border-left: 1px solid {t['border']}; }}
QComboBox::down-arrow {{ image: url("{glyph['down']}"); width: 12px; height: 12px; }}
QComboBox[headerChoice="true"] {{ background: {header_fill}; border: 1px solid transparent; border-radius: 7px; font-size: 16px; font-weight: 600; padding: 4px 2px 4px 10px; }}
QComboBox[headerChoice="true"]:hover {{ border-color: {t['border']}; }}
QComboBox[headerChoice="true"]:focus {{ border: 2px solid {t['accent']}; }}
QComboBox[headerChoice="true"]::drop-down {{ width: 28px; border: none; }}
QComboBox[headerChoice="true"]::down-arrow {{ image: url("{glyph['select']}"); width: 12px; height: 16px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ width: 18px; subcontrol-origin: border; subcontrol-position: top right; border-left: 1px solid {t['border']}; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ width: 18px; subcontrol-origin: border; subcontrol-position: bottom right; border-left: 1px solid {t['border']}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{glyph['up']}"); width: 11px; height: 11px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{glyph['down']}"); width: 11px; height: 11px; }}
QCheckBox {{ spacing: 7px; color: {t['text']}; background: transparent; min-height: 20px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {t['muted']}; border-radius: 3px; background: {t['surface']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url("{glyph['check']}"); }}
QCheckBox::indicator:disabled {{ background: {t['disabled_bg']}; border-color: {t['border']}; }}
QTabWidget::pane {{ border: none; background: {t['surface']}; }}
QTabBar::tab {{ color: {t['muted']}; background: transparent; padding: 10px 16px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {t['accent']}; border-bottom-color: {t['accent']}; font-weight: 650; }}
QTabBar::tab:hover {{ background: {t['surface_alt']}; }}
QTableView {{ background: {t['surface']}; alternate-background-color: {t['surface_alt']}; color: {t['text']}; border: none; gridline-color: {t['border']}; selection-background-color: {t['selection']}; selection-color: {t['text']}; }}
QTableView::item {{ padding: 9px 8px; border-bottom: 1px solid {t['border']}; }}
QTableView::item:focus {{ border: 1px solid {t['accent']}; }}
QHeaderView {{ background: {t['surface_alt']}; }}
QHeaderView::section {{ background: {t['surface_alt']}; color: {t['muted']}; padding: 9px 8px; border: none; border-bottom: 1px solid {t['border']}; font-weight: 600; }}
QTableCornerButton::section {{ background: {t['surface_alt']}; border: none; border-bottom: 1px solid {t['border']}; }}
QScrollArea {{ border: none; background: {t['surface']}; }}
QScrollBar:vertical {{ background: {t['surface_alt']}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {t['border']}; min-height: 28px; border-radius: 4px; margin: 1px; }}
QScrollBar::handle:vertical:hover {{ background: {t['muted']}; }}
QScrollBar:horizontal {{ background: {t['surface_alt']}; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; min-width: 28px; border-radius: 4px; margin: 1px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QPlainTextEdit, QTextEdit {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 5px; selection-background-color: {t['selection']}; selection-color: {t['text']}; padding: 7px; }}
QPlainTextEdit#terminal {{ background: {t['terminal']}; border: none; border-top: 1px solid {t['border']}; border-radius: 0; padding: 8px 12px; }}
QProgressBar {{ border: none; background: {t['surface_alt']}; color: {t['muted']}; border-radius: 3px; min-height: 5px; max-height: 5px; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 3px; }}
QSplitter::handle {{ background: {t['bg']}; }}
QSplitter::handle:hover {{ background: {t['border']}; }}
QMenuBar {{ background: {t['surface']}; color: {t['text']}; }}
QMenuBar::item:selected {{ background: {t['selection']}; }}
QMenu {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 5px; }}
QMenu::item {{ padding: 7px 24px; border-radius: 4px; }}
QMenu::item:selected {{ background: {t['selection']}; }}
QMenu::item:disabled {{ color: {t['disabled']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px; }}
QToolTip {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px; }}
QStatusBar {{ background: {t['surface']}; color: {t['muted']}; border-top: 1px solid {t['border']}; }}
QGroupBox {{ background: transparent; border: 1px solid {t['border']}; border-radius: 6px; margin-top: 12px; padding-top: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {t['muted']}; padding: 0 4px; }}
"""


class ThemeManager(QObject):
    """Listen for real OS appearance changes without overriding a manual choice."""

    changed = Signal(dict)

    def __init__(self, app: QApplication, preferences):
        super().__init__(app)
        self.app = app
        self.preferences = preferences
        self.mode = preferences.get("theme", "system")
        if self.mode not in ("system", "light", "dark"):
            self.mode = "system"
        self.tokens = tokens_for("light")
        self.app.setStyle("Fusion")
        self.app.setFont(choose_ui_font())
        hints = app.styleHints()
        hints.colorSchemeChanged.connect(self._system_changed)
        self.apply()

    def _system_changed(self, _scheme):
        """Delay until Qt has applied the new native system palette."""
        if self.mode == "system":
            QTimer.singleShot(0, self.apply)

    def set_mode(self, mode: str):
        """Persist an explicit choice and recolor all application widgets."""
        if mode not in ("system", "light", "dark"):
            return
        self.mode = mode
        self.preferences.set("theme", mode)
        self.preferences.flush()
        self.apply()

    def apply(self):
        """Apply global palette, QSS and notify graph/log renderers together."""
        actual = self.mode
        if actual == "system":
            actual = "dark" if self.app.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"
        t = tokens_for(actual)
        p = QPalette()
        mapping = {
            QPalette.ColorRole.Window: "bg", QPalette.ColorRole.WindowText: "text",
            QPalette.ColorRole.Base: "surface", QPalette.ColorRole.AlternateBase: "surface_alt",
            QPalette.ColorRole.ToolTipBase: "surface", QPalette.ColorRole.ToolTipText: "text",
            QPalette.ColorRole.Text: "text", QPalette.ColorRole.Button: "surface",
            QPalette.ColorRole.ButtonText: "text", QPalette.ColorRole.BrightText: "text",
            QPalette.ColorRole.Highlight: "selection", QPalette.ColorRole.HighlightedText: "text",
            QPalette.ColorRole.PlaceholderText: "muted", QPalette.ColorRole.Link: "accent",
        }
        for role, key in mapping.items():
            p.setColor(role, QColor(t[key]))
        for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
            p.setColor(QPalette.ColorGroup.Disabled, role, QColor(t["disabled"]))
        self.app.setPalette(p)
        self.app.setStyleSheet(stylesheet(t))
        self.tokens = t
        self.changed.emit(dict(t))
