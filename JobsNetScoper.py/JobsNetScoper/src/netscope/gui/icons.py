"""Bundled, original vector pictograms; no system emoji or remote resources."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

from PySide6.QtCore import QByteArray, Qt, QRectF
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


DEVICE_TYPES = (
    "laptop", "desktop", "phone", "tablet", "router", "switch", "server",
    "nas", "printer", "camera", "tv", "iot", "unknown", "network", "app",
)
DEVICE_LABELS = {
    "laptop": "笔记本电脑", "desktop": "台式电脑", "phone": "手机",
    "tablet": "平板电脑", "router": "路由器 / 网关", "switch": "交换机通告",
    "server": "服务器", "nas": "NAS 存储", "printer": "打印机",
    "camera": "摄像设备", "tv": "电视", "iot": "智能设备",
    "unknown": "未知设备", "network": "逻辑网段", "app": "JobsNetScoper",
}
_ACTIONS = {
    "refresh", "scan", "play", "stop", "radar", "eye", "upload", "download",
    "folder", "open", "settings", "terminal", "clear", "copy", "save",
    "search", "zoom-in", "zoom-out", "fit", "layout", "list", "activity",
    "info", "help", "sun", "moon", "check", "alert", "chevron-down",
    "chevron-right", "edit", "close", "pause", "arrow-down", "connection",
    "palette", "globe",
}
_ALIASES = {
    "computer": "desktop", "pc": "desktop", "monitor": "desktop",
    "smartphone": "phone", "mobile": "phone", "iphone": "phone",
    "android": "phone", "ipad": "tablet", "gateway": "router",
    "segment": "network", "device": "unknown", "generic": "unknown",
    "storage": "nas", "network-switch": "switch", "wifi": "router",
    "smart-tv": "tv", "television": "tv", "security-camera": "camera",
    "sniff": "radar", "capture": "radar", "observe": "eye",
    "import": "upload", "export": "download", "external-link": "open",
    "folder-open": "folder", "trash": "clear", "trash-2": "clear",
    "reset": "layout", "relayout": "layout", "table": "list",
    "diagnose": "info", "doctor": "info", "information": "info",
    "warning": "alert", "error": "alert", "x": "close",
    "system": "desktop", "follow": "arrow-down", "log": "terminal",
    "network-wired": "network", "logo": "app",
    "cache": "eye", "demo": "play",
}


def normalize_device_type(value: object) -> str:
    """Map display hints to supported pictograms without guessing an unknown host."""
    name = str(value or "unknown").strip().lower()
    name = _ALIASES.get(name, name)
    return name if name in DEVICE_TYPES else "unknown"


def device_icon_name(node: dict) -> str:
    """Use the display annotation or known topology role to choose a pictogram."""
    role_icons = {"local": "laptop", "gateway": "router", "neighbor": "switch", "segment": "network"}
    return normalize_device_type(node.get("display_type") or role_icons.get(node.get("kind")))


@lru_cache(maxsize=100)
def _resource(name: str) -> str:
    """Load the authoritative package resource from source, zipapp or frozen app."""
    try:
        return resources.files("netscope").joinpath("assets", "icons", name).read_text(encoding="utf-8")
    except (FileNotFoundError, ModuleNotFoundError, OSError) as exc:
        raise RuntimeError(f"GUI 图标资源缺失：assets/icons/{name}。请重新解压完整运行包。") from exc


def svg_bytes(name: str, color: str | None = None) -> bytes:
    """Return a self-contained SVG, optionally tinting its semantic outline."""
    name = _ALIASES.get(str(name).strip().lower(), str(name).strip().lower())
    asset = f"{name}.svg" if name in DEVICE_TYPES else f"action-{name if name in _ACTIONS else 'help'}.svg"
    data = _resource(asset)
    if color:
        tint = QColor(color)
        if not tint.isValid():
            raise ValueError(f"无效图标颜色：{color}")
        data = data.replace("#26364a", tint.name())
    return data.encode("utf-8")


def renderer(name: str, color: str | None = None) -> QSvgRenderer:
    """Create a validated renderer; caller retains it for repeated drawing."""
    instance = QSvgRenderer(QByteArray(svg_bytes(name, color)))
    if not instance.isValid():
        raise RuntimeError(f"GUI 图标无法解析：{name}")
    return instance


def pixmap(name: str, size: int = 80, color: str | None = None) -> QPixmap:
    """Rasterize at two-times density for a sharp native widget icon."""
    size = max(8, min(int(size), 1024))
    # Validate resources before a paint device exists. An exception while a
    # QPainter is active must never destroy its QPixmap first.
    instance = renderer(name, color)
    image = QPixmap(size * 2, size * 2)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        instance.render(painter, QRectF(0, 0, size * 2, size * 2))
    finally:
        painter.end()
    image.setDevicePixelRatio(2)
    return image


def icon(name: str, color: str | None = None, size: int = 24) -> QIcon:
    """Build an action/device QIcon using only bundled SVG resources."""
    return QIcon(pixmap(name, size, color))
