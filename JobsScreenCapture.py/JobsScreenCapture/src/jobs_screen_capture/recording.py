from __future__ import annotations

import ctypes
import errno
import math
import os
import sys
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from queue import Empty, Full, Queue
from tempfile import NamedTemporaryFile
from threading import Event
from time import monotonic
from typing import TYPE_CHECKING, Protocol

import av
from PySide6.QtCore import (
    QElapsedTimer,
    QObject,
    QRect,
    QRectF,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QScreen
from PySide6.QtWidgets import QWidget

from .i18n import language_changes, tr

if TYPE_CHECKING:
    from .screen_stream import ScreenStream


FRAME_RATE = 24
VIDEO_TIME_BASE = Fraction(1, 1000)
STREAM_START_TIMEOUT = 2000
AUDIO_START_TIMEOUT = 5000
AUDIO_RATE = 48000
AUDIO_TIME_BASE = Fraction(1, AUDIO_RATE)
AUDIO_JITTER_BUFFER_MS = 200
STEREO_SAMPLE_SIZE = 4


class AudioSource(Protocol):
    @property
    def is_ready(self) -> bool: ...

    def start(self) -> None: ...

    def stop(self) -> None: ...


AudioSamplesCallback = Callable[[bytes, int, int, float | None], None]
AudioErrorCallback = Callable[[str], None]
AudioSourceFactory = Callable[[AudioSamplesCallback, AudioErrorCallback], AudioSource]


@dataclass(frozen=True, slots=True)
class _AudioChunk:
    data: bytes
    rate: int
    channels: int
    timestamp: float


class Countdown(QWidget):
    finished = Signal()
    cancelled = Signal()

    def __init__(self, screen: QScreen) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._retranslate()
        language_changes().connect(self._retranslate)
        self._screen = screen
        self._running = False
        self._clock = QElapsedTimer()
        self._animation = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer)
        self._animation.timeout.connect(self._advance)
        self._settle = QTimer(
            self, interval=60, singleShot=True, timerType=Qt.TimerType.PreciseTimer
        )
        self._settle.timeout.connect(self._finish)

    def _retranslate(self) -> None:
        self.setAccessibleName(tr("录屏倒计时"))

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self.winId()
        self.windowHandle().setScreen(self._screen)
        geometry = self._screen.geometry()
        size = min(320, geometry.width(), geometry.height())
        bounds = QRect(0, 0, size, size)
        bounds.moveCenter(geometry.center())
        self.setGeometry(bounds)
        self._clock.start()
        self.show()
        self._animation.start()

    def cancel(self) -> None:
        if not self._running:
            return
        self._running = False
        self._animation.stop()
        self._settle.stop()
        self.hide()
        self.cancelled.emit()

    def closeEvent(self, event) -> None:
        self.cancel()
        super().closeEvent(event)

    def _advance(self) -> None:
        if self._clock.elapsed() >= 3000:
            self._animation.stop()
            self.hide()
            # The compositor needs to remove the countdown before the first capture.
            self._settle.start()
        else:
            self.update()

    def _finish(self) -> None:
        self._running = False
        self.finished.emit()

    def paintEvent(self, event) -> None:
        elapsed = min(2999, self._clock.elapsed())
        numeral = 3 - elapsed // 1000
        progress = (elapsed % 1000) / 1000
        opacity = max(0.0, min(progress / 0.13, (1.0 - progress) / 0.27, 1.0))
        growth = 0.38 + 0.62 * (1.0 - (1.0 - progress) ** 3)
        diameter = self.width() * 0.79 * growth
        circle = QRectF(0, 0, diameter, diameter)
        circle.moveCenter(QRectF(self.rect()).center())

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(opacity)
        painter.setBrush(QColor(12, 21, 31, 220))
        painter.setPen(QPen(QColor(232, 244, 252, 175), 2.0))
        painter.drawEllipse(circle)

        ring = QPen(QColor("#90F4CB"), 4.0)
        ring.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(ring)
        painter.drawArc(circle, 90 * 16, -round((1.0 - progress) * 360 * 16))

        font = painter.font()
        font.setPixelSize(max(1, round(diameter * 0.57)))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#F6FAFF"))
        painter.drawText(circle, Qt.AlignmentFlag.AlignCenter, str(numeral))
        painter.end()


