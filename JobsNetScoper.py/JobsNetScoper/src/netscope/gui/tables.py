"""Lightweight Qt data models for complete device and flow lists."""

from __future__ import annotations

import ipaddress

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor
from .connections import system_version_label
from .i18n import tr, localized_device_name, format_number


STATUS_LABELS = {"local": "本机", "responded": "本次响应", "observed": "本次观察",
                 "cached": "邻居缓存", "configured": "配置记录", "unverified": "未验证"}


def status_label(status: str | None, historical=False) -> str:
    """Use a consistent historical qualifier without altering original evidence."""
    if historical:
        return tr({"local": "当时本机", "responded": "当时响应", "observed": "当时观察",
                   "cached": "历史缓存", "configured": "当时配置", "unverified": "未验证"}.get(status, status or "—"))
    return tr(STATUS_LABELS.get(status, status or "—"))


class RecordsModel(QAbstractTableModel):
    """Expose dictionaries without creating thousands of per-cell QWidget objects."""

    def __init__(self, kind="devices", parent=None):
        super().__init__(parent)
        self.kind = kind
        self.records = []
        self.tokens = {}
        self.historical = False
        self.headers = (["IP 地址", "名称", "设备类型", "MAC 地址", "状态", "响应延迟", "TCP 端口", "系统版本"]
                        if kind == "devices" else ["源地址", "目标地址", "协议", "包数", "字节数"])

    def set_records(self, records: list[dict], historical=False):
        """Replace a snapshot atomically so proxy sorting stays coherent."""
        self.beginResetModel()
        self.records = records
        self.historical = historical
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        """Return top-level row count for the flat table."""
        return 0 if parent.isValid() else len(self.records)

    def retranslate(self):
        """Notify display changes without a model reset or losing selections."""
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, len(self.headers) - 1)
        if self.records:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.records) - 1, len(self.headers) - 1),
                                  [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole,
                                   Qt.ItemDataRole.AccessibleTextRole])

    def columnCount(self, parent=QModelIndex()):
        """Expose the stable set of user-facing columns."""
        return len(self.headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        """Show readable headers and optional row ordinals."""
        if role == Qt.ItemDataRole.DisplayRole:
            return tr(self.headers[section]) if orientation == Qt.Orientation.Horizontal else section + 1
        return None

    def _value(self, row: dict, column: int):
        """Format data without changing stored evidence or discovery status."""
        if self.kind == "flows":
            return row.get(("source", "target", "protocol", "packets", "bytes")[column], "")
        if column == 0:
            return row.get("ip", "")
        if column == 1:
            return localized_device_name(row)
        if column == 2:
            from .preferences import DEVICE_TYPE_LABELS
            return tr(DEVICE_TYPE_LABELS.get(row.get("display_type", "unknown"), "未知设备"))
        if column == 3:
            return row.get("mac") or (tr("地址冲突") if row.get("mac_conflicts") else "—")
        if column == 4:
            status = row.get("status", "unverified")
            return status_label(status, self.historical)
        if column == 5:
            rtt = row.get("rtt_ms")
            return format_number(rtt, 1) + " ms" if isinstance(rtt, (int, float)) else "—"
        if column == 7:
            return system_version_label(row)
        return ", ".join(map(str, row.get("open_ports", []))) or "—"

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        """Supply display, sort, accessibility and state-colour values."""
        if not index.isValid() or not 0 <= index.row() < len(self.records):
            return None
        row = self.records[index.row()]
        value = self._value(row, index.column())
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
            return format_number(value) if isinstance(value, (int, float)) else str(value)
        if role == Qt.ItemDataRole.UserRole:
            if index.column() == 0 or (self.kind == "flows" and index.column() == 1):
                try:
                    return int(ipaddress.ip_address(str(value)))
                except ValueError:
                    return -1
            if self.kind == "flows" and index.column() >= 3:
                return int(value or 0)
            if self.kind == "devices" and index.column() == 5:
                return row.get("rtt_ms") if row.get("rtt_ms") is not None else 1e12
            return str(value)
        if role == Qt.ItemDataRole.ForegroundRole and self.tokens:
            if self.kind == "devices" and index.column() == 4:
                token = "positive" if not self.historical and row.get("status") in ("local", "responded", "observed") else "muted"
                return QColor(self.tokens[token])
        return None
