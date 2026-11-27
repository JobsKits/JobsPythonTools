"""Editable tree of access-point memberships confirmed by the user."""

from __future__ import annotations

from collections import defaultdict

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QHeaderView, QHBoxLayout, QInputDialog, QLabel, QPushButton, QSizePolicy,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .dropdown import AnchoredComboBox
from .i18n import localized_device_name, tr
from .icons import device_icon_name, icon
from .theme import LIGHT


_NODE_ID = int(Qt.ItemDataRole.UserRole)
_SEARCH_TEXT = _NODE_ID + 1


class AccessTopologyView(QWidget):
    """Show only explicit access links, with unassigned devices kept visible."""

    node_selected = Signal(str)
    node_activated = Signal(str)

    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.model = model
        self.report = None
        self.busy = False
        self._query = ""
        self._tokens = dict(LIGHT)
        self._icons = {}
        self._items = {}
        self._points = {}
        self._parents = {}

        body = QVBoxLayout(self)
        body.setContentsMargins(6, 8, 6, 0)
        body.setSpacing(8)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        body.addWidget(self.summary)
        self.note = QLabel()
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        self.note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        body.addWidget(self.note)
        actions = QHBoxLayout()
        self.add_button = QPushButton()
        self.add_button.clicked.connect(self._add_point)
        self.role_button = QPushButton()
        self.role_button.clicked.connect(self._toggle_point)
        actions.addWidget(self.add_button)
        actions.addWidget(self.role_button)
        actions.addStretch()
        body.addLayout(actions)

        membership = QHBoxLayout()
        self.parent_label = QLabel()
        membership.addWidget(self.parent_label)
        self.parent_combo = AnchoredComboBox()
        self.parent_combo.setMinimumWidth(120)
        self.parent_combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.parent_label.setBuddy(self.parent_combo)
        self.parent_combo.currentIndexChanged.connect(self._update_buttons)
        membership.addWidget(self.parent_combo, 1)
        self.assign_button = QPushButton()
        self.assign_button.clicked.connect(self._assign)
        membership.addWidget(self.assign_button)
        body.addLayout(membership)

        self.error = QLabel()
        self.error.setObjectName("banner")
        self.error.setProperty("severity", "error")
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.error.setWordWrap(True)
        self.error.hide()
        body.addWidget(self.error)

        self.tree = QTreeWidget()
        self.tree.setObjectName("accessTopologyTree")
        self.tree.setColumnCount(2)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setIconSize(QSize(24, 24))
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.tree.header().setStretchLastSection(False)
        self.tree.setColumnWidth(1, 230)
        self.tree.currentItemChanged.connect(self._selection_changed)
        self.tree.itemDoubleClicked.connect(self._activate_item)
        body.addWidget(self.tree, 1)
        self.retranslate()

    def retranslate(self):
        """Translate presentation while retaining the selected device."""
        self.add_button.setText(tr("添加接入点"))
        self.parent_label.setText(tr("上级接入点"))
        self.parent_combo.setAccessibleName(tr("上级接入点"))
        self.assign_button.setText(tr("确认归属"))
        self.tree.setHeaderLabels([tr("设备"), tr("接入依据")])
        self.tree.setAccessibleName(tr("接入拓扑"))
        self.note.setText(tr("接入关系由你确认。IP、邻居缓存或网关配置无法确定设备实际连接的 AP。"))
        self._render()

    def set_theme(self, tokens):
        """Use the same bundled device pictograms and palette as the map."""
        self._tokens = dict(tokens)
        self._icons.clear()
        self.parent_combo.set_theme(tokens)
        for item in self._items.values():
            key = item.data(0, _SEARCH_TEXT)
            item.setIcon(0, self._pictogram(key[0]))

    def set_busy(self, busy):
        self.busy = bool(busy)
        self._update_buttons()

    def set_report(self, report):
        """Render compatible live, demo or historical results on demand."""
        self.report = report
        self.error.hide()
        self._render()

    def set_search(self, query):
        """Match device name, address or MAC and keep matching branches visible."""
        self._query = query.casefold().strip()
        root = self.tree.invisibleRootItem()
        for index in range(root.childCount()):
            self._filter(root.child(index), False)
        if self.tree.currentItem() and self.tree.currentItem().isHidden():
            self.tree.setCurrentItem(None)

    def _filter(self, item, branch_matched):
        data = item.data(0, _SEARCH_TEXT)
        matches = branch_matched or not self._query or (data is not None and self._query in data[1])
        visible = matches
        for index in range(item.childCount()):
            visible = self._filter(item.child(index), matches) or visible
        item.setHidden(not visible)
        if self._query and visible:
            item.setExpanded(True)
        return visible

    def _pictogram(self, key):
        if key not in self._icons:
            self._icons[key] = icon(key, self._tokens["text"], 24)
        return self._icons[key]

    def _name(self, record):
        return localized_device_name(record, self.report.get("mode", "")) or tr("未知设备")

    def _device_item(self, record, evidence):
        name = self._name(record)
        address = record.get("ip")
        item = QTreeWidgetItem([f"{name}  ·  {address}" if address and name != address else name, evidence])
        device_id = record["id"]
        item.setData(0, _NODE_ID, device_id)
        picture = "router" if record.get("access_source") == "manual" else device_icon_name(record)
        search = " ".join(str(record.get(field) or "") for field in ("ip", "mac", "hostname", "label"))
        item.setData(0, _SEARCH_TEXT, (picture, f"{name} {search}".casefold()))
        item.setIcon(0, self._pictogram(picture))
        item.setToolTip(0, item.text(0))
        item.setToolTip(1, evidence)
        self._items[device_id] = item
        return item

    def _render(self, selection=None):
        previous = selection or self._selected()
        blocked = self.tree.blockSignals(True)
        try:
            self.tree.clear()
            self._items = {}
            self._points = {}
            self._parents = {}
            if self.report is None:
                self.summary.setText(tr("载入或扫描网络后可管理接入拓扑。"))
                return
            records = self.model.candidates(self.report)
            self._points = {item["id"]: item for item in self.model.access_points(self.report)}
            self._parents = {relation["target"]: relation["source"] for relation in self.model.relations(self.report)}
            endpoints = [item for item in records if item["id"] not in self._points]
            pending = [item for item in endpoints if item["id"] not in self._parents]
            children = defaultdict(list)
            downstream = defaultdict(int)
            for item in endpoints:
                parent = self._parents.get(item["id"])
                if parent is not None:
                    children[parent].append(item)
            for item in self._points.values():
                parent = self._parents.get(item["id"])
                if parent is not None:
                    downstream[parent] += 1

            for point in self._points.values():
                device_id = point["id"]
                description = tr("手动确认 · {count} 个直连终端", count=len(children[device_id]))
                if downstream[device_id]:
                    description += " · " + tr("{count} 个下级接入点", count=downstream[device_id])
                self._device_item(point, description)
            for device_id in self._points:
                point_item = self._items[device_id]
                parent = self._parents.get(device_id)
                if parent in self._items:
                    self._items[parent].addChild(point_item)
                else:
                    self.tree.addTopLevelItem(point_item)
                for device in children[device_id]:
                    point_item.addChild(self._device_item(device, tr("手动确认")))

            waiting = QTreeWidgetItem([tr("待归属 · {count}", count=len(pending)), ""])
            waiting.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.tree.addTopLevelItem(waiting)
            for device in pending:
                waiting.addChild(self._device_item(device, tr("待归属")))
            self.summary.setText(tr("{points} 个接入点 · {assigned} 个已归属终端 · {pending} 个待归属",
                                    points=len(self._points), assigned=len(endpoints) - len(pending),
                                    pending=len(pending)))
            self.tree.expandAll()
            if previous in self._items:
                self.tree.setCurrentItem(self._items[previous])
            self.set_search(self._query)
        finally:
            self.tree.blockSignals(blocked)
            self._refresh_choices()

    def _selected(self):
        current = self.tree.currentItem()
        return current.data(0, _NODE_ID) if current else None

    def _selection_changed(self, *_args):
        self.error.hide()
        self._refresh_choices()
        if node_id := self._selected():
            self.node_selected.emit(node_id)

    def _activate_item(self, item, _column):
        node_id = item.data(0, _NODE_ID)
        if node_id and self._points.get(node_id, {}).get("kind") != "manual-access-point":
            self.node_activated.emit(node_id)

    def _refresh_choices(self):
        selected = self._selected()
        blocked = self.parent_combo.blockSignals(True)
        try:
            self.parent_combo.clear()
            self.parent_combo.addItem(tr("无上级接入点") if selected in self._points else tr("待归属"), None)
            for point_id, point in self._points.items():
                if point_id != selected:
                    address = point.get("ip")
                    name = self._name(point)
                    self.parent_combo.addItem(f"{name} · {address}" if address and address != name else name, point_id)
            parent = self._parents.get(selected)
            self.parent_combo.setCurrentIndex(max(0, self.parent_combo.findData(parent)))
        finally:
            self.parent_combo.blockSignals(blocked)
        self._update_buttons()

    def _update_buttons(self):
        target = self._selected()
        editable = self.report is not None and not self.busy
        self.add_button.setEnabled(editable)
        self.role_button.setEnabled(editable and bool(target))
        self.role_button.setText(tr("移除接入点") if target in self._points else tr("设为接入点"))
        self.parent_combo.setEnabled(editable and bool(target) and self.parent_combo.count() > 1)
        self.assign_button.setEnabled(self.parent_combo.isEnabled()
                                      and self.parent_combo.currentData() != self._parents.get(target))

    def _change(self, operation, *args):
        if self.report is None or self.busy:
            return
        try:
            new_id = operation(self.report, *args)
        except (ValueError, OSError) as exc:
            self.error.setText(tr(str(exc)))
            self.error.show()
            self._refresh_choices()
            return
        self.error.hide()
        self._render(new_id)
        self.node_selected.emit(self._selected() or "")

    def _add_point(self):
        dialog = QInputDialog(self)
        dialog.setWindowTitle(tr("添加接入点"))
        dialog.setLabelText(tr("接入点名称"))
        dialog.setOkButtonText(tr("添加"))
        dialog.setCancelButtonText(tr("取消"))
        try:
            if dialog.exec() == QInputDialog.DialogCode.Accepted:
                self._change(self.model.add_access_point, dialog.textValue())
        finally:
            dialog.deleteLater()

    def _toggle_point(self):
        if selected := self._selected():
            operation = self.model.remove_access_point if selected in self._points else self.model.set_access_point
            self._change(operation, selected)

    def _assign(self):
        if selected := self._selected():
            self._change(self.model.assign, selected, self.parent_combo.currentData())