class RegionRecording(QObject):
    finished = Signal(object)
    failed = Signal(str)
    interrupted = Signal(str)
    _audio_failed = Signal(str)

    def __init__(
        self,
        region: QRect,
        directory: Path,
        capture: Callable[[QRect], QImage],
        parent: QObject | None = None,
        *,
        live: bool = False,
        audio_source_factory: AudioSourceFactory | None = None,
    ) -> None:
        super().__init__(parent)
        self._region = QRect(region)
        self._capture = capture
        self._clock = QElapsedTimer()
        self._clock_start = 0.0
        self._audio_factory = audio_source_factory
        self._audio_source: AudioSource | None = None
        self._native_video: Callable[[QRect], QImage | None] | None = None
        self._audio_accepting = Event()
        self._writer = _VideoWriter(
            Path(directory), self, audio=audio_source_factory is not None
        )
        self._writer.finished.connect(self._complete)
        self._audio_failed.connect(self._fail_audio, Qt.ConnectionType.QueuedConnection)
        self._timer = QTimer(self, singleShot=True, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._sample)
        self._live = live
        self._stream: ScreenStream | None = None
        self._starting = False
        self._sampling = False
        self._stopped_at: int | None = None
        self._capture_error: str | None = None

    def start(self) -> None:
        if self._clock.isValid():
            return
        self._clock_start = monotonic()
        self._clock.start()
        self._writer.start()
        self._starting = True
        try:
            if self._audio_factory is not None:
                try:
                    self._audio_source = self._audio_factory(
                        self._queue_audio, self._reject_audio
                    )
                    if self._live:
                        self._native_video = getattr(
                            self._audio_source, "capture_image", None
                        )
                    self._audio_accepting.set()
                    self._audio_source.start()
                except Exception as exc:  # noqa: BLE001 - native audio providers report several exception types.
                    self._fail_audio(str(exc) or type(exc).__name__)
            if self._stopped_at is None and self._live and self._native_video is None:
                self._start_stream()
        finally:
            self._starting = False
        if self._stopped_at is None:
            self._timer.start(0)
        else:
            self._finish_input()

    def _start_stream(self) -> None:
        try:
            from .screen_stream import ScreenStream

            self._stream = ScreenStream(self._region, self)
            self._stream.start()
        except (ImportError, OSError, RuntimeError):
            self._close_stream()

    def stop(self) -> None:
        if not self._clock.isValid() or self._stopped_at is not None:
            return
        self._stopped_at = self._clock.elapsed()
        self._timer.stop()
        if not self._sampling and not self._starting:
            self._finish_input()

    def _close_stream(self) -> None:
        stream = self._stream
        self._stream = None
        if stream is not None:
            stream.stop()
            stream.deleteLater()

    def _close_audio(self) -> None:
        self._audio_accepting.clear()
        source = self._audio_source
        self._audio_source = None
        self._native_video = None
        if source is not None:
            try:
                source.stop()
            except Exception as exc:  # noqa: BLE001 - still finalize if native source cleanup fails.
                if self._capture_error is None:
                    self._capture_error = tr("系统音频停止时出错：{error}", error=exc)

    def _queue_audio(
        self, data: bytes, rate: int, channels: int, timestamp: float | None
    ) -> None:
        if not self._audio_accepting.is_set():
            return
        if not data:
            return
        if (
            channels not in (1, 2)
            or not 8000 <= rate <= 384000
            or len(data) % (2 * channels)
        ):
            self._reject_audio(tr("系统返回了无效的 PCM 音频格式。"))
            return
        now = monotonic()
        if (
            timestamp is None
            or not math.isfinite(timestamp)
            or abs(now - timestamp) > 2
        ):
            timestamp = now - len(data) / (2 * channels * rate)
        try:
            self._writer.audio.put_nowait(
                _AudioChunk(data, rate, channels, timestamp - self._clock_start)
            )
        except Full:
            self._reject_audio(tr("系统音频处理队列已满。"))

    def _reject_audio(self, reason: str) -> None:
        if self._audio_accepting.is_set():
            self._audio_accepting.clear()
            self._audio_failed.emit(reason)

    def _fail_audio(self, reason: str) -> None:
        if self._stopped_at is None:
            self._capture_error = tr("无法采集系统声音：{reason}", reason=reason)
            self._writer.audio_failed.set()
            self.stop()

    def _finish_input(self) -> None:
        self._close_stream()
        self._close_audio()
        self._writer.stop_at(self._stopped_at)

    def _read_frame(self) -> QImage | None:
        if self._native_video is not None:
            image = self._native_video(self._region)
            if image is None and self._clock.elapsed() >= AUDIO_START_TIMEOUT:
                raise RuntimeError(
                    tr("等待屏幕画面超时，请检查屏幕录制权限和显示器连接。")
                )
            return image
        if self._stream is not None:
            try:
                image = self._stream.capture()
            except (OSError, RuntimeError):
                self._close_stream()
            else:
                if image is not None or self._clock.elapsed() < STREAM_START_TIMEOUT:
                    return image
                self._close_stream()
        return self._capture(self._region)

    def _sample(self) -> None:
        if self._stopped_at is not None:
            return
        self._sampling = True
        timestamp = self._clock.elapsed()
        try:
            if self._audio_source is not None and not self._audio_source.is_ready:
                if timestamp >= AUDIO_START_TIMEOUT:
                    self._fail_audio(
                        tr("等待音源启动超时，请检查系统音频权限和默认输出设备。")
                    )
                return
            if not self._writer.frames.full():
                image = self._read_frame()
                if image is not None:
                    if image.isNull():
                        raise RuntimeError(
                            tr("无法获取选区画面，请检查显示器连接和屏幕录制权限。")
                        )
                    self._writer.frames.put_nowait((timestamp, image))
        except Exception as exc:  # noqa: BLE001 - always stop the encoder after a capture callback fails.
            self._capture_error = str(exc) or type(exc).__name__
            self.stop()
        finally:
            self._sampling = False
            if self._stopped_at is not None:
                self._finish_input()
            else:
                elapsed = self._clock.elapsed() - timestamp
                self._timer.start(max(1, round(1000 / FRAME_RATE) - elapsed))

    def _complete(self) -> None:
        self._timer.stop()
        self._close_stream()
        self._close_audio()
        if self._stopped_at is None:
            self._stopped_at = self._clock.elapsed()
        if self._writer.error:
            self.failed.emit(self._writer.error)
        elif self._capture_error and self._writer.output is None:
            self.failed.emit(self._capture_error)
        else:
            if self._capture_error:
                self.interrupted.emit(self._capture_error)
            self.finished.emit(self._writer.output)


