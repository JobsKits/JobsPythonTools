"""主题和语言共用一个向下展开的列表，保留 Qt 选择器的模型和信号。Created by Jobs."""

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFrame,
                               QGraphicsDropShadowEffect, QListView)


def add_languages(combo, languages):
    """国旗只用于显示，读屏名称和持久化值仍使用语言自称与原代码。"""
    flags = Path(__file__).with_name('flags')
    countries = {'zh-CN': 'cn', 'zh-TW': 'cn', 'bo': 'cn', 'en': 'us', 'ja': 'jp', 'ko': 'kr'}
    combo.setIconSize(QSize(20, 15))
    for code, name in languages.items():
        path = str(flags / (countries.get(code, code) + '.svg'))
        icon = QIcon(path)
        icon.addFile(path, mode=QIcon.Mode.Selected)
        combo.addItem(icon, name, code)


class PreferenceCombo(QComboBox):
    """使用窗口内的下拉列表，避免系统菜单把当前行盖在按钮上。"""

    def __init__(self, popup):
        super().__init__()
        self.popup = popup

    def showPopup(self):
        self.popup.open_for(self)

    def hidePopup(self):
        if self.popup.combo is self:
            self.popup.collapse()
        super().hidePopup()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.popup.combo is self:
                self.hidePopup()
            else:
                self.showPopup()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F4,
                           Qt.Key.Key_Down, Qt.Key.Key_Up):
            self.showPopup()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.window().backdrop.decorated:
            x, y = self.width() - 15, self.height() / 2
            with QPainter(self) as painter:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(QPen(self.palette().buttonText().color(), 1.6))
                painter.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


class PreferencePopup(QFrame):
    """固定列表的最终尺寸，只改变外框高度，避免动画期间文字和滚动位置跳动。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.hide()
        self.setObjectName('preferencePopup')
        self.combo = None
        self.view = QListView(self)
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setMouseTracking(True)
        self.view.setUniformItemSizes(True)
        self.view.entered.connect(self.view.setCurrentIndex)
        self.view.clicked.connect(self.choose)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 18, 45, 62))
        self.setGraphicsEffect(shadow)
        self.animation = QVariantAnimation(self, duration=120)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self.setFixedHeight)
        self.animation.finished.connect(self.finish_animation)

    def open_for(self, combo):
        if not combo.count() or not combo.isEnabled():
            return
        if self.combo:
            self.dismiss()
        panel = self.parentWidget()
        panel.layout().activate()
        anchor = combo.mapTo(panel, QPoint(0, combo.height()))
        origin = panel.mapToGlobal(anchor)
        screen = QApplication.screenAt(origin) or combo.screen()
        room = min(panel.height() - anchor.y(), screen.availableGeometry().bottom() + 1 - origin.y()) - 8
        row = max(30, combo.fontMetrics().height() + 10)
        padding = 5
        rows = min(combo.count(), (room - 2 * padding) // row)
        if rows < 1:
            return
        extra = self.view.verticalScrollBar().sizeHint().width() if rows < combo.count() else 0
        widest = max(combo.fontMetrics().horizontalAdvance(combo.itemText(i)) for i in range(combo.count()))
        if not combo.itemIcon(0).isNull():
            widest += combo.iconSize().width() + 6
        width = min(panel.width() - 16, max(combo.width(), widest + 32 + extra))
        self.setFixedWidth(width)
        self.setFixedHeight(0)
        self.setStyleSheet(f"""
            QFrame#preferencePopup {{
                background: palette(base); border: 1px solid palette(mid); border-radius: 10px;
            }}
            QListView {{
                background: palette(base); color: palette(text); border: none; outline: none;
                selection-background-color: palette(highlight); selection-color: palette(highlighted-text);
            }}
            QListView::item {{ height: {row}px; padding: 0 9px; border-radius: 6px; }}
            QListView::item:selected {{ background: palette(highlight); color: palette(highlighted-text); }}
        """)
        self.combo = combo
        self.view.setAccessibleName(combo.accessibleName())
        self.view.setIconSize(combo.iconSize())
        self.view.setGeometry(padding, padding, width - 2 * padding, rows * row)
        previous = self.view.selectionModel()
        self.view.setModel(combo.model())
        if previous and previous != self.view.selectionModel():
            previous.deleteLater()
        index = combo.model().index(combo.currentIndex(), combo.modelColumn())
        self.view.setCurrentIndex(index)
        self.view.scrollTo(index)
        self.raise_()
        self.show()
        self.view.setFocus(Qt.FocusReason.PopupFocusReason)
        QApplication.instance().installEventFilter(self)
        self.align_to_combo()
        self.animate(rows * row + 2 * padding)

    def align_to_combo(self):
        # 主题或字号变化可能在下一轮布局时才移动按钮。
        panel = self.parentWidget()
        anchor = self.combo.mapTo(panel, QPoint(0, self.combo.height()))
        self.move(min(anchor.x(), panel.width() - self.width() - 8), anchor.y())

    def animate(self, height):
        self.animation.stop()
        self.animation.setStartValue(self.height())
        self.animation.setEndValue(height)
        self.animation.start()

    def finish_animation(self):
        if self.animation.endValue() == 0:
            self.dismiss()

    def dismiss(self):
        self.animation.stop()
        QApplication.instance().removeEventFilter(self)
        self.combo = None
        self.hide()

    def collapse(self, restore_focus=True):
        if self.combo and self.animation.endValue() != 0:
            if restore_focus:
                self.combo.setFocus(Qt.FocusReason.PopupFocusReason)
            self.animate(0)

    def choose(self, index):
        if not self.combo or not index.isValid() or self.animation.endValue() == 0:
            return
        if not index.flags() & Qt.ItemFlag.ItemIsEnabled:
            return
        combo = self.combo
        self.collapse()
        combo.setCurrentIndex(index.row())
        combo.activated.emit(index.row())
        combo.textActivated.emit(combo.currentText())

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress:
            point = event.globalPosition().toPoint()
            if not self.rect().contains(self.mapFromGlobal(point)):
                if not self.combo.rect().contains(self.combo.mapFromGlobal(point)):
                    self.collapse(restore_focus=False)
        elif kind == QEvent.Type.KeyPress and self.animation.endValue() != 0:
            if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_F4):
                self.collapse()
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self.choose(self.view.currentIndex())
                return True
            if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                self.collapse()
        elif watched is self.combo and kind in (QEvent.Type.Move, QEvent.Type.Resize):
            self.align_to_combo()
        elif watched is self.parentWidget() and kind in (
            QEvent.Type.Resize, QEvent.Type.Hide, QEvent.Type.WindowDeactivate,
        ):
            self.dismiss()
        return False
