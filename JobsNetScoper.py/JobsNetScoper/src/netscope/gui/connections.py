"""User-initiated links to native LAN service clients.

Targets are rebuilt from the selected IPv4 address, never from a discovered
URL or a device name. A successful dispatch means that the operating system
accepted a request; it is not proof of authentication, mounting, or reachability.
"""

from __future__ import annotations

import ipaddress
import os
import platform
from urllib.parse import quote, unquote, urlsplit

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPalette
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ..identification import advertised_device_model
from .dropdown import AnchoredComboBox
from .i18n import tr, translate_text
from .icons import icon
from .preferences import DEVICE_TYPE_LABELS


_PROTOCOLS = {
    "smb": "SMB 文件共享",
    "afp": "AFP 文件共享（macOS）",
    "http": "HTTP 管理页面",
    "https": "HTTPS 管理页面",
}
_BAD_SHARE = frozenset('/\\:<>"|?*')


def _plain(value: object, limit: int = 240) -> str:
    return "".join(char if char.isprintable() else " " for char in str(value))[:limit]


def system_version_label(device: dict) -> str:
    """Keep explicit origin visible while leaving unknown devices unclassified."""
    version = device.get("os_version")
    source = device.get("os_version_source")
    origins = {"local-system": "本机系统", "manual": "手动标注"}
    if isinstance(source, str) and source in origins and isinstance(version, str) and version.strip():
        return f"{_plain(version)} · {tr(origins[source])}"
    return tr("未识别")


