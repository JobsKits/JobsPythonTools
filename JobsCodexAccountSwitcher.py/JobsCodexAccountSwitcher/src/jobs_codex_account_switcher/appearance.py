"""账户面板、提示与确认按钮的主题配色。Created by Jobs."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPalette, QRadialGradient
from PySide6.QtWidgets import QApplication

GLASS = 3


def paint_glass(painter, rect, dark, translucent):
    """在系统材质上叠加冷色透光层，渐变坐标始终锚定整窗。"""
    width, height = rect.width(), rect.height()
    base = QLinearGradient(0, 0, width, height)
    colors = ('#172f4a', '#213456', '#272343') if dark else ('#b7e4ff', '#cedcff', '#ddd5ff')
    for stop, value in zip((0, .52, 1), colors):
        color = QColor(value)
        if translucent:
            color.setAlpha(142)
        base.setColorAt(stop, color)
    painter.fillRect(rect, base)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    # 高光与阴影落在控件后方，文字、图标不参与混合。
    for x, y, radius, tint in (
        (.90, .04, .63, '#35469b' if dark else '#9fafff'),
        (.04, .70, .58, '#08586c' if dark else '#75d9ef'),
        (.22, -.08, .48, '#195279' if dark else '#e3faff'),
        (.94, .92, .56, '#4d3e84' if dark else '#c5a7ff'),
    ):
        light = QRadialGradient(x * width, y * height, radius * width)
        color = QColor(tint)
        color.setAlpha(168)
        light.setColorAt(0, color)
        color.setAlpha(0)
        light.setColorAt(1, color)
        painter.fillRect(rect, light)


def glass_controls(dark):
    """仅覆盖面板控件，确认框保留独立的操作颜色。"""
    text, muted = ('#f2f7ff', '#d0e1f6') if dark else ('#102846', '#304a69')
    edge, shadow = ('#7391b4', '#233855') if dark else ('#f6fcff', '#94b2d5')
    surface = 'rgba(19, 32, 58, 145)' if dark else 'rgba(255, 255, 255, 145)'
    field = 'rgba(13, 26, 48, 160)' if dark else 'rgba(255, 255, 255, 167)'
    top = 'rgba(126, 167, 216, 115)' if dark else 'rgba(255, 255, 255, 221)'
    bottom = 'rgba(64, 93, 140, 115)' if dark else 'rgba(230, 244, 255, 121)'
    hover = '#446792' if dark else '#f1fbff'
    focus = '#7cdafa' if dark else '#1060ae'
    return f"""
        QWidget#accountPanel > QLineEdit, QStackedWidget#accounts {{
            background: {field}; color: {text}; border: 1px solid {edge};
            border-top-color: {shadow}; border-radius: 9px; padding: 4px 9px;
        }}
        QWidget#accountPanel > QLineEdit:focus {{
            border: 1px solid {focus};
        }}
        QStackedWidget#accounts {{
            background: {surface}; border-top-color: {edge}; border-bottom-color: {shadow};
            border-radius: 15px; padding: 5px;
        }}
        QStackedWidget#accounts QListWidget {{
            background: transparent; border: 1px solid transparent; border-radius: 10px; color: {text};
        }}
        QStackedWidget#accounts QListWidget:focus {{ border-color: {focus}; }}
        QStackedWidget#accounts QListWidget::item {{
            padding: 5px 8px; border-radius: 7px;
        }}
        QStackedWidget#accounts QListWidget::item:hover {{ background: {bottom}; }}
        QStackedWidget#accounts QListWidget::item:selected {{ background: #1767bc; color: white; }}
        QWidget#accountPanel > QPushButton, QPushButton#reload, QWidget#accountPanel > QComboBox {{
            background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {bottom});
            border: 1px solid {edge}; border-bottom-color: {shadow}; border-radius: 12px;
            color: {text}; padding: 5px 12px;
        }}
        QWidget#accountPanel > QComboBox {{ padding: 4px 11px; }}
        QWidget#accountPanel > QComboBox::drop-down {{
            border: none; background: transparent; width: 23px;
        }}
        QWidget#accountPanel > QPushButton:hover, QPushButton#reload:hover,
        QWidget#accountPanel > QComboBox:hover {{ background: {hover}; }}
        QWidget#accountPanel > QPushButton:focus, QPushButton#reload:focus,
        QWidget#accountPanel > QComboBox:focus {{ border-color: {focus}; }}
        QWidget#accountPanel > QPushButton:pressed, QPushButton#reload:pressed {{
            background: {field}; border-color: {focus};
        }}
        QWidget#accountPanel > QPushButton:disabled, QPushButton#reload:disabled {{
            background: {bottom}; color: {muted}; border-color: transparent;
        }}
        QLabel#accountStatus {{ color: {muted}; }}
    """


def style_confirmation(yes, no):
    """按按钮职责着色，保留 Qt 的平台顺序和默认焦点。"""
    for button, base, hover, pressed in (
        (no, '#0969c7', '#0859ae', '#064889'),
        (yes, '#c53235', '#b12629', '#941d21'),
    ):
        button.setStyleSheet(f"""
            QPushButton {{ color: white; background: {base}; font-weight: bold;
                           border: 2px solid transparent; border-radius: 6px;
                           min-width: 64px; padding: 5px 12px; }}
            QPushButton:hover {{ background: {hover}; }}
            QPushButton:pressed {{ background: {pressed}; }}
            QPushButton:focus {{ border-color: palette(window-text); }}
        """)


def apply_appearance(mode):
    app = QApplication.instance()
    dark = mode == 2 or (mode in (0, GLASS) and app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    palette = QPalette()
    roles = QPalette.ColorRole
    colors = {
        roles.Window: '#202124' if dark else '#f5f6f8',
        roles.WindowText: '#f1f3f4' if dark else '#202124',
        roles.Base: '#292b2f' if dark else '#ffffff',
        roles.AlternateBase: '#34373d' if dark else '#eef1f5',
        roles.Text: '#f1f3f4' if dark else '#202124',
        roles.Button: '#34373d' if dark else '#e7eaf0',
        roles.ButtonText: '#f1f3f4' if dark else '#202124',
        roles.Highlight: '#1767bc', roles.HighlightedText: '#ffffff',
        roles.ToolTipBase: '#292b2f' if dark else '#ffffff',
        roles.ToolTipText: '#c0c8d4' if dark else '#505967',
        roles.PlaceholderText: '#aab0b8' if dark else '#626975',
        roles.Light: '#565b65' if dark else '#ffffff',
        roles.Mid: '#41454d' if dark else '#bac1cc',
        roles.Dark: '#151619' if dark else '#8b929e',
        roles.Shadow: '#111111' if dark else '#646a74',
        roles.Link: '#91c3ff' if dark else '#155ca8',
    }
    if mode == GLASS:
        colors.update({
            roles.Window: '#1f2b3a' if dark else '#ebf3fa',
            roles.WindowText: '#f2f7ff' if dark else '#102846',
            roles.Base: '#263749' if dark else '#fbfdff',
            roles.Button: '#344960' if dark else '#deebfa',
            roles.Mid: '#546c85' if dark else '#aec4da',
        })
    for role, color in colors.items():
        palette.setColor(role, QColor(color))
    for role in (roles.Text, roles.WindowText, roles.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor('#969aa4' if dark else '#727987'))
    app.setPalette(palette)
    return dark

