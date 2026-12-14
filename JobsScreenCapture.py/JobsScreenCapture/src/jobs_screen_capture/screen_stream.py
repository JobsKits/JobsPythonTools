"""Persistent native display streams cropped to the selected Qt desktop region."""

from dataclasses import dataclass, field
from threading import Lock

from PySide6.QtCore import QObject, QRect, Qt, Slot
from PySide6.QtGui import QGuiApplication, QImage, QScreen
from PySide6.QtMultimedia import (
    QMediaCaptureSession,
    QScreenCapture,
    QVideoFrame,
    QVideoSink,
)

from .selection import _combine, _pixel_rect


class _FrameSink(QVideoSink):
    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._lock = Lock()
        self._frame: QVideoFrame | None = None
        self.videoFrameChanged.connect(
            self._receive_frame, Qt.ConnectionType.DirectConnection
        )

    @Slot(QVideoFrame)
    def _receive_frame(self, frame: QVideoFrame) -> None:
        # Keep only the newest buffer when the encoder or GUI is busy.
        if frame.isValid():
            with self._lock:
                self._frame = QVideoFrame(frame)

    def take_frame(self) -> QVideoFrame | None:
        with self._lock:
            frame = self._frame
            self._frame = None
            return frame


@dataclass
class _DisplayStream:
    screen: QScreen
    geometry: QRect
    region: QRect
    source: QScreenCapture
    session: QMediaCaptureSession
    image: QImage = field(default_factory=QImage)


class ScreenStream(QObject):
    def __init__(self, region: QRect, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._region = QRect(region)
        self._displays: dict[_FrameSink, _DisplayStream] = {}
        self._error = ""
        self._scale = 1.0

    def start(self) -> None:
        for screen in QGuiApplication.screens():
            geometry = screen.geometry()
            part = self._region.intersected(geometry)
            if part.isEmpty():
                continue
            capture = QScreenCapture(self)
            capture.setScreen(screen)
            capture.errorOccurred.connect(self._record_error)
            sink = _FrameSink(self)
            session = QMediaCaptureSession(self)
            session.setScreenCapture(capture)
            session.setVideoSink(sink)
            self._displays[sink] = _DisplayStream(
                screen, geometry, part, capture, session
            )
            self._scale = max(self._scale, screen.devicePixelRatio())
        if not self._displays:
            raise RuntimeError("选区所在的显示器已断开。")
        for display in self._displays.values():
            display.source.start()

    def stop(self) -> None:
        displays = self._displays
        self._displays = {}
        for sink, display in displays.items():
            display.session.setVideoSink(None)
            display.source.stop()
            display.session.setScreenCapture(None)
            sink.deleteLater()
            display.source.deleteLater()
            display.session.deleteLater()

    def capture(self) -> QImage | None:
        if self._error:
            raise RuntimeError(self._error)
        screens = QGuiApplication.screens()
        parts = []
        for sink, display in self._displays.items():
            if (
                display.screen not in screens
                or display.geometry != display.screen.geometry()
            ):
                raise RuntimeError("录屏过程中显示器布局发生了变化。")
            frame = sink.take_frame()
            if frame is not None:
                image = frame.toImage()
                if image.isNull():
                    raise RuntimeError("显示器的视频帧无法转换为图像。")
                source = _pixel_rect(
                    display.region,
                    display.geometry,
                    image.width() / display.geometry.width(),
                    image.height() / display.geometry.height(),
                )
                display.image = image.copy(source)
                display.image.setDevicePixelRatio(1)
            if display.image.isNull():
                return None
            parts.append((display.region, display.image))
        return _combine(self._region, parts, self._scale)

    @Slot(QScreenCapture.Error, str)
    def _record_error(self, _code, message: str) -> None:
        self._error = message or "无法持续采集显示器的视频帧。"
