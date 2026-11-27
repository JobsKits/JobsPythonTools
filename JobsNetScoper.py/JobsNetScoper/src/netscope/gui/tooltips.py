"""Readable tooltip bubbles anchored to the control that describes them."""
from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (QAbstractTextDocumentLayout, QColor, QFontMetricsF,
                           QGuiApplication, QPainter, QPainterPath, QPalette,
                           QPen, QTextDocument, QTextOption)
from PySide6.QtWidgets import QApplication, QGraphicsView, QToolTip, QWidget
from shiboken6 import isValid


class TooltipBubble(QWidget):
    """A non-interactive, translucent popup with an edge that points at its owner."""

    GAP = 7
    TAIL = 8
    RADIUS = 9
    MAX_WIDTH = 380
    PAD_X, PAD_Y = 12, 9

    def __init__(self, owner):
        super().__init__(owner, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setObjectName("anchoredToolTip")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.document = QTextDocument(self)
        self.document.setDocumentMargin(0)
        option = self.document.defaultTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document.setDefaultTextOption(option)
        self.tokens = {}
        self.tail_side = "top"
        self.anchor = QRect()
        self._body = QRectF()

    @staticmethod
    def _clamp(value, minimum, maximum):
        return max(minimum, min(value, max(minimum, maximum)))

    def _placement(self, body: QSize, anchor: QRect, available: QRect):
        """Prefer below, then above, then beside; clamp to the current screen."""
        safe = available.adjusted(4, 4, -4, -4)
        variants = []
        for side in ("top", "bottom", "left", "right"):
            vertical = side in ("top", "bottom")
            width = body.width() + (0 if vertical else self.TAIL)
            height = body.height() + (self.TAIL if vertical else 0)
            if vertical:
                x = self._clamp(anchor.center().x() - width // 2, safe.left(), safe.right() - width + 1)
                y = (anchor.y() + anchor.height() + self.GAP if side == "top"
                     else anchor.y() - self.GAP - height)
            else:
                x = (anchor.x() + anchor.width() + self.GAP if side == "left"
                     else anchor.x() - self.GAP - width)
                y = self._clamp(anchor.center().y() - height // 2, safe.top(), safe.bottom() - height + 1)
            rect = QRect(x, y, width, height)
            if safe.contains(rect):
                return side, rect
            outside = rect.width() * rect.height() - rect.intersected(safe).width() * rect.intersected(safe).height()
            variants.append((outside, side, rect))
        _, side, rect = min(variants, key=lambda candidate: candidate[0])
        rect.moveLeft(self._clamp(rect.x(), safe.left(), safe.right() - rect.width() + 1))
        rect.moveTop(self._clamp(rect.y(), safe.top(), safe.bottom() - rect.height() + 1))
        return side, rect

    def present(self, text: str, font, anchor: QRect, available: QRect):
        """Measure full translated text, including Tibetan glyph metrics."""
        self.document.setDefaultFont(font)
        self.document.setPlainText(text)
        metrics = QFontMetricsF(font)
        natural = max((metrics.horizontalAdvance(line) for line in text.splitlines()), default=1)
        limit = max(40, min(self.MAX_WIDTH, available.width() - 16) - 2 * self.PAD_X)
        self.document.setTextWidth(min(limit, max(40, math.ceil(natural) + 2)))
        body = QSize(math.ceil(self.document.size().width()) + 2 * self.PAD_X,
                     math.ceil(self.document.size().height()) + 2 * self.PAD_Y)
        self.anchor = QRect(anchor)
        self.tail_side, geometry = self._placement(body, anchor, available)
        self.setGeometry(geometry)
        self._body = QRectF(0.5, 0.5, geometry.width() - 1, geometry.height() - 1)
        if self.tail_side == "top":
            self._body.adjust(0, self.TAIL, 0, 0)
        elif self.tail_side == "bottom":
            self._body.adjust(0, 0, 0, -self.TAIL)
        elif self.tail_side == "left":
            self._body.adjust(self.TAIL, 0, 0, 0)
        else:
            self._body.adjust(0, 0, -self.TAIL, 0)
        self.setAccessibleName(text)
        self.show()
        self.update()

    def _outline(self):
        body, side = self._body, self.tail_side
        shape = QPainterPath()
        shape.addRoundedRect(body, self.RADIUS, self.RADIUS)
        tail = QPainterPath()
        if side in ("top", "bottom"):
            point = self._clamp(self.anchor.center().x() - self.x(), 1, self.width() - 2)
            base = self._clamp(point, body.left() + self.RADIUS + 6, body.right() - self.RADIUS - 6)
            y = body.top() + 1 if side == "top" else body.bottom() - 1
            tip = 0.5 if side == "top" else self.height() - 0.5
            tail.moveTo(base - 6, y)
            tail.lineTo(point, tip)
            tail.lineTo(base + 6, y)
        else:
            point = self._clamp(self.anchor.center().y() - self.y(), 1, self.height() - 2)
            base = self._clamp(point, body.top() + self.RADIUS + 6, body.bottom() - self.RADIUS - 6)
            x = body.left() + 1 if side == "left" else body.right() - 1
            tip = 0.5 if side == "left" else self.width() - 0.5
            tail.moveTo(x, base - 6)
            tail.lineTo(tip, point)
            tail.lineTo(x, base + 6)
        tail.closeSubpath()
        return shape.united(tail)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(self.tokens["border"]), 1))
        painter.setBrush(QColor(self.tokens["surface"]))
        painter.drawPath(self._outline())
        painter.translate(self._body.left() + self.PAD_X, self._body.top() + self.PAD_Y)
        context = QAbstractTextDocumentLayout.PaintContext()
        context.palette.setColor(QPalette.ColorRole.Text, QColor(self.tokens["text"]))
        self.document.documentLayout().draw(painter, context)


class BubbleToolTipManager(QObject):
    """Replace only widget-owned tooltips; leave graph-item help to Qt."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.bubble = TooltipBubble(window)
        self._target = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        palette = window.palette()
        self.set_theme({"surface": palette.color(QPalette.ColorRole.Window).name(),
                        "text": palette.color(QPalette.ColorRole.WindowText).name(),
                        "border": palette.color(QPalette.ColorRole.Mid).name()})
        QApplication.instance().installEventFilter(self)
        window.destroyed.connect(self._uninstall)

    def _uninstall(self, *_args):
        application = QApplication.instance()
        if application is not None:
            application.removeEventFilter(self)

    def set_theme(self, tokens: dict):
        self.bubble.tokens = {key: tokens[key] for key in ("surface", "text", "border")}
        self.bubble.update()

    def hide(self):
        self._timer.stop()
        self._target = None
        self.bubble.hide()

    def _owner(self, widget):
        while widget is not None:
            if widget.toolTip().strip():
                return widget
            if widget is self.window:
                break
            widget = widget.parentWidget()
        return None

    def _show_for(self, widget):
        visible = widget.visibleRegion().boundingRect()
        if visible.isEmpty():
            self.hide()
            return
        anchor = QRect(widget.mapToGlobal(visible.topLeft()), visible.size())
        screen = QGuiApplication.screenAt(anchor.center()) or widget.screen()
        if screen is None:
            return
        self._target = widget
        QToolTip.hideText()
        self.bubble.present(widget.toolTip(), self.window.font(), anchor, screen.availableGeometry())
        duration = widget.toolTipDuration()
        self._timer.start(duration if duration > 0 else min(25000, 7000 + len(widget.toolTip()) * 35))

    def eventFilter(self, watched, event):
        if not isValid(self.window) or not isValid(self.bubble):
            return False
        kind = event.type()
        if watched is self.bubble:
            return False
        if self.bubble.isVisible() and kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick,
                                                QEvent.Type.Wheel, QEvent.Type.KeyPress,
                                                QEvent.Type.ApplicationDeactivate):
            self.hide()
        if not isinstance(watched, QWidget) or not (watched is self.window or self.window.isAncestorOf(watched)):
            return False
        if kind == QEvent.Type.ToolTip:
            if isinstance(watched.parentWidget(), QGraphicsView) and not watched.toolTip():
                # The viewport routes help events to scene items. Inheriting
                # the canvas instruction here would mask device evidence.
                self.hide()
                return False
            owner = self._owner(watched)
            if owner is None:
                self.hide()
                return False
            self._show_for(owner)
            event.accept()
            return True
        if self._target is not None:
            if kind == QEvent.Type.ToolTipChange and watched is self._target:
                if watched.toolTip().strip():
                    self._show_for(watched)
                else:
                    self.hide()
            elif kind in (QEvent.Type.WindowDeactivate, QEvent.Type.Close):
                self.hide()
            elif kind in (QEvent.Type.Leave, QEvent.Type.Hide, QEvent.Type.Move,
                          QEvent.Type.Resize, QEvent.Type.Destroy):
                if watched is self._target or watched.isAncestorOf(self._target):
                    self.hide()
        return False


def install_tooltips(window) -> BubbleToolTipManager:
    """Install once after window construction; forward theme tokens to the result."""
    manager = getattr(window, "_bubble_tooltip_manager", None)
    if manager is None:
        manager = BubbleToolTipManager(window)
        window._bubble_tooltip_manager = manager
    return manager
