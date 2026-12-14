"""Capture MacOS system playback and the selected display regions with ScreenCaptureKit."""

import ctypes as ct
import math
import time
import weakref
from array import array
from dataclasses import dataclass
from threading import RLock

import CoreMedia as cm
import Foundation
import objc
import ScreenCaptureKit as sc
from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication, QImage

from .selection import _combine


class _AudioBuffer(ct.Structure):
    _fields_ = [
        ("channels", ct.c_uint32),
        ("size", ct.c_uint32),
        ("data", ct.c_void_p),
    ]


class _StereoBufferList(ct.Structure):
    _fields_ = [("count", ct.c_uint32), ("buffers", _AudioBuffer * 2)]


_core_media = ct.CDLL("/System/Library/Frameworks/CoreMedia.framework/CoreMedia")
_get_audio_list = _core_media.CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer
_get_audio_list.argtypes = [
    ct.c_void_p,
    ct.POINTER(ct.c_size_t),
    ct.POINTER(_StereoBufferList),
    ct.c_size_t,
    ct.c_void_p,
    ct.c_void_p,
    ct.c_uint32,
    ct.POINTER(ct.c_void_p),
]
_get_audio_list.restype = ct.c_int32
_get_image = _core_media.CMSampleBufferGetImageBuffer
_get_image.argtypes = [ct.c_void_p]
_get_image.restype = ct.c_void_p
_core_video = ct.CDLL("/System/Library/Frameworks/CoreVideo.framework/CoreVideo")


def _pixel_buffer_function(name, result, *arguments):
    function = getattr(_core_video, "CVPixelBuffer" + name)
    function.argtypes = [ct.c_void_p, *arguments]
    function.restype = result
    return function


_lock_pixels = _pixel_buffer_function("LockBaseAddress", ct.c_int32, ct.c_uint64)
_unlock_pixels = _pixel_buffer_function("UnlockBaseAddress", ct.c_int32, ct.c_uint64)
_pixel_format = _pixel_buffer_function("GetPixelFormatType", ct.c_uint32)
_pixel_address = _pixel_buffer_function("GetBaseAddress", ct.c_void_p)
_pixel_width = _pixel_buffer_function("GetWidth", ct.c_size_t)
_pixel_height = _pixel_buffer_function("GetHeight", ct.c_size_t)
_pixel_stride = _pixel_buffer_function("GetBytesPerRow", ct.c_size_t)
_bgra = int.from_bytes(b"BGRA", "big")
_read_only = 1
_foundation = ct.CDLL(
    "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
)
_release = _foundation.CFRelease
_release.argtypes = [ct.c_void_p]
_release.restype = None
_float_pcm = 1
_big_endian_pcm = 2
_signed_pcm = 4
_lpcm = int.from_bytes(b"lpcm", "big")


def _to_sample(value):
    if not math.isfinite(value):
        return 0
    return min(32767, max(-32768, round(value * 32768)))


def _audio_bytes(sample):
    frames = cm.CMSampleBufferGetNumSamples(sample)
    if not frames or not cm.CMSampleBufferDataIsReady(sample):
        return None
    description = cm.CMSampleBufferGetFormatDescription(sample)
    if description is None:
        raise RuntimeError("MacOS 没有返回系统音频格式。")
    rate, format_id, flags, _, _, _, channels, bits, _ = (
        cm.CMAudioFormatDescriptionGetStreamBasicDescription(description)
    )
    if (
        format_id != _lpcm
        or channels not in (1, 2)
        or flags & _big_endian_pcm
        or rate <= 0
    ):
        raise RuntimeError("MacOS 返回了不支持的系统音频格式。")
    is_float = bits == 32 and bool(flags & _float_pcm)
    is_int = bits == 16 and bool(flags & _signed_pcm)
    if not (is_float or is_int):
        raise RuntimeError("MacOS 返回了不支持的系统音频采样格式。")

    buffers = _StereoBufferList()
    backing = ct.c_void_p()
    result = _get_audio_list(
        objc.pyobjc_id(sample),
        None,
        ct.byref(buffers),
        ct.sizeof(buffers),
        None,
        None,
        0,
        ct.byref(backing),
    )
    try:
        if result or buffers.count not in (1, 2):
            raise RuntimeError(f"无法读取 MacOS 系统音频数据 ({result})。")
        item_size = 4 if is_float else 2
        format_code = "f" if is_float else "h"
        planes = []
        for index in range(buffers.count):
            buffer = buffers.buffers[index]
            count = frames * buffer.channels
            if count <= 0 or buffer.size < count * item_size or not buffer.data:
                raise RuntimeError("MacOS 返回了不完整的系统音频数据。")
            plane = array(format_code)
            plane.frombytes(ct.string_at(buffer.data, count * item_size))
            planes.append(plane)
    finally:
        if backing:
            _release(backing)

    if len(planes) == 2:
        if len(planes[0]) != frames or len(planes[1]) != frames:
            raise RuntimeError("MacOS 返回了无效的立体声音频数据。")
        values = (value for frame in zip(*planes, strict=True) for value in frame)
        pcm = array("h", map(_to_sample, values) if is_float else values)
    else:
        if len(planes[0]) != frames * channels:
            raise RuntimeError("MacOS 返回了无效的交错音频数据。")
        pcm = array("h", map(_to_sample, planes[0])) if is_float else planes[0]
    return pcm.tobytes(), round(rate), channels


