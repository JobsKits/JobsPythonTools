"""Anchored choices with a fixed-top, reversible curtain animation.

The native macOS combo menu is intentionally not opened: it centres the active
row over the control and may scroll even a three-row menu. This implementation
keeps QComboBox's model, values and signals, but presents its choices in a
controlled, non-activating tool panel below the control.
"""

from __future__ import annotations

from math import ceil

from PySide6.QtCore import (
    QEasingCurve, QEvent, QPoint, QPointF,
    QPropertyAnimation, QRect, QRectF, QSize, Qt, Property,
)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFrame, QListView, QStyle,
    QStyledItemDelegate, QStyleOptionComboBox, QStylePainter, QWidget,
)


class _ChoiceDelegate(QStyledItemDelegate):
    """Keep every row the same, readable height while its parent is revealed."""

    def __init__(self, combo):
        super().__init__(combo)
        self.combo = combo

    def sizeHint(self, option, index):
        return QSize(100, self.combo.row_height())

    def paint(self, painter, option, index):
        combo = self.combo
        tokens = combo._tokens
        row = QRectF(option.rect).adjusted(2, 1, -2, -1)
        enabled = bool(index.flags() & Qt.ItemFlag.ItemIsEnabled)
        active = bool(option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver))
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if active and enabled:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tokens["accent_soft"]))
            painter.drawRoundedRect(row, 5, 5)
        left = row.left() + 10
        if combo._popup_has_icons:
            value = combo.itemIcon(index.row())
            size = combo.iconSize()
            if not value.isNull():
                value.paint(painter, QRect(round(left), round(row.center().y() - size.height() / 2),
                                          size.width(), size.height()))
            left += size.width() + combo.ICON_GAP
        text_rect = QRect(round(left), round(row.top()), max(1, round(row.right() - left - 30)), round(row.height()))
        painter.setFont(combo.font())
        painter.setPen(QColor(tokens["text"] if enabled else tokens["disabled"]))
        text = combo.fontMetrics().elidedText(str(index.data() or ""), Qt.TextElideMode.ElideRight, text_rect.width())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        if index.row() == combo.currentIndex():
            x, y = row.right() - 19, row.center().y()
            painter.setPen(QPen(QColor(tokens["accent"]), 1.8, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            path = QPainterPath(QPointF(x - 5, y))
            path.lineTo(x - 1.5, y + 3.5)
            path.lineTo(x + 5, y - 4)
            painter.drawPath(path)
        painter.restore()


class _ChoiceView(QListView):
    def __init__(self, combo, parent):
        super().__init__(parent)
        self.combo = combo
        self._pressed_row = -1
        self.setObjectName("anchoredChoiceList")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerItem)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setItemDelegate(_ChoiceDelegate(combo))
        self.setStyleSheet("QListView#anchoredChoiceList { background: transparent; border: none; padding: 0; outline: none; }")

    def mouseMoveEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        if index.isValid():
            self.combo._highlight(index.row())
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        self._pressed_row = index.row() if index.isValid() else -1
        if event.button() == Qt.MouseButton.LeftButton and index.isValid():
            self.combo._highlight(index.row())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        if (event.button() == Qt.MouseButton.LeftButton and index.isValid()
                and index.row() == self._pressed_row):
            self._pressed_row = -1
            self.combo._activate_row(index.row())
            event.accept()
            return
        self._pressed_row = -1
        super().mouseReleaseEvent(event)


class _ChoicePanel(QFrame):
    PADDING = 6

    def __init__(self, combo):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                 | Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(combo, flags)
        self.combo = combo
        self.setObjectName("anchoredChoicePopup")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._target = QRect(0, 0, 100, 100)
        self._reveal = 0.0
        self.view = _ChoiceView(combo, self)
        self.animation = QPropertyAnimation(self, b"reveal", self)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.finished.connect(combo._animation_finished)

    @Property(float)
    def reveal(self):
        return self._reveal

    @reveal.setter
    def reveal(self, amount):
        self._reveal = max(0.0, min(1.0, float(amount)))
        self.setGeometry(self._target.x(), self._target.y(), self._target.width(),
                         max(1, round(self._target.height() * self._reveal)))

    def configure(self, target):
        self._target = QRect(target)
        pad = self.PADDING
        # Keep the list's final dimensions throughout animation. The outer
        # panel clips it, rather than squashing or reflowing text every frame.
        self.view.setGeometry(pad, pad, target.width() - 2 * pad, target.height() - 2 * pad)
        self.reveal = self._reveal

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(self.combo._tokens["border"]), 1))
        painter.setBrush(QColor(self.combo._tokens["surface"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 7, 7)


class AnchoredComboBox(QComboBox):
    """QComboBox-compatible selector with one list below the trigger.

    ``set_theme(tokens)`` keeps the panel in sync with the app. ``ideal_width``
    measures the *actual styled edit field*, including a selected item's icon.
    ``popup`` exposes the panel/view for UI verification. For very small screens
    only, the list uses whole-row scrolling; it never flips above the selector.
    """

    POPUP_GAP = 6
    ANIMATION_MS = 120
    ICON_GAP = 8
    CENTER_CAPTION = False
    MINIMUM_ROW_HEIGHT = 32

    def __init__(self, parent=None):
        super().__init__(parent)
        from .theme import LIGHT
        self._tokens = dict(LIGHT)
        self.setIconSize(QSize(24, 18))
        self._popup = None
        self._popup_has_icons = False
        self._phase = "closed"
        self._pending_index = None
        self._filter_installed = False
        self._owner_window = None
        self._anchor_widgets = []
        self._highlighted_row = -1
        self._popup = _ChoicePanel(self)
        self._popup.view.setModel(self.model())
        self.currentIndexChanged.connect(self._current_changed)
        model = self.model()
        for signal in (model.dataChanged, model.rowsInserted, model.rowsRemoved, model.modelReset):
            signal.connect(self._contents_changed)

    @property
    def popup(self):
        return self._popup

    @property
    def popup_phase(self):
        return self._phase

    def popup_is_open(self):
        return self._phase != "closed"

    def set_theme(self, tokens):
        self._tokens = dict(tokens)
        if self._popup is not None:
            self._popup.update()
            self._popup.view.viewport().update()
        self.update()

    def row_height(self):
        return max(self.MINIMUM_ROW_HEIGHT, self.fontMetrics().height() + 18)

    def caption_content_width(self, index=None):
        row = self.currentIndex() if index is None else index
        if not 0 <= row < self.count():
            return 0
        return (self.fontMetrics().horizontalAdvance(self.itemText(row))
                + (self.iconSize().width() + self.ICON_GAP if not self.itemIcon(row).isNull() else 0))

    def caption_rect(self):
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        return self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                          QStyle.SubControl.SC_ComboBoxEditField, self).adjusted(3, 0, -3, 0)

    def ideal_width(self, minimum=112, *, include_all=False):
        self.ensurePolished()
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        probe_width = max(160, self.width())
        option.rect = QRect(0, 0, probe_width, max(40, self.height()))
        field = self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                           QStyle.SubControl.SC_ComboBoxEditField, self).adjusted(3, 0, -3, 0)
        reserve = probe_width - field.width() + 4
        content = max((self.caption_content_width(i) for i in range(self.count())), default=0) if include_all else self.caption_content_width()
        return max(int(minimum), ceil(content + reserve))

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        area = self.caption_rect()
        value = self.itemIcon(self.currentIndex())
        icon_width = self.iconSize().width() + self.ICON_GAP if not value.isNull() else 0
        text_width = max(1, area.width() - icon_width)
        text = self.fontMetrics().elidedText(self.currentText(), Qt.TextElideMode.ElideRight, text_width)
        used = min(area.width(), self.fontMetrics().horizontalAdvance(text) + icon_width)
        x = area.x() + ((area.width() - used) // 2 if self.CENTER_CAPTION else 0)
        if not value.isNull():
            size = self.iconSize()
            value.paint(painter, QRect(x, area.center().y() - size.height() // 2, size.width(), size.height()))
            x += icon_width
        painter.setPen(QColor(self._tokens["text" if self.isEnabled() else "disabled"]))
        painter.drawText(QRect(x, area.y(), max(1, area.right() - x + 1), area.height()),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine, text)

    def _available_geometry(self):
        screen = self.screen() or QApplication.primaryScreen()
        return screen.availableGeometry()

    def _configure_popup(self):
        panel = self._popup
        view = panel.view
        view.setFont(self.font())
        view.setIconSize(self.iconSize())
        view.setModelColumn(self.modelColumn())
        view.setRootIndex(self.rootModelIndex())
        view.setAccessibleName(self.accessibleName())
        panel.setAccessibleName(self.accessibleName())
        self._popup_has_icons = any(not self.itemIcon(i).isNull() for i in range(self.count()))
        label_width = max((self.fontMetrics().horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=0)
        icon_width = self.iconSize().width() + self.ICON_GAP if self._popup_has_icons else 0
        available = self._available_geometry()
        anchor = self.mapToGlobal(QPoint(0, self.height() + self.POPUP_GAP))
        row_height = self.row_height()
        room = available.bottom() - anchor.y() - 7
        visible_rows = min(self.count(), max(1, (room - 2 * panel.PADDING) // row_height))
        self._visible_rows = visible_rows
        height = visible_rows * row_height + 2 * panel.PADDING
        scrolling = visible_rows < self.count()
        view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff if not scrolling
                                        else Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        # A height-constrained list loses viewport width to its actual styled
        # scrollbar. Reserve that space before measuring the outer panel.
        scroll_width = view.verticalScrollBar().sizeHint().width() if scrolling else 0
        width = max(self.width(), label_width + icon_width + 60 + scroll_width)
        width = min(width, max(1, available.width() - 16))
        x = max(available.left() + 8, min(anchor.x(), available.right() - width - 7))
        panel.configure(QRect(x, anchor.y(), width, height))
        view.doItemsLayout()

    def showPopup(self):
        if not self.isEnabled() or not self.count() or not self.isVisible():
            return
        if self._phase in ("opening", "open"):
            return
        if self._phase == "closed":
            app = QApplication.instance()
            for panel in app.topLevelWidgets():
                if isinstance(panel, _ChoicePanel) and panel is not self._popup and panel.isVisible():
                    other = panel.combo
                    if other.popup_phase == "closing":
                        other._animation_finished()
                    else:
                        other._close_immediately()
            self._owner_window = self.window()
            self._anchor_widgets = []
            widget = self
            while widget is not None:
                self._anchor_widgets.append(widget)
                if widget is self._owner_window:
                    break
                widget = widget.parentWidget()
            self._pending_index = None
            self._configure_popup()
            self._popup.reveal = 0.0
            self._popup.show()
            self._popup.raise_()
            self.setFocus(Qt.FocusReason.PopupFocusReason)
            self._highlighted_row = -1
            self._highlight(max(0, self.currentIndex()), emit=False)
            self._popup.view.scrollTo(self._popup.view.currentIndex(), QAbstractItemView.ScrollHint.EnsureVisible)
            if not self._filter_installed:
                app.installEventFilter(self)
                self._filter_installed = True
        self._pending_index = None
        self._animate(True)

    def hidePopup(self):
        if self._popup is None or self._phase == "closed":
            super().hidePopup()
            return
        if self._phase != "closing":
            self._animate(False)

    def _animate(self, opening):
        panel = self._popup
        panel.animation.stop()
        self._phase = "opening" if opening else "closing"
        target = 1.0 if opening else 0.0
        panel.animation.setDuration(max(45, round(self.ANIMATION_MS * abs(target - panel.reveal))))
        panel.animation.setStartValue(panel.reveal)
        panel.animation.setEndValue(target)
        panel.animation.setEasingCurve(QEasingCurve.Type.OutCubic if opening else QEasingCurve.Type.InCubic)
        panel.animation.start()

    def _animation_finished(self):
        if self._phase == "opening":
            self._phase = "open"
            return
        if self._phase != "closing":
            return
        selected = self._pending_index
        self._pending_index = None
        self._close_immediately()
        if selected is not None and self._row_enabled(selected):
            self.setCurrentIndex(selected)
            self.activated.emit(selected)
            self.textActivated.emit(self.itemText(selected))

    def _close_immediately(self):
        if self._popup is None:
            return
        self._popup.animation.stop()
        self._popup.hide()
        self._popup.reveal = 0.0
        self._phase = "closed"
        self._pending_index = None
        self._anchor_widgets = []
        self._owner_window = None
        if self._filter_installed:
            QApplication.instance().removeEventFilter(self)
            self._filter_installed = False
        # Reset QComboBox's internal selection state even though no native menu
        # was shown, as required when overriding showPopup/hidePopup.
        super().hidePopup()

    def _row_enabled(self, row):
        if not 0 <= row < self.count():
            return False
        return bool(self.model().index(row, self.modelColumn(), self.rootModelIndex()).flags() & Qt.ItemFlag.ItemIsEnabled)

    def _highlight(self, row, *, emit=True):
        if not self._row_enabled(row):
            return
        index = self.model().index(row, self.modelColumn(), self.rootModelIndex())
        self._popup.view.setCurrentIndex(index)
        self._popup.view.scrollTo(index, QAbstractItemView.ScrollHint.EnsureVisible)
        if emit and row != self._highlighted_row:
            self.highlighted.emit(row)
            self.textHighlighted.emit(self.itemText(row))
        self._highlighted_row = row

    def _activate_row(self, row):
        if self._phase in ("closed", "closing") or not self._row_enabled(row):
            return
        self._pending_index = row
        self.hidePopup()

    def _current_changed(self, _index):
        self.update()
        if self._phase in ("opening", "open"):
            self._highlight(self.currentIndex(), emit=False)
            self._popup.view.viewport().update()

    def _contents_changed(self, *_args):
        if self._phase in ("opening", "open"):
            if not self.count():
                self._close_immediately()
            else:
                self._configure_popup()

    def _popup_key(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Escape, Qt.Key.Key_F4):
            self._pending_index = None
            self.hidePopup()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self._activate_row(self._popup.view.currentIndex().row())
        elif key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self._pending_index = None
            self.hidePopup()
            self.focusNextPrevChild(key == Qt.Key.Key_Tab and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Home, Qt.Key.Key_End):
            enabled = [row for row in range(self.count()) if self._row_enabled(row)]
            if enabled:
                current = self._popup.view.currentIndex().row()
                position = enabled.index(current) if current in enabled else 0
                position = (0 if key == Qt.Key.Key_Home else len(enabled) - 1 if key == Qt.Key.Key_End else
                            max(0, min(len(enabled) - 1, position + (1 if key == Qt.Key.Key_Down else -1))))
                self._highlight(enabled[position])
        elif event.text() and not event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier):
            self._popup.view.keyboardSearch(event.text())
        else:
            return False
        event.accept()
        return True

    def eventFilter(self, watched, event):
        if self._phase == "closed":
            return False
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress:
            point = event.globalPosition().toPoint()
            control = QRect(self.mapToGlobal(QPoint()), self.size())
            if not control.contains(point) and not self._popup.geometry().contains(point):
                # A second, fast click must not cancel a choice already made
                # while its close animation is still finishing.
                if self._phase != "closing":
                    self._pending_index = None
                self.hidePopup()
        elif kind == QEvent.Type.KeyPress and self._phase != "closing":
            if self._popup_key(event):
                return True
        elif kind in (QEvent.Type.ApplicationDeactivate,):
            self._close_immediately()
        elif kind == QEvent.Type.FocusIn and isinstance(watched, QWidget):
            if watched is not self and not self._popup.isAncestorOf(watched):
                self.hidePopup()
        elif kind == QEvent.Type.WindowActivate and isinstance(watched, QWidget) and watched.isWindow():
            if watched is not self._owner_window and watched is not self._popup:
                self.hidePopup()
        elif watched is self._owner_window and kind in (QEvent.Type.Hide, QEvent.Type.Close):
            self._close_immediately()
        elif watched in self._anchor_widgets and kind in (QEvent.Type.Move, QEvent.Type.Resize):
            # Layouts may move an ancestor group without moving/resizing the
            # combo itself. Follow those later geometry events too.
            self._configure_popup()
        elif watched is self and kind == QEvent.Type.ParentChange:
            self._close_immediately()
        return False

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._phase in ("open", "opening"):
                self._pending_index = None
                self.hidePopup()
            else:
                self.showPopup()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if self._phase != "closed":
            if self._phase == "closing" or self._popup_key(event):
                event.accept()
                return
        elif event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Space, Qt.Key.Key_Return,
                            Qt.Key.Key_Enter, Qt.Key.Key_F4):
            self.showPopup()
            event.accept()
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event):
        # Scrolling the surrounding app must not accidentally change its theme
        # or language. The open panel's own view still handles actual scrolling.
        event.ignore()

    def changeEvent(self, event):
        super().changeEvent(event)
        if getattr(self, "_phase", "closed") in ("opening", "open"):
            if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
                self._configure_popup()
            elif event.type() == QEvent.Type.EnabledChange and not self.isEnabled():
                self._close_immediately()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_phase", "closed") in ("opening", "open"):
            self._configure_popup()

    def hideEvent(self, event):
        if getattr(self, "_popup", None) is not None:
            self._close_immediately()
        super().hideEvent(event)


class AnimatedHeaderCombo(AnchoredComboBox):
    """Give the larger preference selectors centered captions and rows."""

    ANIMATION_MS = 180
    CENTER_CAPTION = True
    MINIMUM_ROW_HEIGHT = 42