def _address(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("请输入有效的设备 IPv4 地址。")
    try:
        address = ipaddress.IPv4Address(value)
    except ipaddress.AddressValueError as exc:
        raise ValueError("请输入有效的设备 IPv4 地址。") from exc
    if (address.is_unspecified or address.is_loopback or address.is_multicast
            or address.is_reserved or int(address) >> 24 == 0):
        raise ValueError("请输入有效的设备 IPv4 地址。")
    return str(address)


def _share(value: object) -> str:
    if (not isinstance(value, str) or len(value) > 255
            or any(not char.isprintable() or char in _BAD_SHARE for char in value)):
        raise ValueError("共享名称无效：请只填写一个共享名，例如 Data，不要填写完整路径或账号密码。")
    value = value.strip()
    if value in {".", ".."} or "@" in value:
        raise ValueError("共享名称无效：请只填写一个共享名，例如 Data，不要填写完整路径或账号密码。")
    return value


def build_connection_url(ip: str, protocol: str = "smb", share_name: str = "") -> str:
    """Build a credential-free URL from one validated address and share name."""
    host = _address(ip)
    if not isinstance(protocol, str) or protocol not in _PROTOCOLS:
        raise ValueError("不支持的连接协议。")
    share = _share(share_name)
    if protocol in {"http", "https"} and share:
        raise ValueError("网页连接不接受共享名称。")
    return f"{protocol}://{host}/" + quote(share, safe="")


def _validated_url(url: str) -> tuple[str, str, str, str]:
    """Validate dispatch input again, including percent-encoded path attacks."""
    if not isinstance(url, str) or len(url) > 4096 or any(not char.isprintable() for char in url):
        raise ValueError("连接地址无效。")
    try:
        parsed = urlsplit(url)
        host = _address(parsed.hostname)
        if (parsed.username is not None or parsed.password is not None or parsed.port is not None
                or parsed.query or parsed.fragment or parsed.netloc != host
                or not parsed.path.startswith("/")):
            raise ValueError("连接地址无效。")
        share = unquote(parsed.path[1:], encoding="utf-8", errors="strict")
        normalized = build_connection_url(host, parsed.scheme, share)
        if normalized != url:
            raise ValueError("连接地址无效。")
    except (TypeError, UnicodeError, ValueError) as exc:
        raise ValueError("连接地址无效。") from exc
    return normalized, parsed.scheme, host, share


def open_connection_url(url: str, *, system: str | None = None) -> bool:
    """Hand a validated target to the OS without passwords or shell commands."""
    target, protocol, host, share = _validated_url(url)
    current_system = platform.system() if system is None else system
    if protocol == "afp" and current_system != "Darwin":
        raise ValueError("AFP 连接仅支持 macOS。")
    if protocol == "smb" and current_system == "Windows":
        # ShellExecute opens the UNC share in Explorer and owns authentication.
        # A share is one validated component, never a file or executable path.
        unc = "\\\\" + host + ("\\" + share if share else "")
        os.startfile(unc, "open")
        return True
    return bool(QDesktopServices.openUrl(QUrl.fromEncoded(target.encode("ascii"), QUrl.ParsingMode.StrictMode)))


class ConnectionDialog(QDialog):
    """Preview a real device's connection target and dispatch only on a click."""

    message = Signal(str, str)  # (level, raw message); parent owns the run log.

    def __init__(self, device: dict, parent=None, *, allow_connection: bool = True, theme_tokens=None):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("connectionDialog")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(520)
        self.resize(620, 1)
        self.setStyleSheet("""
QDialog#connectionDialog { background: transparent; }
QDialog#connectionDialog QFrame#connectionSurface {
    background: palette(base); border: 1px solid palette(mid); border-radius: 12px;
}
QDialog#connectionDialog QLabel,
QDialog#connectionDialog QLineEdit,
QDialog#connectionDialog QComboBox,
QDialog#connectionDialog QPushButton { font-size: 18px; }
QDialog#connectionDialog QLabel#connectionHeading { font-size: 20px; font-weight: 700; }
QDialog#connectionDialog QLabel#connectionDeviceTitle { font-size: 22px; font-weight: 650; }
QDialog#connectionDialog QPushButton { font-weight: 600; }
QDialog#connectionDialog QPushButton#connectionClose {
    background: #bf3343; color: #ffffff; border: 1px solid #bf3343;
    border-radius: 6px; padding: 7px 16px;
}
QDialog#connectionDialog QPushButton#connectionClose:hover {
    background: #ad2435; color: #ffffff; border-color: #ad2435;
}
QDialog#connectionDialog QPushButton#connectionClose:pressed {
    background: #941c2c; color: #ffffff; border-color: #941c2c;
}
QDialog#connectionDialog QPushButton#connectionClose:focus {
    border: 2px solid #7b1827;
}
QDialog#connectionDialog QPushButton#connectionClose:disabled {
    background: #c67f87; color: #ffffff; border-color: #c67f87;
}
""")
        self._system = platform.system()
        self._ip = device.get("ip")
        self._allowed = bool(allow_connection and device.get("kind") != "segment")
        self._status_key = ""
        self._status_values = {}
        self._status_error = False
        self._target = ""
        self._labels: list[tuple[QLabel, str]] = []
        self._device = device
        self._refreshing_ui = False
        self._ui_ready = False
        self._ui_timer = QTimer(self)
        self._ui_timer.setSingleShot(True)
        self._ui_timer.timeout.connect(self.retranslate)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        surface = QFrame()
        surface.setObjectName("connectionSurface")
        outer.addWidget(surface)
        body = self._body = QVBoxLayout(surface)
        body.setContentsMargins(20, 20, 20, 20)
        body.setSpacing(12)
        self.dialog_title = self._label("连接设备")
        self.dialog_title.setObjectName("connectionHeading")
        body.addWidget(self.dialog_title)
        self.device_title = QLabel(_plain(device.get("display_name") or device.get("label")
                                        or device.get("hostname") or self._ip or ""))
        self.device_title.setTextFormat(Qt.TextFormat.PlainText)
        self.device_title.setObjectName("connectionDeviceTitle")
        self.device_title.setWordWrap(True)
        self.device_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        body.addWidget(self.device_title)
        facts = self._facts = QFormLayout()
        facts.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        facts.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        facts.setHorizontalSpacing(14)
        facts.setVerticalSpacing(4)
        self.device_type = self._add_fact("设备类型")
        if device.get("hostname") and device["hostname"] != self.device_title.text():
            self._add_fact("主机名", _plain(device["hostname"]))
        if device.get("mac"):
            self._add_fact("MAC 地址", _plain(device["mac"]))
        self.model_claim = advertised_device_model(device)
        if self.model_claim:
            self.device_model = self._add_fact("设备型号")
        self.device_os = self._add_fact("系统版本")
        body.addLayout(facts)
        body.addWidget(self._label("账号密码由系统连接窗口处理。", muted=True))

        form = self._form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(12)
        self.address_view = QLineEdit(_plain(self._ip or ""))
        self.address_view.setReadOnly(True)
        self.protocol_combo = AnchoredComboBox()
        if theme_tokens is not None:
            self.protocol_combo.set_theme(theme_tokens)
        for protocol in ("smb", "afp", "http", "https"):
            if protocol != "afp" or self._system == "Darwin":
                self.protocol_combo.addItem("", protocol)
        self.share_edit = QLineEdit()
        self.share_edit.setMaxLength(255)
        self.target_view = QLineEdit()
        self.target_view.setReadOnly(True)
        form.addRow(self._label("设备地址", buddy=self.address_view), self.address_view)
        form.addRow(self._label("连接方式", buddy=self.protocol_combo), self.protocol_combo)
        self.share_label = self._label("共享名称（可选）", buddy=self.share_edit)
        form.addRow(self.share_label, self.share_edit)
        form.addRow(self._label("连接地址", buddy=self.target_view), self.target_view)
        body.addLayout(form)
        self.service_note = self._label("仅在设备启用对应服务时才能连接。", muted=True)
        body.addWidget(self.service_note)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status.setObjectName("banner")
        body.addWidget(self.status)
        self.buttons = QWidget()
        self.buttons.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        actions = QHBoxLayout(self.buttons)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(12)
        self.connect_button = QPushButton()
        self.connect_button.setObjectName("primary")
        self.connect_button.setDefault(True)
        self.close_button = QPushButton()
        self.close_button.setObjectName("connectionClose")
        self.close_button.setAutoDefault(False)
        # An explicit row keeps the requested order on macOS and Windows alike.
        actions.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignLeft)
        actions.addStretch(1)
        actions.addWidget(self.connect_button, 0, Qt.AlignmentFlag.AlignRight)
        body.addWidget(self.buttons)
        self.connect_button.clicked.connect(self.connect_device)
        self.close_button.clicked.connect(self.reject)
        self.protocol_combo.currentIndexChanged.connect(self._refresh_target)
        self.share_edit.textChanged.connect(self._refresh_target)
        self._ui_ready = True
        self.retranslate()

    def _label(self, source: str, *, muted=False, buddy=None) -> QLabel:
        label = QLabel()
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        if muted:
            label.setObjectName("muted")
        if buddy is not None:
            label.setBuddy(buddy)
        else:
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._labels.append((label, source))
        return label

    def _add_fact(self, name: str, value: str = "") -> QLabel:
        text = QLabel(value)
        text.setTextFormat(Qt.TextFormat.PlainText)
        text.setWordWrap(True)
        text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._facts.addRow(self._label(name, muted=True, buddy=text), text)
        return text

    def retranslate(self):
        if not self._ui_ready or self._refreshing_ui:
            return
        self._ui_timer.stop()
        self._refreshing_ui = True
        try:
            title = tr("连接设备")
            self.setWindowTitle(title)
            self.setAccessibleName(title)
            for label, source in self._labels:
                label.setText(tr(source))
                if isinstance(label.buddy(), QLabel):
                    label.buddy().setAccessibleName(label.text())
            self.device_type.setText(tr(DEVICE_TYPE_LABELS.get(self._device.get("display_type"), "未识别")))
            self.device_os.setText(system_version_label(self._device))
            if self.model_claim:
                model, source = self.model_claim
                self.device_model.setText(f"{_plain(model)} · {tr('设备通告')} {source}")
            blocked = self.protocol_combo.blockSignals(True)
            for index in range(self.protocol_combo.count()):
                self.protocol_combo.setItemText(index, tr(_PROTOCOLS[self.protocol_combo.itemData(index)]))
            self.protocol_combo.blockSignals(blocked)
            self.share_edit.setPlaceholderText(tr("留空列出共享；例如 Data"))
            self.connect_button.setText(tr("连接"))
            self.close_button.setText(tr("关闭"))
            self.address_view.setAccessibleName(tr("设备地址"))
            self.protocol_combo.setAccessibleName(tr("连接方式"))
            self.share_edit.setAccessibleName(tr("共享名称（可选）"))
            self.target_view.setAccessibleName(tr("连接地址"))
            self._update_metrics()
            self._refresh_icon()
            self._refresh_target(preserve_status=True)
        finally:
            self._refreshing_ui = False
        self._fit_content()

    def _update_metrics(self):
        """Keep the selected script's family and give enlarged text real space."""
        families = QApplication.font().families()
        for control in self.findChildren(QWidget):
            if isinstance(control, (QLabel, QLineEdit, QComboBox, QPushButton)):
                font = control.font()
                if font.families() != families:
                    font.setFamilies(families)
                    control.setFont(font)
                control.ensurePolished()
        fields = (self.address_view, self.protocol_combo, self.share_edit, self.target_view)
        for control in fields:
            control.setMinimumHeight(max(44, control.fontMetrics().height() + 16))
        buttons = (self.close_button, self.connect_button)
        width = max(112, *(button.fontMetrics().horizontalAdvance(button.text()) + 60 for button in buttons))
        height = max(46, *(button.fontMetrics().height() + 18 for button in buttons),
                     *(button.sizeHint().height() for button in buttons))
        for button in buttons:
            button.setFixedSize(width, height)

    def _fit_content(self):
        """Fit current wrapped content instead of reserving an empty footer."""
        if not self._ui_ready or self._refreshing_ui:
            return
        self._form.invalidate()
        self._facts.invalidate()
        self._body.invalidate()
        self._body.activate()
        outer = self.layout()
        outer.invalidate()
        outer.activate()
        height = outer.totalHeightForWidth(self.width())
        if height < 0:
            height = outer.totalSizeHint().height()
        self.resize(self.width(), max(height, self.minimumSizeHint().height()))
        outer.activate()

    def _refresh_icon(self):
        self.connect_button.ensurePolished()
        color = self.connect_button.palette().color(QPalette.ColorRole.ButtonText).name()
        self.connect_button.setIcon(icon("folder", color, 20))
        self.connect_button.setIconSize(QSize(20, 20))

    def _show_status(self, source: str, *, error=False, **values):
        self._status_key, self._status_values, self._status_error = source, values, error
        displayed = {key: translate_text(value) if key == "reason" else value for key, value in values.items()}
        self.status.setText(tr(source, **displayed) if source else "")
        self.status.setVisible(bool(source))
        self.status.setProperty("severity", "error" if error else "info")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self._fit_content()

    def _refresh_target(self, *_args, preserve_status=False):
        protocol = self.protocol_combo.currentData()
        shared = protocol in {"smb", "afp"}
        self.share_edit.setEnabled(shared and self._allowed)
        self.share_label.setEnabled(shared and self._allowed)
        self.protocol_combo.setEnabled(self._allowed)
        self._target = ""
        try:
            if not self._allowed:
                raise ValueError("演示或逻辑节点不能用于实际连接。")
            self._target = build_connection_url(self._ip, protocol, self.share_edit.text() if shared else "")
        except ValueError as exc:
            self.target_view.clear()
            self.connect_button.setEnabled(False)
            self._show_status(str(exc), error=True)
            return
        self.target_view.setText(self._target)
        self.target_view.setCursorPosition(0)
        self.connect_button.setEnabled(True)
        if preserve_status:
            self._show_status(self._status_key, error=self._status_error, **self._status_values)
        else:
            self._show_status("")

    def connect_device(self):
        """Hand off the request and dismiss the dialog once the system accepts it."""
        self._refresh_target()
        if not self._target or not self._allowed:
            return
        target = self._target
        try:
            accepted = open_connection_url(target, system=self._system)
            if not accepted:
                raise OSError("系统未能打开连接入口。请确认设备支持所选服务。")
        except (OSError, ValueError, RuntimeError, AttributeError) as exc:
            reason = _plain(str(exc), 400)
            self._show_status("连接请求失败：{reason}", error=True, reason=reason)
            self.message.emit("ERROR", "连接请求失败：{reason}".format(reason=reason))
            return
        source = "已请求系统打开 {target}；请在系统窗口完成认证，实际连接结果以系统窗口为准。"
        self.message.emit("INFO", source.format(target=target))
        self.accept()

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() in (QEvent.Type.LanguageChange, QEvent.Type.PaletteChange,
                             QEvent.Type.StyleChange, QEvent.Type.FontChange)
                and getattr(self, "_ui_ready", False) and not self._refreshing_ui):
            # An owned timer coalesces palette/style/font events and is cancelled
            # automatically when the dialog is deleted.
            self._ui_timer.start(0)
