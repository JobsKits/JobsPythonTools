"""Screenshot markup and floating clipboard images."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QIcon,
    QImage,
    QImageReader,
    QKeySequence,
    QMovie,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
    QShortcut,
    QTextDocument,
    QTransform,
)
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QGraphicsBlurEffect,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QToolBar,
    QToolButton,
    QWidget,
)

from .i18n import language_changes, tr

TOOLS = (
    ("rectangle", "矩形"),
    ("ellipse", "椭圆"),
    ("line", "直线"),
    ("arrow", "箭头"),
    ("pen", "画笔"),
    ("highlighter", "荧光笔"),
    ("text", "文字"),
    ("mosaic", "马赛克"),
    ("blur", "模糊"),
    ("eraser", "橡皮擦"),
)
AREA_TOOLS = {"mosaic", "blur"}
FREEHAND_TOOLS = {"pen", "highlighter", "eraser"}
SHAPE_TOOLS = {"rectangle": QPainter.drawRect, "ellipse": QPainter.drawEllipse}


def _save_image(parent: QWidget, image: QImage) -> bool:
    formats = {
        f"{tr('PNG 图片')} (*.png)": ".png",
        f"{tr('JPEG 图片')} (*.jpg *.jpeg)": ".jpg",
        f"{tr('BMP 图片')} (*.bmp)": ".bmp",
    }
    filename, selected_filter = QFileDialog.getSaveFileName(
        parent,
        tr("保存图片"),
        f"{tr('截图')}.png",
        ";;".join(formats),
    )
    if not filename:
        return False
    if not filename.lower().endswith((".png", ".jpg", ".jpeg", ".bmp")):
        filename += formats.get(selected_filter, ".png")
    if not image.save(filename):
        QMessageBox.warning(
            parent, tr("保存失败"), tr("无法写入图片：\n{filename}", filename=filename)
        )
        return False
    return True


def _normalized_image(image: QImage) -> QImage:
    target_format = QImage.Format.Format_ARGB32_Premultiplied
    if not image.hasAlphaChannel():
        target_format = QImage.Format.Format_RGB32
    normalized = image.convertToFormat(target_format)
    normalized.setDevicePixelRatio(1)
    return normalized


@dataclass
class Mark:
    tool: str
    points: list[QPointF]
    color: QColor
    width: int
    text: str = ""

    @property
    def rect(self) -> QRectF:
        return QRectF(self.points[0], self.points[-1]).normalized()


def _stroke_path(points: list[QPointF]) -> QPainterPath:
    path = QPainterPath(points[0])
    if len(points) == 1:
        path.lineTo(points[0] + QPointF(0.01, 0))
    for point in points[1:]:
        path.lineTo(point)
    return path


def _draw_mark(painter: QPainter, mark: Mark, original: QImage) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor(mark.color)
    width = mark.width

    if mark.tool == "highlighter":
        color.setAlpha(96)
        width *= 4
    painter.setPen(
        QPen(
            color,
            width,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )

    start, end = mark.points[0], mark.points[-1]
    if mark.tool in SHAPE_TOOLS:
        SHAPE_TOOLS[mark.tool](painter, mark.rect)
    elif mark.tool in {"line", "arrow"}:
        painter.drawLine(start, end)
        if mark.tool == "arrow":
            angle = math.atan2(end.y() - start.y(), end.x() - start.x())
            length = min(
                14 + width * 2.5,
                math.hypot(end.x() - start.x(), end.y() - start.y()) * 0.6,
            )
            points = [end]
            for spread in (-0.5, 0.5):
                offset = QPointF(
                    length * math.cos(angle + spread), length * math.sin(angle + spread)
                )
                points.append(end - offset)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawPolygon(QPolygonF(points))
    elif mark.tool == "text":
        font = QFont(painter.font())
        font.setPixelSize(max(16, width * 6))
        painter.setFont(font)
        painter.drawText(start + QPointF(0, painter.fontMetrics().ascent()), mark.text)
    elif mark.tool == "eraser":
        stroker = QPainterPathStroker()
        stroker.setWidth(width * 5)
        stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
        stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setClipPath(stroker.createStroke(_stroke_path(mark.points)))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.drawImage(QPoint(0, 0), original)
    elif mark.tool in FREEHAND_TOOLS:
        painter.drawPath(_stroke_path(mark.points))
    painter.restore()


def _blur_region(image: QImage, radius: int) -> QImage:
    # Extend outer pixels so a region touching the image edge does not fade away.
    padding = radius * 2 + 2
    width, height = image.width(), image.height()
    padded = QImage(
        width + padding * 2,
        height + padding * 2,
        QImage.Format.Format_ARGB32_Premultiplied,
    )
    painter = QPainter(padded)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    columns = (
        (0, padding, 0, 1),
        (padding, width, 0, width),
        (padding + width, padding, width - 1, 1),
    )
    rows = (
        (0, padding, 0, 1),
        (padding, height, 0, height),
        (padding + height, padding, height - 1, 1),
    )
    for x, target_width, source_x, source_width in columns:
        for y, target_height, source_y, source_height in rows:
            painter.drawImage(
                QRect(x, y, target_width, target_height),
                image,
                QRect(source_x, source_y, source_width, source_height),
            )
    painter.end()
    scene = QGraphicsScene()
    scene.setSceneRect(QRectF(padded.rect()))
    item = QGraphicsPixmapItem(QPixmap.fromImage(padded))
    effect = QGraphicsBlurEffect()
    effect.setBlurRadius(radius)
    effect.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
    item.setGraphicsEffect(effect)
    scene.addItem(item)
    result = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    scene.render(
        painter, QRectF(result.rect()), QRectF(padding, padding, width, height)
    )
    painter.end()
    return result


def _render_mark(image: QImage, mark: Mark, original: QImage) -> None:
    if mark.tool not in AREA_TOOLS:
        painter = QPainter(image)
        _draw_mark(painter, mark, original)
        painter.end()
        return
    area = mark.rect.toAlignedRect().intersected(image.rect())
    if area.isEmpty():
        return
    if mark.tool == "mosaic":
        step = mark.width * 5
        tile = QSize(max(1, area.width() // step), max(1, area.height() // step))
        patch = image.copy(area).scaled(
            tile,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        patch = patch.scaled(
            area.size(),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
    else:
        radius = mark.width * 4
        margin = radius * 2
        padded = area.adjusted(-margin, -margin, margin, margin).intersected(
            image.rect()
        )
        blur = _blur_region(image.copy(padded), radius)
        patch = blur.copy(area.translated(-padded.topLeft()))
    painter = QPainter(image)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    painter.drawImage(area.topLeft(), patch)
    painter.end()


class MarkupCanvas(QWidget):
    """Paint at source-pixel precision independently of the current view scale."""

    changed = Signal()
    pixelHovered = Signal(str)

    def __init__(self, image: QImage) -> None:
        super().__init__()
        self.original = _normalized_image(image)
        self.image = self.original.copy()
        self.marks: list[Mark] = []
        self.mark_count = 0
        self.active: Mark | None = None
        self.tool = "rectangle"
        self.color = QColor("#ff564d")
        self.width = 3
        self.zoom = 1.0
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.retranslate()
        self.setFixedSize(self.image.size())

    def retranslate(self) -> None:
        self.setAccessibleName(tr("截图标注画布"))

    def set_zoom(self, zoom: float) -> None:
        self.zoom = zoom
        self.setFixedSize(
            max(1, round(self.image.width() * zoom)),
            max(1, round(self.image.height() * zoom)),
        )
        self.update()

    def _point(self, position: QPointF) -> QPointF:
        return QPointF(
            min(max(0, position.x() / self.zoom), self.image.width() - 1),
            min(max(0, position.y() / self.zoom), self.image.height() - 1),
        )

    def _add(self, mark: Mark) -> None:
        self.marks[self.mark_count :] = [mark]
        self.mark_count += 1
        _render_mark(self.image, mark, self.original)
        self.changed.emit()
        self.update()

    def _rebuild(self) -> None:
        self.image = self.original.copy()
        for mark in self.marks[: self.mark_count]:
            _render_mark(self.image, mark, self.original)
        self.changed.emit()
        self.update()

    def undo(self) -> None:
        if self.mark_count:
            self.mark_count -= 1
            self._rebuild()

    def redo(self) -> None:
        if self.mark_count < len(self.marks):
            mark = self.marks[self.mark_count]
            self.mark_count += 1
            _render_mark(self.image, mark, self.original)
            self.changed.emit()
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.scale(self.zoom, self.zoom)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.zoom < 1)
        painter.drawImage(QPoint(0, 0), self.image)
        mark = self.active
        if mark is not None:
            if mark.tool in AREA_TOOLS:
                painter.setPen(
                    QPen(QColor("#20c9b1"), 1.5 / self.zoom, Qt.PenStyle.DashLine)
                )
                painter.drawRect(mark.rect)
            else:
                _draw_mark(painter, mark, self.original)
        painter.end()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = self._point(event.position())
        if self.tool == "text":
            text, accepted = QInputDialog.getText(self, tr("添加文字"), tr("文字"))
            if accepted and text:
                self._add(Mark("text", [point], QColor(self.color), self.width, text))
            return
        self.active = Mark(self.tool, [point], QColor(self.color), self.width)
        self.update()

    def _extend(self, point: QPointF) -> None:
        mark = self.active
        if mark.tool in FREEHAND_TOOLS or len(mark.points) == 1:
            if point != mark.points[-1]:
                mark.points.append(point)
        else:
            mark.points[-1] = point

    def mouseMoveEvent(self, event) -> None:
        point = self._point(event.position())
        color = self.image.pixelColor(int(point.x()), int(point.y())).name().upper()
        self.pixelHovered.emit(f"{int(point.x())}, {int(point.y())}   {color}")
        if self.active is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._extend(point)
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self.active is None:
            return
        self._extend(self._point(event.position()))
        mark, self.active = self.active, None
        if len(mark.points) > 1 or mark.tool in FREEHAND_TOOLS:
            self._add(mark)
        else:
            self.update()


class ImageEditor(QMainWindow):
    """Editable image review with independent pin, copy, and save actions."""

    committed = Signal(QImage)
    pinRequested = Signal(QImage)
    saved = Signal(QImage)
    applyRequested = Signal(QImage)

    def __init__(
        self,
        image: QImage,
        parent: QWidget | None = None,
        *,
        editing_pin: bool = False,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle(tr("JobsScreenCapture · 图片编辑"))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._editing_pin = editing_pin
        self._localized_text: list[tuple[Callable[[str], None], str]] = []

        self.canvas = MarkupCanvas(image)
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setWidget(self.canvas)
        self.setCentralWidget(self.scroll)

        toolbar = QToolBar()
        self._localize(toolbar.setWindowTitle, "编辑工具")
        toolbar.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)
        tools = QComboBox()
        self._localize(tools.setAccessibleName, "标注工具")
        for key, label in TOOLS:
            index = tools.count()
            tools.addItem("", key)
            self._localize(partial(tools.setItemText, index), label)
        tools.currentIndexChanged.connect(
            lambda: setattr(self.canvas, "tool", tools.currentData())
        )
        toolbar.addWidget(tools)

        self.color_button = QToolButton()
        self._localize(self.color_button.setText, "颜色")
        self._localize(self.color_button.setToolTip, "选择标注颜色")
        self.color_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.color_button.clicked.connect(self._choose_color)
        toolbar.addWidget(self.color_button)
        self._update_color_button()

        width = QSpinBox()
        width.setRange(1, 40)
        width.setValue(self.canvas.width)
        width.setSuffix(" px")
        self._localize(width.setAccessibleName, "标注粗细")
        width.valueChanged.connect(lambda value: setattr(self.canvas, "width", value))
        toolbar.addWidget(width)
        toolbar.addSeparator()

        self.undo_action = self._action(
            toolbar, "撤销", self.canvas.undo, QKeySequence.StandardKey.Undo
        )
        self.redo_action = self._action(
            toolbar, "重做", self.canvas.redo, QKeySequence.StandardKey.Redo
        )
        self.canvas.changed.connect(self._update_history_actions)
        self._update_history_actions()

        toolbar.addSeparator()
        zoom_out = self._action(toolbar, "−", lambda: self._zoom(1 / 1.25), "Ctrl+-")
        self._localize(zoom_out.setToolTip, "缩小")
        self._action(toolbar, "适应", self._fit, "Ctrl+0")
        zoom_in = self._action(toolbar, "+", lambda: self._zoom(1.25), "Ctrl+=")
        self._localize(zoom_in.setToolTip, "放大")

        output = QToolBar()
        self._localize(output.setWindowTitle, "输出")
        output.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, output)
        self._action(output, "复制", self._copy, QKeySequence.StandardKey.Copy)
        self._action(output, "保存…", self._save, QKeySequence.StandardKey.Save)
        if editing_pin:
            self._action(output, "应用到贴图", self._apply, "Ctrl+Return")
        else:
            self._action(output, "贴到屏幕", self._pin)

        self.pixel_label = QLabel()
        self.statusBar().addPermanentWidget(
            QLabel(f"{self.canvas.image.width()} × {self.canvas.image.height()} px")
        )
        self.statusBar().addPermanentWidget(self.pixel_label)
        self.canvas.pixelHovered.connect(self.pixel_label.setText)
        QShortcut(QKeySequence("Escape"), self, activated=self.close)

        screen = (
            QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        )
        bounds = screen.availableGeometry()
        self.resize(min(980, bounds.width()), min(720, bounds.height()))
        language_changes().connect(self.retranslate)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._fit()

    def _action(self, toolbar, label, handler, shortcut=None) -> QAction:
        action = toolbar.addAction("")
        self._localize(action.setText, label)
        action.triggered.connect(handler)
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
        return action

    def _localize(self, setter: Callable[[str], None], source: str) -> None:
        self._localized_text.append((setter, source))
        setter(tr(source))

    def retranslate(self) -> None:
        self.setWindowTitle(tr("JobsScreenCapture · 图片编辑"))
        self.canvas.retranslate()
        for setter, source in self._localized_text:
            setter(tr(source))

    def _fit(self) -> None:
        bounds = self.scroll.maximumViewportSize()
        scale = min(
            1.0,
            bounds.width() / self.canvas.image.width(),
            bounds.height() / self.canvas.image.height(),
        )
        self.canvas.set_zoom(max(0.015, scale))

    def _zoom(self, factor: float) -> None:
        self.canvas.set_zoom(min(16.0, max(0.015, self.canvas.zoom * factor)))

    def _choose_color(self) -> None:
        color = QColorDialog.getColor(self.canvas.color, self, tr("标注颜色"))
        if color.isValid():
            self.canvas.color = color
            self._update_color_button()

    def _update_color_button(self) -> None:
        swatch = QPixmap(14, 14)
        swatch.fill(self.canvas.color)
        self.color_button.setIcon(QIcon(swatch))

    def _update_history_actions(self) -> None:
        self.undo_action.setEnabled(self.canvas.mark_count > 0)
        self.redo_action.setEnabled(self.canvas.mark_count < len(self.canvas.marks))

    def _copy(self) -> None:
        image = QImage(self.canvas.image)
        QApplication.clipboard().setImage(image)
        self.committed.emit(image)
        self.statusBar().showMessage(tr("已复制到剪贴板"), 1800)

    def _save(self) -> None:
        image = QImage(self.canvas.image)
        if not _save_image(self, image):
            return
        self.saved.emit(image)
        if self._editing_pin:
            self.statusBar().showMessage(tr("已保存图片"), 1800)
        else:
            self.close()

    def _pin(self) -> None:
        self.pinRequested.emit(QImage(self.canvas.image))
        self.close()

    def _apply(self) -> None:
        self.applyRequested.emit(QImage(self.canvas.image))
        self.close()


def _text_image(text: str, html: str = "") -> QImage:
    clipboard_color = QColor.fromString(text.strip())
    if clipboard_color.isValid() and len(text) < 24:
        image = QImage(280, 112, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(clipboard_color)
        contrast = (
            QColor("#16191e")
            if clipboard_color.lightnessF() >= 0.58
            else QColor("white")
        )
        painter = QPainter(image)
        painter.setPen(contrast)
        font = QFont(QApplication.font())
        font.setPixelSize(25)
        painter.setFont(font)
        painter.drawText(
            image.rect(), Qt.AlignmentFlag.AlignCenter, clipboard_color.name().upper()
        )
        painter.end()
        return image
    doc = QTextDocument()
    doc.setDocumentMargin(16)
    if html and len(html) <= 250_000:
        doc.setHtml(html)
    else:
        doc.setPlainText(text[:250_000])
    doc.setTextWidth(min(680, max(160, math.ceil(doc.idealWidth()))))
    size = doc.size().toSize().boundedTo(QSize(680, 3072))
    image = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#ffffff"))
    painter = QPainter(image)
    doc.drawContents(painter, QRectF(image.rect()))
    painter.end()
    return image


def image_from_clipboard() -> QImage:
    clipboard = QApplication.clipboard()
    mime = clipboard.mimeData()
    if mime is None:
        return QImage()
    if mime.hasImage():
        image = clipboard.image()
        if not image.isNull():
            return image
    for url in mime.urls():
        if url.isLocalFile():
            reader = QImageReader(url.toLocalFile())
            reader.setAutoTransform(True)
            image = reader.read()
            if not image.isNull():
                return image
    if mime.hasHtml() or mime.hasText():
        return _text_image(mime.text(), mime.html())
    return QImage()


def animated_clipboard_file() -> str | None:
    """Return the first clipboard image file if it is an animated GIF."""
    mime = QApplication.clipboard().mimeData()
    if mime is None:
        return None
    for url in mime.urls():
        if not url.isLocalFile():
            continue
        filename = url.toLocalFile()
        reader = QImageReader(filename)
        if reader.canRead():
            if reader.format() == b"gif" and reader.imageCount() > 1:
                return filename
            return None
    return None


class ImagePin(QWidget):
    """Topmost floating image with native move and lightweight transforms."""

    editRequested = Signal(QImage)

    def __init__(
        self,
        image: QImage,
        position: QPoint | None = None,
        *,
        animation_file: str | None = None,
    ) -> None:
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.retranslate()
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.source = _normalized_image(image)
        self.transformed = self.source
        self.scale = 1.0
        self.rotation = 0
        self.flip_horizontal = False
        self.flip_vertical = False
        self.thumbnail = False
        self.click_through = False
        self.drag_offset: QPoint | None = None
        self.movie: QMovie | None = None
        self.resume_after_show = False

        anchor = position if position is not None else QCursor.pos()
        screen = QGuiApplication.screenAt(anchor) or QGuiApplication.primaryScreen()
        geometry = screen.availableGeometry()
        self.scale = min(
            1.0,
            geometry.width() * 0.8 / image.width(),
            geometry.height() * 0.8 / image.height(),
        )
        self._resize_image()
        self._move_to_available_space(anchor)
        shortcuts = (
            ("Escape", self.close),
            ("+", lambda: self._zoom(1.15)),
            ("-", lambda: self._zoom(1 / 1.15)),
            ("1", lambda: self._rotate(-90)),
            ("2", lambda: self._rotate(90)),
            ("3", self._flip_horizontal),
            ("4", self._flip_vertical),
            ("Space", self._edit),
            (QKeySequence.StandardKey.Copy, self._copy),
        )
        for key, handler in shortcuts:
            QShortcut(QKeySequence(key), self, activated=handler)

        if animation_file is not None:
            movie = QMovie(animation_file, b"gif", self)
            if movie.isValid():
                self.movie = movie
                movie.frameChanged.connect(self._animate)
                movie.start()
            else:
                movie.deleteLater()
        language_changes().connect(self.retranslate)

    def _move_to_available_space(self, anchor: QPoint) -> None:
        screen = QGuiApplication.screenAt(anchor) or QGuiApplication.primaryScreen()
        geometry = screen.availableGeometry()
        self.move(
            max(geometry.left(), min(anchor.x(), geometry.right() - self.width() + 1)),
            max(geometry.top(), min(anchor.y(), geometry.bottom() - self.height() + 1)),
        )

    def retranslate(self) -> None:
        self.setWindowTitle(tr("JobsScreenCapture · 贴图"))
        self.setAccessibleName(tr("屏幕贴图"))
        self.setToolTip(tr("滚轮缩放 · 右键打开贴图菜单"))

    def snapshot(self) -> dict:
        """Capture the pin content and the values needed to reconstruct its view."""
        snapshot = {
            "image": QImage(self.transformed),
            "position": self.pos(),
            "zoom": self.scale,
            "opacity": self.windowOpacity(),
            "thumbnail": self.thumbnail,
            "click_through": self.click_through,
            "visible": self.isVisible(),
        }
        movie = self.movie
        if movie is not None:
            snapshot.update(
                animation_file=movie.fileName(),
                animation_speed=movie.speed(),
                animation_paused=not self.resume_after_show
                and movie.state() == QMovie.MovieState.Paused,
                rotation=self.rotation,
                flip_horizontal=self.flip_horizontal,
                flip_vertical=self.flip_vertical,
            )
        return snapshot

    def restore_view(self, snapshot: dict) -> None:
        """Apply the stored presentation to a new pin created from the stored image."""
        self.scale = max(0.05, min(4.0, float(snapshot.get("zoom", self.scale))))
        self.thumbnail = bool(snapshot.get("thumbnail", False))
        self.setWindowOpacity(max(0.15, min(1.0, float(snapshot.get("opacity", 1.0)))))
        movie = self.movie
        if movie is not None:
            self.rotation = int(snapshot.get("rotation", 0)) % 360
            self.flip_horizontal = bool(snapshot.get("flip_horizontal", False))
            self.flip_vertical = bool(snapshot.get("flip_vertical", False))
            movie.setSpeed(max(25, min(400, int(snapshot.get("animation_speed", 100)))))
            self._apply_transform()
            movie.setPaused(bool(snapshot.get("animation_paused", False)))
        else:
            self._resize_image()
        self._move_to_available_space(snapshot.get("position", self.pos()))
        self.set_click_through(bool(snapshot.get("click_through", False)))
        self.setVisible(bool(snapshot.get("visible", True)))
        if not self.isVisible():
            self._pause_when_hidden()

    def _resize_image(self) -> None:
        scale = self.scale
        if self.thumbnail:
            scale = min(
                scale, 144 / max(self.transformed.width(), self.transformed.height())
            )
        self.setFixedSize(
            max(1, round(self.transformed.width() * scale)),
            max(1, round(self.transformed.height() * scale)),
        )
        self.update()

    def _apply_transform(self) -> None:
        transform = QTransform().rotate(self.rotation)
        transform.scale(
            -1 if self.flip_horizontal else 1, -1 if self.flip_vertical else 1
        )
        self.transformed = self.source.transformed(transform)
        self._resize_image()

    def replace_image(self, image: QImage) -> None:
        """Refresh a pin after markup while keeping its placement and view size."""
        if self.movie is not None:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None
        self.resume_after_show = False
        self.source = _normalized_image(image)
        self.rotation = 0
        self.flip_horizontal = False
        self.flip_vertical = False
        self._apply_transform()

    def _rotate(self, angle: int) -> None:
        self.rotation = (self.rotation + angle) % 360
        self._apply_transform()

    def _flip_horizontal(self) -> None:
        self.flip_horizontal = not self.flip_horizontal
        self._apply_transform()

    def _flip_vertical(self) -> None:
        self.flip_vertical = not self.flip_vertical
        self._apply_transform()

    def _toggle_thumbnail(self) -> None:
        self.thumbnail = not self.thumbnail
        self._resize_image()

    def set_click_through(self, enabled: bool) -> None:
        self.click_through = enabled
        visible = self.isVisible()
        position = self.pos()
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, enabled)
        self.move(position)
        if visible:
            self.show()

    def _zoom(self, factor: float, anchor: QPoint | None = None) -> None:
        old = self.size()
        self.scale = min(4.0, max(0.05, self.scale * factor))
        self._resize_image()
        if anchor is not None and old.width() and old.height():
            self.move(
                anchor
                - QPoint(
                    round((anchor.x() - self.x()) * self.width() / old.width()),
                    round((anchor.y() - self.y()) * self.height() / old.height()),
                )
            )

    def _change_opacity(self, delta: float) -> None:
        self.setWindowOpacity(max(0.15, min(1.0, self.windowOpacity() + delta)))

    def _animate(self, frame_number: int) -> None:
        if self.movie is not None:
            frame = self.movie.currentImage()
            if not frame.isNull():
                self.source = _normalized_image(frame)
                self._apply_transform()

    def _toggle_playback(self) -> None:
        if self.movie.state() == QMovie.MovieState.NotRunning:
            self.movie.start()
        else:
            self.movie.setPaused(self.movie.state() == QMovie.MovieState.Running)

    def _set_playback_speed(self, speed: int) -> None:
        if self.movie is not None:
            self.movie.setSpeed(speed)

    def _step_frame(self) -> None:
        if self.movie.state() == QMovie.MovieState.Running:
            self.movie.setPaused(True)
        if (
            not self.movie.jumpToNextFrame()
            and self.movie.state() == QMovie.MovieState.NotRunning
        ):
            self.movie.start()
            self.movie.setPaused(True)

    def _pause_when_hidden(self) -> None:
        if self.movie is not None and self.movie.state() == QMovie.MovieState.Running:
            self.resume_after_show = True
            self.movie.setPaused(True)

    def hideEvent(self, event) -> None:
        self._pause_when_hidden()
        super().hideEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.resume_after_show and self.movie is not None:
            self.resume_after_show = False
            self.movie.setPaused(False)

    def _copy(self) -> None:
        QApplication.clipboard().setImage(self.transformed)

    def _edit(self) -> None:
        self.editRequested.emit(QImage(self.transformed))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(self.rect(), self.transformed)
        painter.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_offset = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self.drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_offset)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_offset = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._toggle_thumbnail()
        else:
            self.hide()

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if not delta:
            return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._change_opacity(0.08 * delta / 120)
        else:
            self._zoom(math.pow(1.15, delta / 120), event.globalPosition().toPoint())
        event.accept()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        menu.addAction(tr("编辑…"), self._edit)
        menu.addAction(tr("复制图片"), self._copy)
        menu.addAction(tr("保存图片…"), lambda: _save_image(self, self.transformed))
        x = min(
            self.transformed.width() - 1,
            max(0, event.pos().x() * self.transformed.width() // self.width()),
        )
        y = min(
            self.transformed.height() - 1,
            max(0, event.pos().y() * self.transformed.height() // self.height()),
        )
        color = self.transformed.pixelColor(x, y).name().upper()
        menu.addAction(
            tr("复制颜色 {color}", color=color),
            lambda: QApplication.clipboard().setText(color),
        )
        menu.addSeparator()
        menu.addAction(tr("向左旋转"), lambda: self._rotate(-90))
        menu.addAction(tr("向右旋转"), lambda: self._rotate(90))
        menu.addAction(tr("水平翻转"), self._flip_horizontal)
        menu.addAction(tr("垂直翻转"), self._flip_vertical)
        menu.addAction(tr("提高透明度"), lambda: self._change_opacity(-0.12))
        menu.addAction(tr("降低透明度"), lambda: self._change_opacity(0.12))
        menu.addAction(
            tr("恢复大小") if self.thumbnail else tr("缩略图"), self._toggle_thumbnail
        )
        menu.addAction(tr("鼠标穿透"), lambda: self.set_click_through(True))
        if self.movie is not None:
            menu.addSeparator()
            playing = self.movie.state() == QMovie.MovieState.Running
            menu.addAction(
                tr("暂停 GIF") if playing else tr("播放 GIF"), self._toggle_playback
            )
            menu.addAction(tr("下一帧"), self._step_frame)
            speed_menu = menu.addMenu(tr("播放速度"))
            for speed in (50, 100, 150, 200):
                action = speed_menu.addAction(f"{speed}%")
                action.setCheckable(True)
                action.setChecked(speed == self.movie.speed())
                action.triggered.connect(
                    lambda checked=False, value=speed: self._set_playback_speed(value)
                )
        menu.addSeparator()
        menu.addAction(tr("隐藏"), self.hide)
        menu.addAction(tr("关闭"), self.close)
        menu.exec(event.globalPos())
