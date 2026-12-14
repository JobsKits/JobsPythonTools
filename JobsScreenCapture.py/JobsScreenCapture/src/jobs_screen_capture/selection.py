"""Frozen desktop selection and live captures in Qt desktop coordinates."""

import sys
from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QObject, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QGuiApplication,
    QImage,
    QPainter,
    QPen,
    QScreen,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from .i18n import language_changes, tr

ACCENT = QColor("#6de0cb")
PANEL = QColor("#19252d")
INK = QColor("#eff8f7")


@dataclass
class ScreenImage:
    screen: QScreen
    rect: QRect
    image: QImage


def _pixel_edge(value: int, scale: float) -> int:
    return int(value * scale + 0.5)


def _pixel_rect(part: QRect, base: QRect, x_scale: float, y_scale: float) -> QRect:
    x = part.x() - base.x()
    y = part.y() - base.y()
    left = _pixel_edge(x, x_scale)
    top = _pixel_edge(y, y_scale)
    right = _pixel_edge(x + part.width(), x_scale)
    bottom = _pixel_edge(y + part.height(), y_scale)
    return QRect(left, top, right - left, bottom - top)


def _shot(screen: QScreen, region: QRect | None = None) -> QImage:
    if region is None:
        image = screen.grabWindow(0).toImage()
    else:
        # Cocoa expects virtual desktop coordinates. Windows applies the screen offset itself.
        origin = region.topLeft()
        if sys.platform != "darwin":
            origin -= screen.geometry().topLeft()
        image = screen.grabWindow(
            0, origin.x(), origin.y(), region.width(), region.height()
        ).toImage()
    image.setDevicePixelRatio(1)
    return image


def _combine(region: QRect, pieces: list[tuple[QRect, QImage]], scale: float) -> QImage:
    if not pieces:
        raise RuntimeError(tr("选区所在的显示器已断开，或系统未返回屏幕画面。"))

    size = QSize(
        _pixel_edge(region.width(), scale), _pixel_edge(region.height(), scale)
    )
    if len(pieces) == 1 and pieces[0][0] == region and pieces[0][1].size() == size:
        return pieces[0][1]

    output = QImage(size, QImage.Format.Format_RGB32)
    if output.isNull():
        raise RuntimeError(tr("选区过大，无法分配截图空间。"))
    output.fill(QColor("black"))
    painter = QPainter(output)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    for piece, image in pieces:
        destination = _pixel_rect(piece, region, scale, scale)
        painter.drawImage(destination, image)
    painter.end()
    return output


def capture_region(region: QRect) -> QImage:
    """Capture the live region from the GUI thread in physical image pixels."""
    pieces = []
    scale = 1.0
    for screen in QGuiApplication.screens():
        part = region.intersected(screen.geometry())
        if part.isEmpty():
            continue
        image = _shot(screen, part)
        if image.isNull():
            raise RuntimeError(
                tr("无法捕获显示器「{name}」的画面。", name=screen.name())
            )
        pieces.append((part, image))
        scale = max(scale, screen.devicePixelRatio())
    return _combine(region, pieces, scale)


