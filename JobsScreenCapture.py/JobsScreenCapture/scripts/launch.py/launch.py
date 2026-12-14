"""Entry point for the packaged desktop app and its build-time smoke test."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def self_test():
    """Verify bundled Qt, its multimedia backend, and the recording pipeline."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_MEDIA_BACKEND"] = "ffmpeg"

    from array import array
    from math import sin, tau
    from struct import iter_unpack
    from time import monotonic

    import av
    from jobs_screen_capture.recording import RegionRecording

    if sys.platform == "darwin":
        from jobs_screen_capture.macos_audio import MacAudioSource

        if not callable(MacAudioSource):
            raise RuntimeError("ScreenCaptureKit backend unavailable.")
    elif sys.platform == "win32":
        from pyaudiowpatch import PyAudio

        if not callable(PyAudio):
            raise RuntimeError("WASAPI loopback backend unavailable.")
    from PySide6.QtCore import QEventLoop, QRect, QTimer
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtMultimedia import QMediaPlayer
    from PySide6.QtWidgets import QApplication

    app = QApplication(["JobsScreenCapture Self Test"])
    player = QMediaPlayer(app)
    if not player.isAvailable():
        raise RuntimeError("Qt FFmpeg multimedia backend unavailable.")

    class TestTone:
        def __init__(self, on_samples, _on_error):
            self.on_samples = on_samples
            self.is_ready = False
            self.clock = 0.0
            self.sample = 0
            self.timer = QTimer(app, interval=10)
            self.timer.timeout.connect(self.emit)

        def start(self):
            self.is_ready = True
            self.clock = monotonic()
            self.timer.start()

        def stop(self):
            self.timer.stop()

        def emit(self):
            rate = 44100
            count = 441
            pcm = array(
                "h",
                (
                    int(9000 * sin(tau * 440 * i / rate))
                    for i in range(self.sample, self.sample + count)
                ),
            )
            self.on_samples(pcm.tobytes(), rate, 1, self.clock + self.sample / rate)
            self.sample += count

    with TemporaryDirectory(prefix="jobs-screen-capture-self-test-") as folder:

        def capture(region):
            image = QImage(region.size(), QImage.Format.Format_RGB32)
            image.fill(QColor("#1db387"))
            return image

        def record(factory):
            outcomes = []
            errors = []
            loop = QEventLoop()
            recorder = RegionRecording(
                QRect(0, 0, 65, 49),
                Path(folder),
                capture,
                app,
                audio_source_factory=factory,
            )
            recorder.finished.connect(outcomes.append)
            recorder.failed.connect(errors.append)
            recorder.interrupted.connect(errors.append)
            recorder.finished.connect(loop.quit)
            recorder.failed.connect(loop.quit)
            # The first capture and MP4 finalization both need an active event loop.
            QTimer.singleShot(0, recorder.start)
            QTimer.singleShot(450, recorder, recorder.stop)
            loop.exec()
            recorder.deleteLater()
            if errors or len(outcomes) != 1 or outcomes[0] is None:
                raise RuntimeError(f"Recording failed: {errors or 'no MP4 produced'}.")
            return outcomes[0]

        silent_path = record(None)
        with av.open(str(silent_path)) as recorded:
            if recorded.streams.audio or next(recorded.decode(video=0), None) is None:
                raise RuntimeError("Silent recording did not produce a video-only MP4.")

        voiced_path = record(TestTone)
        with av.open(str(voiced_path)) as recorded:
            stream = recorded.streams.video[0]
            frames = iter(recorded.decode(stream))
            frame = next(frames, None)
            if (
                stream.codec_context.name != "h264"
                or frame is None
                or frame.width != 66
                or frame.height != 50
                or next(frames, None) is None
            ):
                raise RuntimeError(
                    "The bundled encoder did not produce the expected H.264 video."
                )
            video_duration = float(stream.duration * stream.time_base)
        with av.open(str(voiced_path)) as recorded:
            if len(recorded.streams.audio) != 1:
                raise RuntimeError(
                    "The bundled encoder did not produce an audio track."
                )
            audio = recorded.streams.audio[0]
            audio_duration = float(audio.duration * audio.time_base)
            if (
                audio.codec_context.name != "aac"
                or abs(video_duration - audio_duration) > 0.025
            ):
                raise RuntimeError("AAC track duration did not match the video.")
            peak = max(
                (
                    abs(value)
                    for frame in recorded.decode(audio)
                    for (value,) in iter_unpack(
                        "=f", memoryview(frame.planes[0])[: frame.samples * 4]
                    )
                ),
                default=0.0,
            )
            if peak < 0.04:
                raise RuntimeError(
                    "The bundled encoder did not preserve the audible test tone."
                )
    return 0


def main():
    if sys.argv[1:] == ["--self-test"]:
        try:
            return self_test()
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            if sys.stderr is not None:
                print(f"JobsScreenCapture self-test: {error}", file=sys.stderr)
            return 1

    from jobs_screen_capture.app import main as run_app

    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())
