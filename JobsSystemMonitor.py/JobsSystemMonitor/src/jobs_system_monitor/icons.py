"""本地资源图标与系统文件图标。Created by Jobs."""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QFileInfo
from PySide6.QtGui import QColor, QIcon, QImage, QPainter
from PySide6.QtWidgets import QFileIconProvider


def asset_path(relative: str) -> Path:
    """按源码或冻结运行时位置寻找随包资源。"""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / "assets" / relative


@lru_cache(maxsize=24)
def metric_icon(name: str, rgba: int) -> QImage:
    """为资源的透明轮廓着色，兼顾悬浮条深浅色和菜单栏模板。"""
    image = QImage(str(asset_path(f"metrics/{name}.png")))
    if image.isNull():
        return image
    image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(image.rect(), QColor.fromRgba(rgba))
    painter.end()
    return image


def application_bundle(executable: str | None) -> Path | None:
    """定位包含可执行文件的外层 macOS App，包含应用自带的辅助进程。"""
    if sys.platform != "darwin" or not executable:
        return None
    path = Path(executable)
    for candidate in (*reversed(path.parents), path):
        if candidate.suffix.lower() == ".app":
            return candidate
    return None


@lru_cache(maxsize=256)
def _file_icon(path: str) -> QIcon:
    """从本机文件管理器获取图标，并复用已解析的可执行文件图标。"""
    provider = QFileIconProvider()
    if path:
        info = QFileInfo(path)
        if info.exists():
            icon = provider.icon(info)
            if not icon.isNull():
                return icon
    return provider.icon(QFileIconProvider.IconType.File)


def process_icon(executable: str | None) -> QIcon:
    """从 GUI 主线程获取 App 或 exe 图标，路径不可见时使用系统文件图标。"""
    bundle = application_bundle(executable)
    return _file_icon(str(bundle) if bundle else executable or "")