class _VideoWriter(QThread):
    def __init__(
        self, directory: Path, parent: QObject, *, audio: bool = False
    ) -> None:
        super().__init__(parent)
        self.directory = directory
        self.frames: Queue[tuple[int, QImage]] = Queue(maxsize=2)
        self.audio: Queue[_AudioChunk] = Queue(maxsize=512)
        self.audio_enabled = audio
        self.audio_failed = Event()
        self.stop_requested = Event()
        self.end_timestamp = 0
        self.error: str | None = None
        self.output: Path | None = None

    def stop_at(self, timestamp: int) -> None:
        self.end_timestamp = timestamp
        self.stop_requested.set()

    def run(self) -> None:
        staged: Path | None = None
        try:
            first = self._next_frame()
            if first is None:
                return
            with NamedTemporaryFile(
                prefix=".jobs-recording-",
                suffix=".mp4",
                dir=self.directory,
                delete=False,
            ) as file:
                staged = Path(file.name)
            audio_captured = self._encode(staged, first)
            if self.audio_failed.is_set() and not audio_captured:
                return
            stamp = datetime.now().strftime("%Y.%m.%d %H-%M-%S.%f")
            self.output = self.directory / f"录屏 {stamp}.mp4"
            _publish_file(staged, self.output)
        except Exception as exc:  # noqa: BLE001 - report encoder failures across the thread boundary.
            self.output = None
            self.error = str(exc) or type(exc).__name__
        finally:
            if staged is not None:
                try:
                    staged.unlink(missing_ok=True)
                except OSError as exc:
                    if self.error is None:
                        self.error = str(exc)

    def _next_frame(self) -> tuple[int, QImage] | None:
        while True:
            try:
                return self.frames.get(timeout=0.05)
            except Empty:
                if self.stop_requested.is_set():
                    try:
                        return self.frames.get_nowait()
                    except Empty:
                        return None

    def _encode(self, path: Path, first: tuple[int, QImage]) -> bool:
        origin, image = first
        source_size = image.size()
        width = image.width() + image.width() % 2
        height = image.height() + image.height() % 2
        options = {"preset": "ultrafast", "tune": "zerolatency", "crf": "20"}
        with av.open(
            str(path), mode="w", format="mp4", options={"movflags": "+faststart"}
        ) as container:
            stream = container.add_stream("libx264", rate=FRAME_RATE, options=options)
            stream.width = width
            stream.height = height
            stream.pix_fmt = "yuv420p"
            stream.time_base = VIDEO_TIME_BASE
            stream.codec_context.time_base = VIDEO_TIME_BASE
            stream.codec_context.max_b_frames = 0
            audio = (
                _AudioMux(container, self.audio, origin) if self.audio_enabled else None
            )
            last_packet = None

            def mux(packets) -> None:
                nonlocal last_packet
                for packet in packets:
                    if last_packet is not None:
                        last_packet.duration = max(1, packet.pts - last_packet.pts)
                        container.mux(last_packet)
                    last_packet = packet

            current = first
            last_timestamp = -1
            while current is not None:
                timestamp, image = current
                if image.size() != source_size:
                    # Changing a monitor's scaling must not corrupt an active video stream.
                    image = image.scaled(
                        source_size,
                        Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                frame = _make_frame(image, width, height)
                frame.pts = max(last_timestamp + 1, timestamp - origin)
                frame.time_base = VIDEO_TIME_BASE
                last_timestamp = frame.pts
                mux(stream.encode(frame))
                if audio is not None:
                    audio.advance(last_timestamp - AUDIO_JITTER_BUFFER_MS)
                current = self._next_frame()

            mux(stream.encode())
            if last_packet is None:
                raise RuntimeError(tr("视频编码器没有输出有效画面。"))
            minimum_duration = round(1000 / FRAME_RATE)
            last_duration = max(
                minimum_duration, self.end_timestamp - origin - last_timestamp
            )
            last_packet.duration = last_duration
            container.mux(last_packet)
            if audio is not None:
                audio.advance(last_timestamp + last_duration, finish=True)
                return audio.has_capture
            return False


class _AudioMux:
    """Align native PCM to the first video frame and encode a continuous AAC track."""

    def __init__(
        self, container, chunks: Queue[_AudioChunk], video_origin: int
    ) -> None:
        self.container = container
        self.stream = container.add_stream("aac", rate=AUDIO_RATE)
        self.stream.layout = "stereo"
        self.stream.bit_rate = 160000
        self.stream.time_base = AUDIO_TIME_BASE
        self.chunks = chunks
        self.origin = video_origin / 1000
        self.position = 0
        self.has_capture = False
        self._converted = deque()
        self._pending: av.AudioFrame | None = None
        self._converter: av.AudioResampler | None = None
        self._source_format: tuple[int, int] | None = None
        self._next_source_sample: int | None = None

    def _next_pcm(self, finish: bool) -> av.AudioFrame | None:
        while not self._converted:
            try:
                chunk = self.chunks.get_nowait()
            except Empty:
                if finish and self._converter is not None:
                    self._converted.extend(self._converter.resample(None))
                    self._converter = None
                break
            self._convert(chunk)
        return self._converted.popleft() if self._converted else None

    def _convert(self, chunk: _AudioChunk) -> None:
        layout = "stereo" if chunk.channels == 2 else "mono"
        if self._source_format != (chunk.rate, chunk.channels):
            if self._converter is not None:
                self._converted.extend(self._converter.resample(None))
            self._converter = av.AudioResampler(
                format="s16", layout="stereo", rate=AUDIO_RATE
            )
            self._source_format = (chunk.rate, chunk.channels)
            self._next_source_sample = None
        assert self._converter is not None
        frame = av.AudioFrame("s16", layout, len(chunk.data) // (chunk.channels * 2))
        frame.sample_rate = chunk.rate
        frame.time_base = Fraction(1, chunk.rate)
        start = round((chunk.timestamp - self.origin) * chunk.rate)
        # Snap nearby callbacks to the PCM clock while retaining real gaps, such as WASAPI silence.
        if (
            self._next_source_sample is not None
            and abs(start - self._next_source_sample) < chunk.rate / 125
        ):
            start = self._next_source_sample
        frame.pts = start
        frame.planes[0].update(chunk.data)
        self._next_source_sample = start + frame.samples
        self._converted.extend(self._converter.resample(frame))

    def _write(self, data, count: int) -> None:
        frame = av.AudioFrame("s16", "stereo", count)
        frame.sample_rate = AUDIO_RATE
        frame.time_base = AUDIO_TIME_BASE
        frame.pts = self.position
        frame.planes[0].update(data)
        self.container.mux(self.stream.encode(frame))
        self.position += count

    def _silence_until(self, position: int) -> None:
        while self.position < position:
            count = min(position - self.position, 4096)
            self._write(bytes(count * STEREO_SAMPLE_SIZE), count)

    def advance(self, elapsed_ms: int, *, finish: bool = False) -> None:
        limit = round(elapsed_ms * AUDIO_RATE / 1000)
        while self.position < limit:
            frame = (
                self._pending if self._pending is not None else self._next_pcm(finish)
            )
            if frame is None:
                self._silence_until(limit)
                break
            self._pending = frame
            self._silence_until(min(frame.pts, limit))
            consumed = self.position - frame.pts
            if consumed < 0:
                break
            count = min(frame.samples - consumed, limit - self.position)
            if count > 0:
                start = consumed * STEREO_SAMPLE_SIZE
                end = start + count * STEREO_SAMPLE_SIZE
                self._write(memoryview(frame.planes[0])[start:end], count)
                self.has_capture = True
            if self.position >= frame.pts + frame.samples:
                self._pending = None
        if finish:
            self.container.mux(self.stream.encode())


def _make_frame(image: QImage, width: int, height: int) -> av.VideoFrame:
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    frame = av.VideoFrame(width, height, "rgba")
    plane = frame.planes[0]
    source = image.constBits()
    if (
        image.sizeInBytes() == plane.buffer_size
        and image.bytesPerLine() == plane.line_size
        and width == image.width()
    ):
        plane.update(source)
        return frame

    target = memoryview(plane)
    row_bytes = image.width() * 4
    image_stride = image.bytesPerLine()
    for y in range(image.height()):
        start = y * plane.line_size
        offset = y * image_stride
        target[start : start + row_bytes] = source[offset : offset + row_bytes]
        if width != image.width():
            # Repeat the edge pixel so chroma subsampling preserves the visible edge.
            target[start + row_bytes : start + row_bytes + 4] = source[
                offset + row_bytes - 4 : offset + row_bytes
            ]
    if height != image.height():
        previous = (height - 2) * plane.line_size
        target[previous + plane.line_size : previous + plane.line_size + width * 4] = (
            target[previous : previous + width * 4]
        )
    return frame


def _publish_file(staged: Path, output: Path) -> None:
    if os.name == "nt":
        staged.rename(output)
        return
    if sys.platform == "darwin":
        rename = ctypes.CDLL(None, use_errno=True).renamex_np
        rename.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        rename.restype = ctypes.c_int
        rename_exclusive = 0x00000004
        if rename(os.fsencode(staged), os.fsencode(output), rename_exclusive) == 0:
            return
        error = ctypes.get_errno()
        if error not in (errno.ENOTSUP, errno.ENOSYS, errno.EINVAL):
            raise OSError(error, os.strerror(error), output)
    os.link(staged, output)