class RegionSelector(QObject):
    """Keep a single selection shared by the overlays on all connected displays."""

    selected = Signal(QRect, object, QImage)
    cancelled = Signal()

    def __init__(self, parent: QObject | None = None, *, windows: Sequence[QRect] = ()):
        super().__init__(parent)
        self.windows = tuple(QRect(window) for window in windows)
        self.overlays: list[SelectionOverlay] = []
        self.snapshots: list[ScreenImage] = []
        self.desktop = QRect()
        self.region = QRect()
        self.pointer = QPoint()
        self.anchor: QPoint | None = None
        self.original = QRect()
        self.edges: tuple[str, ...] = ()
        self.dragging = False
        self.active = False

    def start(self):
        if self.active:
            return
        self.desktop = QRect()
        self.region = QRect()
        self.anchor = None
        for screen in QGuiApplication.screens():
            geometry = screen.geometry()
            self.desktop = self.desktop.united(geometry)
            image = _shot(screen)
            if not image.isNull():
                self.snapshots.append(ScreenImage(screen, geometry, image))
        if not self.snapshots:
            raise RuntimeError(
                tr("系统未返回可用的屏幕画面。请检查录屏权限或显示器连接。")
            )

        self.active = True
        app = QGuiApplication.instance()
        app.screenAdded.connect(self.cancel)
        app.screenRemoved.connect(self.cancel)
        for snapshot in self.snapshots:
            snapshot.screen.geometryChanged.connect(self.cancel)
        self.pointer = QCursor.pos()
        self.overlays = [
            SelectionOverlay(self, snapshot) for snapshot in self.snapshots
        ]
        for overlay in self.overlays:
            overlay.show()
        active = next(
            (
                overlay
                for overlay in self.overlays
                if overlay.geometry().contains(self.pointer)
            ),
            self.overlays[0],
        )
        active.raise_()
        active.activateWindow()
        active.setFocus()
        self.refresh()

    def candidate(self, point: QPoint) -> QRect:
        return next(
            (
                window.intersected(self.desktop)
                for window in self.windows
                if window.contains(point)
            ),
            QRect(),
        )

    def pixel(self, point: QPoint) -> tuple[QImage, QPoint, QColor] | None:
        for snapshot in self.snapshots:
            if snapshot.rect.contains(point):
                x = (
                    (point.x() - snapshot.rect.x())
                    * snapshot.image.width()
                    // snapshot.rect.width()
                )
                y = (
                    (point.y() - snapshot.rect.y())
                    * snapshot.image.height()
                    // snapshot.rect.height()
                )
                return snapshot.image, QPoint(x, y), snapshot.image.pixelColor(x, y)
        return None

    def selection_size(self) -> QSize:
        scale = self._selection_scale()
        return QSize(
            _pixel_edge(self.region.width(), scale),
            _pixel_edge(self.region.height(), scale),
        )

    def _selection_scale(self) -> float:
        return max(
            (
                snapshot.screen.devicePixelRatio()
                for snapshot in self._matching_screens()
            ),
            default=1.0,
        )

    def _matching_screens(self) -> list[ScreenImage]:
        return [
            snapshot
            for snapshot in self.snapshots
            if snapshot.rect.intersects(self.region)
        ]

    def _clamped(self, point: QPoint) -> QPoint:
        return QPoint(
            min(max(point.x(), self.desktop.left()), self.desktop.right()),
            min(max(point.y(), self.desktop.top()), self.desktop.bottom()),
        )

    def edges_at(self, point: QPoint) -> tuple[str, ...]:
        if self.region.isEmpty() or not self.region.adjusted(-6, -6, 6, 6).contains(
            point
        ):
            return ()
        x, y = point.x(), point.y()
        horizontal = min(6, self.region.width() // 3)
        vertical = min(6, self.region.height() // 3)
        near = {
            "left": abs(x - self.region.left()) <= horizontal,
            "right": abs(x - self.region.right()) <= horizontal,
            "top": abs(y - self.region.top()) <= vertical,
            "bottom": abs(y - self.region.bottom()) <= vertical,
        }
        return tuple(edge for edge, matches in near.items() if matches)

    def press(self, point: QPoint):
        self.pointer = point
        self.anchor = point
        self.original = QRect(self.region)
        self.edges = self.edges_at(point)
        if not self.edges and not self.region.contains(point):
            self.original = QRect()
            self.region = QRect(point, QSize(1, 1))
        self.refresh()

    def move(self, point: QPoint):
        self.pointer = self._clamped(point)
        if self.anchor is None:
            self.refresh()
            return

        offset = self.pointer - self.anchor
        self.dragging = self.dragging or offset.manhattanLength() >= 3
        if self.original.isEmpty():
            self.region = QRect(
                QPoint(
                    min(self.anchor.x(), self.pointer.x()),
                    min(self.anchor.y(), self.pointer.y()),
                ),
                QPoint(
                    max(self.anchor.x(), self.pointer.x()),
                    max(self.anchor.y(), self.pointer.y()),
                ),
            )
        elif self.edges:
            self._resize_from_pointer(offset)
        else:
            self.region = self._moved_region(self.original, offset)
        self.refresh()

    def _resize_from_pointer(self, offset: QPoint):
        region = QRect(self.original)
        if "left" in self.edges:
            region.setLeft(
                min(
                    region.right(), max(self.desktop.left(), region.left() + offset.x())
                )
            )
        if "right" in self.edges:
            region.setRight(
                max(
                    region.left(),
                    min(self.desktop.right(), region.right() + offset.x()),
                )
            )
        if "top" in self.edges:
            region.setTop(
                min(region.bottom(), max(self.desktop.top(), region.top() + offset.y()))
            )
        if "bottom" in self.edges:
            region.setBottom(
                max(
                    region.top(),
                    min(self.desktop.bottom(), region.bottom() + offset.y()),
                )
            )
        self.region = region

    def _moved_region(self, region: QRect, delta: QPoint) -> QRect:
        x = min(
            max(region.x() + delta.x(), self.desktop.left()),
            self.desktop.right() - region.width() + 1,
        )
        y = min(
            max(region.y() + delta.y(), self.desktop.top()),
            self.desktop.bottom() - region.height() + 1,
        )
        return QRect(QPoint(x, y), region.size())

    def release(self, point: QPoint):
        if self.anchor is None:
            return
        self.move(point)
        if self.original.isEmpty() and not self.dragging:
            candidate = self.candidate(point)
            if not candidate.isEmpty():
                self.region = candidate
        self.anchor = None
        self.dragging = False
        self.refresh()

    def keyboard(self, event, display: QRect):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.cancel()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.confirm()
        elif key == Qt.Key.Key_A:
            self.region = QRect(display)
            self.refresh()
        elif key == Qt.Key.Key_C:
            picked = self.pixel(self.pointer)
            if picked is not None:
                QApplication.clipboard().setText(picked[2].name().upper())
                self.cancel()
        else:
            offsets = {
                Qt.Key.Key_Left: QPoint(-1, 0),
                Qt.Key.Key_Right: QPoint(1, 0),
                Qt.Key.Key_Up: QPoint(0, -1),
                Qt.Key.Key_Down: QPoint(0, 1),
            }
            delta = offsets.get(key)
            if delta is None or self.region.isEmpty():
                return False
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                size = self.region.size()
                size.setWidth(
                    max(
                        1,
                        min(
                            self.desktop.right() - self.region.x() + 1,
                            size.width() + delta.x(),
                        ),
                    )
                )
                size.setHeight(
                    max(
                        1,
                        min(
                            self.desktop.bottom() - self.region.y() + 1,
                            size.height() + delta.y(),
                        ),
                    )
                )
                self.region.setSize(size)
            else:
                self.region = self._moved_region(self.region, delta)
            self.refresh()
        return True

    def refresh(self):
        matching = self._matching_screens()
        controls = next(
            (
                snapshot
                for snapshot in matching
                if snapshot.rect.contains(self.region.center())
            ),
            None,
        )
        if controls is None and matching:
            controls = max(
                matching, key=lambda snapshot: self._intersection_area(snapshot.rect)
            )
        for overlay in self.overlays:
            overlay.sync_controls(controls is overlay.snapshot and self.anchor is None)
            overlay.update()

    def _intersection_area(self, display: QRect) -> int:
        part = display.intersected(self.region)
        return part.width() * part.height()

    def confirm(self):
        if not self.active or self.anchor is not None or self.region.isEmpty():
            return
        matching = self._matching_screens()
        if not matching:
            return
        snapshot = next(
            (item for item in matching if item.rect.contains(self.region.center())),
            matching[0],
        )
        pieces = []
        for item in matching:
            part = item.rect.intersected(self.region)
            source = _pixel_rect(
                part,
                item.rect,
                item.image.width() / item.rect.width(),
                item.image.height() / item.rect.height(),
            )
            pieces.append((part, item.image.copy(source)))
        image = _combine(self.region, pieces, self._selection_scale())
        self._close()
        self.selected.emit(QRect(self.region), snapshot.screen, image)

    def cancel(self):
        if self.active:
            self._close()
            self.cancelled.emit()

    def _close(self):
        self.active = False
        app = QGuiApplication.instance()
        app.screenAdded.disconnect(self.cancel)
        app.screenRemoved.disconnect(self.cancel)
        for snapshot in self.snapshots:
            snapshot.screen.geometryChanged.disconnect(self.cancel)
        for overlay in self.overlays:
            overlay.hide()
            overlay.deleteLater()
        self.overlays.clear()
        self.snapshots.clear()


class SelectionOverlay(QWidget):
    def __init__(self, selector: RegionSelector, snapshot: ScreenImage):
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        super().__init__(None, flags)
        self.selector = selector
        self.snapshot = snapshot
        self.setScreen(snapshot.screen)
        self.setGeometry(snapshot.rect)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

        self.controls = QFrame(self)
        self.controls.setObjectName("regionActions")
        self.controls.setStyleSheet("""
            QFrame#regionActions { background: #19252d; border: 1px solid #45535b; border-radius: 10px; }
            QLabel { color: #eff8f7; background: transparent; }
            QPushButton { color: #eff8f7; background: #283843; border: 1px solid #52616c;
                          border-radius: 6px; padding: 5px 10px; }
            QPushButton:hover, QPushButton:focus { border-color: #6de0cb; }
            QPushButton#acceptRegion { color: #0a211d; background: #6de0cb; border-color: #6de0cb; }
            QPushButton#acceptRegion:focus { border-color: white; }
        """)
        row = QHBoxLayout(self.controls)
        row.setContentsMargins(9, 6, 6, 6)
        row.setSpacing(7)
        self.dimensions = QLabel(self.controls)
        row.addWidget(self.dimensions)
        self.cancel_button = QPushButton(self.controls)
        self.cancel_button.clicked.connect(selector.cancel)
        row.addWidget(self.cancel_button)
        self.confirm_button = QPushButton(self.controls)
        self.confirm_button.setObjectName("acceptRegion")
        self.confirm_button.clicked.connect(selector.confirm)
        row.addWidget(self.confirm_button)
        self.controls.hide()
        self._retranslate()
        language_changes().connect(self._retranslate)

    def _retranslate(self):
        self.setWindowTitle(tr("框选屏幕区域"))
        self.dimensions.setAccessibleName(tr("选区像素尺寸"))
        self.cancel_button.setText(tr("取消"))
        self.confirm_button.setText(tr("下一步"))
        if self.controls.isVisible():
            self.sync_controls(True)
        self.update()

    def sync_controls(self, visible: bool):
        if not visible:
            self.controls.hide()
            return

        size = self.selector.selection_size()
        self.dimensions.setText(f"{size.width()} × {size.height()}")
        self.controls.adjustSize()
        region = self.selector.region.intersected(self.snapshot.rect).translated(
            -self.snapshot.rect.topLeft()
        )
        x = min(
            max(8, region.right() - self.controls.width() + 1),
            max(8, self.width() - self.controls.width() - 8),
        )
        y = region.bottom() + 9
        if y + self.controls.height() > self.height() - 8:
            above = region.top() - self.controls.height() - 8
            y = (
                above
                if above >= 8
                else max(8, self.height() - self.controls.height() - 8)
            )
        self.controls.move(x, y)
        self.controls.show()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.drawImage(self.rect(), self.snapshot.image)
        painter.fillRect(self.rect(), QColor(9, 16, 22, 142))
        region = self.selector.region
        tentative = region.isEmpty()
        if tentative:
            region = self.selector.candidate(self.selector.pointer)
        if not region.isEmpty():
            self._paint_selection(painter, region, tentative)
        if self.snapshot.rect.contains(self.selector.pointer):
            if self.selector.region.isEmpty():
                self._paint_hint(painter)
            if self.selector.region.isEmpty() or self.selector.dragging:
                self._paint_magnifier(painter)

    def _paint_selection(self, painter: QPainter, region: QRect, tentative: bool):
        local = region.translated(-self.snapshot.rect.topLeft())
        visible = local.intersected(self.rect())
        if visible.isEmpty():
            return
        source = _pixel_rect(
            visible,
            self.rect(),
            self.snapshot.image.width() / self.width(),
            self.snapshot.image.height() / self.height(),
        )
        painter.drawImage(visible, self.snapshot.image, source)
        color = QColor("#e9f4ee") if tentative else ACCENT
        style = Qt.PenStyle.DashLine if tentative else Qt.PenStyle.SolidLine
        painter.setPen(QPen(color, 2, style))
        painter.drawRect(local.adjusted(0, 0, -1, -1))
        if not tentative and local.width() >= 12 and local.height() >= 12:
            for corner in (
                local.topLeft(),
                local.topRight(),
                local.bottomLeft(),
                local.bottomRight(),
            ):
                painter.fillRect(QRect(corner - QPoint(3, 3), QSize(7, 7)), ACCENT)

    def _paint_hint(self, painter: QPainter):
        text = tr("拖动框选屏幕区域   ·   A 当前屏   ·   Esc 取消   ·   C 复制色值")
        width = min(
            self.width() - 16, painter.fontMetrics().horizontalAdvance(text) + 24
        )
        pill = QRect(8, 12, width, 31)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(PANEL)
        painter.drawRoundedRect(pill, 7, 7)
        painter.setPen(INK)
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)

    def _paint_magnifier(self, painter: QPainter):
        sample = self.selector.pixel(self.selector.pointer)
        if sample is None:
            return
        image, pixel, color = sample
        cursor = self.selector.pointer - self.snapshot.rect.topLeft()
        width = 104
        tile_size = 88
        tile_height = 119
        x = cursor.x() + 18
        y = cursor.y() + 18
        if x + width > self.width():
            x = max(0, cursor.x() - width - 18)
        if y + tile_height > self.height():
            y = max(0, cursor.y() - tile_height - 18)
        box = QRect(x, y, width, tile_height)
        painter.fillRect(box, PANEL)
        image_box = QRect(x + 8, y + 8, tile_size, tile_size)
        source = QRect(pixel - QPoint(5, 5), QSize(11, 11))
        sample_rect = source.intersected(image.rect())
        destination = _pixel_rect(sample_rect, source, 8, 8).translated(
            image_box.topLeft()
        )
        painter.drawImage(destination, image, sample_rect)
        painter.setPen(QPen(Qt.GlobalColor.white))
        painter.drawRect(QRect(image_box.center() - QPoint(3, 3), QSize(8, 8)))
        painter.fillRect(QRect(x + 8, y + 102, 10, 10), color)
        painter.setPen(INK)
        painter.drawText(
            QRect(x + 25, y + 98, 73, 17),
            Qt.AlignmentFlag.AlignVCenter,
            color.name().upper(),
        )

    def mousePressEvent(self, event):
        self.setFocus()
        if event.button() == Qt.MouseButton.LeftButton:
            self.selector.press(event.globalPosition().toPoint())
        elif event.button() == Qt.MouseButton.RightButton:
            self.selector.cancel()

    def mouseMoveEvent(self, event):
        point = event.globalPosition().toPoint()
        self.selector.move(point)
        edges = (
            self.selector.edges
            if self.selector.anchor is not None
            else self.selector.edges_at(point)
        )
        edge_set = set(edges)
        if edge_set in ({"left", "top"}, {"right", "bottom"}):
            cursor = Qt.CursorShape.SizeFDiagCursor
        elif edge_set in ({"left", "bottom"}, {"right", "top"}):
            cursor = Qt.CursorShape.SizeBDiagCursor
        elif "left" in edge_set or "right" in edge_set:
            cursor = Qt.CursorShape.SizeHorCursor
        elif edges:
            cursor = Qt.CursorShape.SizeVerCursor
        elif self.selector.region.contains(point) and self.selector.anchor is None:
            cursor = Qt.CursorShape.SizeAllCursor
        else:
            cursor = Qt.CursorShape.CrossCursor
        self.setCursor(cursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selector.release(event.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.selector.region.contains(event.globalPosition().toPoint())
        ):
            self.selector.confirm()

    def keyPressEvent(self, event):
        if self.selector.keyboard(event, self.snapshot.rect):
            event.accept()
        else:
            super().keyPressEvent(event)