def _video_bytes(sample):
    pixel_buffer = _get_image(objc.pyobjc_id(sample))
    if not pixel_buffer:
        return None
    if _pixel_format(pixel_buffer) != _bgra:
        raise RuntimeError("MacOS 返回了不支持的屏幕画面格式。")
    if _lock_pixels(pixel_buffer, _read_only):
        raise RuntimeError("无法读取 MacOS 屏幕画面。")
    try:
        width = _pixel_width(pixel_buffer)
        height = _pixel_height(pixel_buffer)
        stride = _pixel_stride(pixel_buffer)
        pixels = _pixel_address(pixel_buffer)
        if pixels and width and height and stride >= width * 4:
            return ct.string_at(pixels, stride * height), width, height, stride
        return None
    finally:
        _unlock_pixels(pixel_buffer, _read_only)


@dataclass
class _DisplayCapture:
    stream: object
    region: QRect | None
    scale: float
    started: bool = False
    frame: tuple[bytes, int, int, int] | None = None


class _JobsSystemAudioOutput(
    Foundation.NSObject,
    protocols=[
        objc.protocolNamed("SCStreamOutput"),
        objc.protocolNamed("SCStreamDelegate"),
    ],
):
    @objc.python_method
    def bind(self, source):
        self._source = weakref.ref(source)

    def stream_didOutputSampleBuffer_ofType_(self, stream, sample, output_type):
        source = self._source()
        if source is None:
            return
        if output_type == sc.SCStreamOutputTypeAudio:
            source._samples(sample)
        elif output_type == sc.SCStreamOutputTypeScreen:
            source._video_frame(objc.pyobjc_id(stream), sample)

    def stream_didStopWithError_(self, stream, error):
        source = self._source()
        if source is not None:
            source._failed(f"MacOS 屏幕采集已停止：{error.localizedDescription()}")


