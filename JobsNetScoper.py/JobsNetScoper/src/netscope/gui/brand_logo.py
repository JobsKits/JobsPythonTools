"""A vector network mark that rotates clockwise only while hovered."""

from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QEvent, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget


class NetworkMark(QWidget):
    """Rotate the whole three-node logo on hover, retaining its angle on leave."""

    DEGREES_PER_SECOND = 120.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(38, 38)
        self.setAccessibleName("JobsNetScoper")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._accent = QColor("#008c9a")
        self._line = QColor("#7195a7")
        self._fill = QColor("#d7e8ef")
        self._motion = True
        self._hovered = False
        self._angle = 0.0
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)
        self._watched_window = None

    def set_theme(self, tokens: dict):
        self._accent = QColor(tokens["accent"])
        self._line = QColor(tokens["muted"])
        self._fill = QColor(tokens["surface_alt"])
        self.update()

    def set_motion_enabled(self, enabled: bool):
        self._motion = bool(enabled)
        self._sync_timer()
        self.update()

    def set_busy(self, busy: bool):
        """Keep the caller API; task activity does not start or speed up rotation."""

    def _sync_timer(self):
        active = self._motion and self._hovered and self.isVisible() and not self.window().isMinimized()
        if active and not self._timer.isActive():
            self._clock.start()
            self._timer.start()
        elif not active:
            self._timer.stop()
            self._clock.invalidate()

    def _tick(self):
        # A queued timeout must not advance the last displayed angle after leave.
        if not self._motion or not self._hovered or not self.isVisible() or self.window().isMinimized():
            self._sync_timer()
            return
        seconds = min(self._clock.restart() / 1000.0, 0.15)
        self._angle = (self._angle + seconds * self.DEGREES_PER_SECOND) % 360.0
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        self._sync_timer()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._sync_timer()
        super().leaveEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        window = self.window()
        if window is not self._watched_window:
            if self._watched_window is not None:
                self._watched_window.removeEventFilter(self)
            window.installEventFilter(self)
            self._watched_window = window
        self._sync_timer()

    def hideEvent(self, event):
        self._hovered = False
        self._sync_timer()
        super().hideEvent(event)

    def eventFilter(self, watched, event):
        if watched is self._watched_window and event.type() in (
                QEvent.Type.WindowStateChange, QEvent.Type.Show, QEvent.Type.Hide):
            if event.type() == QEvent.Type.Hide or watched.isMinimized():
                self._hovered = False
            self._sync_timer()
        return False

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(self.width() / 80.0, self.height() / 80.0)
        # Positive Qt rotation is clockwise in screen coordinates. Centre on the
        # triangle's centroid so every angle stays within this small widget.
        painter.translate(40.0, 40.0)
        painter.rotate(self._angle)
        painter.translate(-40.0, -139.0 / 3.0)
        vertices = (QPointF(40, 17), QPointF(17, 61), QPointF(63, 61))
        painter.setPen(QPen(self._line, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for index, start in enumerate(vertices):
            painter.drawLine(start, vertices[(index + 1) % 3])
        for point in vertices:
            glow = QColor(self._accent)
            glow.setAlpha(18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(point, 10.0, 10.0)
            painter.setPen(QPen(self._accent, 2.2))
            painter.setBrush(self._fill)
            painter.drawEllipse(point, 7.6, 7.6)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._accent)
            painter.drawEllipse(point, 2.6, 2.6)
