"""Offline language badges rendered from bundled SVG flags, not emoji fonts.

The mapping is a display convention for the language selector; locale values
and native-language labels stay unchanged. A system choice uses a globe.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

from PySide6.QtCore import QByteArray, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .i18n import normalize_language
from .icons import icon


LANGUAGE_FLAGS = {
    "zh_CN": "CN", "zh_TW": "CN", "bo": "CN",
    "en": "US", "ja": "JP", "fr": "FR", "es": "ES",
    "de": "DE", "ru": "RU", "ko": "KR",
}
FLAG_COUNTRIES = frozenset(LANGUAGE_FLAGS.values())


@lru_cache(maxsize=8)
def flag_svg_bytes(country: str) -> bytes:
    """Read a known flag from source, zipapp, or the frozen resources tree."""
    country = str(country).upper()
    if country not in FLAG_COUNTRIES:
        raise ValueError(f"Unsupported flag asset: {country}")
    name = country.lower() + ".svg"
    try:
        return resources.files("netscope").joinpath("assets", "flags", name).read_bytes()
    except (FileNotFoundError, ModuleNotFoundError, OSError) as exc:
        raise RuntimeError(f"Missing bundled language flag: assets/flags/{name}") from exc


def language_icon(code: str, size: int = 24) -> QIcon:
    """Return an icon with a ``size × round(size * .75)`` logical canvas.

    Flags retain their original aspect ratio inside that canvas. Two-times
    backing resolution keeps small native controls sharp on HiDPI displays.
    Call after creating QApplication, just like the application's other icons.
    """
    width = max(8, min(int(size), 256))
    height = max(6, round(width * .75))
    country = LANGUAGE_FLAGS.get(normalize_language(code))
    if country is None:
        # A locale selected by the operating system has no fixed country badge.
        globe = icon("globe", size=height)
        image = QPixmap(width * 2, height * 2)
        image.fill(Qt.GlobalColor.transparent)
        image.setDevicePixelRatio(2)
        painter = QPainter(image)
        try:
            globe.paint(painter, QRect((width - height) // 2, 0, height, height))
        finally:
            painter.end()
        return QIcon(image)
    renderer = QSvgRenderer(QByteArray(flag_svg_bytes(country)))
    if not renderer.isValid():
        raise RuntimeError(f"Invalid bundled language flag: {country}")
    bounds = renderer.viewBoxF()
    scale = min((width - 1.0) / bounds.width(), (height - 1.0) / bounds.height())
    target = QRectF((width - bounds.width() * scale) / 2,
                    (height - bounds.height() * scale) / 2,
                    bounds.width() * scale, bounds.height() * scale)
    image = QPixmap(width * 2, height * 2)
    image.fill(Qt.GlobalColor.transparent)
    image.setDevicePixelRatio(2)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter, target)
        # A subtle boundary keeps white flag fields visible in the light theme.
        painter.setPen(QPen(QColor(60, 80, 95, 90), .45))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(target)
    finally:
        painter.end()
    return QIcon(image)