class MacAudioSource:
    """One asynchronous capture session. Callbacks may run off the GUI thread."""

    def __init__(self, on_samples, on_error, *, region=None):
        self._on_samples = on_samples
        self._on_error = on_error
        self._lock = RLock()
        self._clock = cm.CMClockGetHostTimeClock()
        self._output = _JobsSystemAudioOutput.alloc().init()
        self._output.bind(self)
        self._captures = {}
        self._region = None if region is None else QRect(region)
        self._screens = (
            {
                screen.geometry().getRect(): screen.devicePixelRatio()
                for screen in QGuiApplication.screens()
            }
            if region is not None
            else {}
        )
        self._starting = False
        self._ready = False
        self._stopped = False

    @property
    def is_ready(self):
        with self._lock:
            return self._ready

    def start(self):
        with self._lock:
            if self._starting or self._stopped or self._captures:
                return
            self._starting = True
        if not hasattr(sc.SCStreamConfiguration, "setCapturesAudio_"):
            self._failed("录制系统声音需要 MacOS 13 或更新版本。")
            return
        try:
            sc.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(
                True, True, self._configure_stream
            )
        except (objc.error, RuntimeError) as error:
            self._failed(f"无法开始 MacOS 系统音频采集：{error}")

    def _configure_stream(self, content, error):
        if error is not None or content is None:
            detail = (
                error.localizedDescription()
                if error is not None
                else "没有可用的内容源"
            )
            self._failed(f"无法访问 MacOS 屏幕与系统音频录制：{detail}")
            return
        with self._lock:
            if self._stopped:
                return
            try:
                captures = self._create_captures(content.displays())
                for capture in captures:
                    identifier = objc.pyobjc_id(capture.stream)
                    self._captures[identifier] = capture
                    try:
                        capture.stream.startCaptureWithCompletionHandler_(
                            lambda error, key=identifier: self._start_completed(
                                key, error
                            )
                        )
                    except (objc.error, RuntimeError):
                        self._captures.pop(identifier, None)
                        raise
            except Exception as failure:  # noqa: BLE001 - native callback must not unwind.
                self._failed(f"无法开始 MacOS 屏幕采集：{failure}")

    def _create_captures(self, displays):
        captures = []
        for display in displays:
            frame = display.frame()
            bounds = QRect(
                round(frame.origin.x),
                round(frame.origin.y),
                round(frame.size.width),
                round(frame.size.height),
            )
            part = None if self._region is None else self._region.intersected(bounds)
            if part is not None and part.isEmpty():
                continue
            scale = self._screens.get(bounds.getRect(), 1.0)
            captures.append(
                self._create_display_capture(
                    display,
                    bounds,
                    part,
                    scale,
                    with_audio=not captures,
                )
            )
            if part is None:
                break
        if not captures:
            raise RuntimeError("找不到选区对应的显示器。")
        return captures

    def _create_display_capture(self, display, bounds, part, scale, *, with_audio):
        settings = sc.SCStreamConfiguration.alloc().init()
        settings.setCapturesAudio_(with_audio)
        if with_audio:
            settings.setSampleRate_(48_000)
            settings.setChannelCount_(2)
            settings.setExcludesCurrentProcessAudio_(False)
        if part is None:
            settings.setWidth_(16)
            settings.setHeight_(16)
            settings.setMinimumFrameInterval_(cm.CMTimeMake(1, 1))
        else:
            settings.setWidth_(max(2, round(part.width() * scale)))
            settings.setHeight_(max(2, round(part.height() * scale)))
            settings.setSourceRect_(
                (
                    (part.x() - bounds.x(), part.y() - bounds.y()),
                    (part.width(), part.height()),
                )
            )
            settings.setPixelFormat_(_bgra)
            settings.setMinimumFrameInterval_(cm.CMTimeMake(1, 24))
        source = sc.SCContentFilter.alloc().initWithDisplay_excludingWindows_(
            display, []
        )
        stream = sc.SCStream.alloc().initWithFilter_configuration_delegate_(
            source, settings, self._output
        )
        if with_audio:
            self._add_stream_output(stream, sc.SCStreamOutputTypeAudio)
        if part is not None:
            self._add_stream_output(stream, sc.SCStreamOutputTypeScreen)
        return _DisplayCapture(stream, part, scale)

    def _add_stream_output(self, stream, output_type):
        added, error = stream.addStreamOutput_type_sampleHandlerQueue_error_(
            self._output, output_type, None, None
        )
        if not added:
            message = (
                error.localizedDescription() if error else "添加屏幕采集输出失败。"
            )
            raise RuntimeError(message)

    def _start_completed(self, identifier, error):
        with self._lock:
            if error is not None:
                self._captures.pop(identifier, None)
                self._failed(
                    f"无法启动 MacOS 系统音频录制：{error.localizedDescription()}"
                )
                return
            capture = self._captures.get(identifier)
            if capture is None:
                return
            capture.started = True
            if self._stopped:
                self._stop_stream(identifier)
            elif all(current.started for current in self._captures.values()):
                self._starting = False
                self._ready = True

    def _video_frame(self, identifier, sample):
        with self._lock:
            if self._stopped or identifier not in self._captures:
                return
        try:
            frame = _video_bytes(sample)
        except Exception as error:  # noqa: BLE001 - native callback must not unwind.
            self._failed(f"无法读取 MacOS 屏幕画面：{error}")
            return
        if frame is not None:
            with self._lock:
                capture = self._captures.get(identifier)
                if capture is not None and not self._stopped:
                    capture.frame = frame

    def capture_image(self, region):
        """Return the newest region frame on the Qt GUI thread, if available."""
        with self._lock:
            if self._stopped or not self._ready or region != self._region:
                return None
            frames = [
                (capture.region, capture.frame, capture.scale)
                for capture in self._captures.values()
            ]
        if not frames or any(
            part is None or frame is None for part, frame, _ in frames
        ):
            return None
        images = []
        for part, (pixels, width, height, stride), _ in frames:
            image = QImage(
                pixels, width, height, stride, QImage.Format.Format_RGB32
            ).copy()
            images.append((part, image))
        return _combine(region, images, max(scale for _, _, scale in frames))

    def _samples(self, sample):
        with self._lock:
            if self._stopped:
                return
        try:
            data = _audio_bytes(sample)
            if data is None:
                return
            native_time = cm.CMTimeGetSeconds(
                cm.CMSampleBufferGetPresentationTimeStamp(sample)
            )
            native_now = cm.CMTimeGetSeconds(cm.CMClockGetTime(self._clock))
            offset = native_time - native_now
            timestamp = time.monotonic() + offset if -2 <= offset <= 0.5 else None
        except Exception as error:  # noqa: BLE001 - keep Python failures inside the ObjC callback.
            self._failed(f"无法读取 MacOS 系统音频：{error}")
            return
        with self._lock:
            if not self._stopped:
                self._on_samples(*data, timestamp)

    def _failed(self, message):
        with self._lock:
            if self._stopped:
                return
            self.stop()
            self._on_error(message)

    def stop(self):
        with self._lock:
            self._stopped = True
            self._ready = False
            for identifier, capture in tuple(self._captures.items()):
                if capture.started:
                    self._stop_stream(identifier)

    def _stop_stream(self, identifier):
        stream = self._captures.pop(identifier).stream

        # Keep both native objects alive until screen capture has stopped.
        def stopped(_error, _stream=stream, _output=self._output):
            pass

        stream.stopCaptureWithCompletionHandler_(stopped)
