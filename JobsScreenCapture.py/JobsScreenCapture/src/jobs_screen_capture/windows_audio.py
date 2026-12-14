"""Record playback from the Windows default output using WASAPI loopback."""

from array import array
from collections.abc import Callable
from threading import Event, Thread
from time import monotonic

_CENTER = (181, 181)
_BASS = (90, 90)
_LEFT = (181, 0)
_RIGHT = (0, 181)
_SURROUND = {
    3: (_CENTER,),
    4: (_LEFT, _RIGHT),
    5: (_CENTER, _LEFT, _RIGHT),
    6: (_CENTER, _BASS, _LEFT, _RIGHT),
    7: (_CENTER, _BASS, _CENTER, _LEFT, _RIGHT),
    8: (_CENTER, _BASS, _LEFT, _RIGHT, _LEFT, _RIGHT),
}


def _stereo_mix(data: bytes, channels: int) -> bytes:
    # Windows PCM and supported Windows Python interpreters are little-endian.
    samples = memoryview(data).cast("h")
    if channels <= 8:
        coefficients = _SURROUND[channels]
    else:
        extra = tuple((_LEFT, _RIGHT)[index % 2] for index in range(channels - 8))
        coefficients = _SURROUND[8] + extra
    output = array("h")
    for offset in range(0, len(samples), channels):
        left = samples[offset] * 256
        right = samples[offset + 1] * 256
        for channel, (left_gain, right_gain) in enumerate(coefficients, start=2):
            value = samples[offset + channel]
            left += value * left_gain
            right += value * right_gain
        output.append(max(-32768, min(32767, left >> 8)))
        output.append(max(-32768, min(32767, right >> 8)))
    return output.tobytes()


def _buffer_start(time_info, frames: int, rate: int) -> float | None:
    latest = time_info.get("current_time", 0.0)
    first = time_info.get("input_buffer_adc_time", 0.0)
    latency = latest - first
    if first <= 0 or not 0 < latency <= 1:
        # Some drivers leave the ADC timestamp unset or ahead of the callback clock.
        return None
    return monotonic() - max(latency, frames / rate)


class WindowsAudioSource:
    """One recording's audio endpoint. WASAPI callbacks never touch the GUI."""

    def __init__(
        self,
        on_samples: Callable[[bytes, int, int, float | None], None],
        on_error: Callable[[str], None],
    ) -> None:
        self._on_samples = on_samples
        self._on_error = on_error
        self._stopped = Event()
        self._ready = Event()
        self._thread: Thread | None = None
        self._callback_error = ""

    @property
    def is_ready(self) -> bool:
        return self._ready.is_set()

    def start(self) -> None:
        if self._thread is not None or self._stopped.is_set():
            return
        self._thread = Thread(target=self._record, name="WASAPI loopback", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        # Device teardown can block in PortAudio. Its owner closes it on the worker.
        self._stopped.set()

    def _record(self) -> None:
        try:
            import pyaudiowpatch as pyaudio

            with pyaudio.PyAudio() as audio:
                device = audio.get_default_wasapi_loopback()
                if not device.get("isLoopbackDevice"):
                    raise RuntimeError("默认声音输出没有可用的 WASAPI 回环。")
                rate = round(device["defaultSampleRate"])
                channels = device["maxInputChannels"]
                if rate < 1 or channels < 1:
                    raise RuntimeError("声音输出设备返回了无效的采样率或声道数。")

                def capture(data, frames, time_info, _status):
                    if self._stopped.is_set():
                        return None, pyaudio.paAbort
                    try:
                        if data:
                            timestamp = _buffer_start(time_info, frames, rate)
                            if len(data) != frames * channels * 2:
                                raise RuntimeError(
                                    "声音输出设备返回了不完整的 PCM 数据。"
                                )
                            if channels > 2:
                                data = _stereo_mix(data, channels)
                            if not self._stopped.is_set():
                                self._on_samples(
                                    data, rate, min(channels, 2), timestamp
                                )
                    except Exception as error:  # noqa: BLE001 - exceptions must not escape PortAudio callbacks.
                        self._callback_error = str(error) or type(error).__name__
                        return None, pyaudio.paAbort
                    return None, pyaudio.paContinue

                if self._stopped.is_set():
                    return
                stream = audio.open(
                    input=True,
                    input_device_index=device["index"],
                    channels=channels,
                    rate=rate,
                    format=pyaudio.paInt16,
                    frames_per_buffer=max(1, rate // 50),
                    stream_callback=capture,
                    start=False,
                )
                if self._stopped.is_set():
                    return
                stream.start_stream()
                self._ready.set()
                self._monitor(stream)
        except Exception as error:  # noqa: BLE001 - relay backend failures to the recording controller.
            if not self._stopped.is_set() or self._callback_error:
                reason = str(error) or type(error).__name__
                self._on_error(f"Windows 系统声音采集失败。{reason}")

    def _monitor(self, stream) -> None:
        while not self._stopped.wait(0.1):
            if self._callback_error:
                break
            if not stream.is_active():
                raise RuntimeError("默认声音输出已关闭或断开。")
        if self._callback_error:
            raise RuntimeError(self._callback_error)
