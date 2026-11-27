"""Interactive evidence-aware topology scene with concrete vector device icons."""

from __future__ import annotations

import copy
import math
from pathlib import Path
import sys

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QInputDevice, QPainter,
                          QPainterPath, QPen)
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import (QApplication, QGraphicsItem, QGraphicsObject,
                              QGraphicsPathItem, QGraphicsScene, QGraphicsView,
                              QPinchGesture)

from .icons import DEVICE_LABELS, device_icon_name, renderer
from .i18n import tr, translate_text, localized_device_name, format_timestamp


_DEFAULT_THEME = {
    "bg": "#f2f5f7", "surface": "#ffffff", "surface_alt": "#f4f7f9",
    "border": "#d9e2e9", "text": "#243446", "muted": "#64768a",
    "accent": "#16818b", "accent_soft": "#e5f4f3", "positive": "#168767",
    "warning": "#b57815", "danger": "#c3535e", "grid": "#d8e3e9",
}
_STATUS = {"local": "本机", "responded": "本次响应", "observed": "本次观察",
           "cached": "缓存记录", "configured": "配置记录", "unverified": "未验证"}
_EDGE_LABELS = {"default-route": "默认路由配置", "lldp-advertisement": "LLDP 通告",
                "observed-traffic": "通信观察", "subnet-membership": "网段归属"}
_CARD_W, _CARD_H, _SEGMENT_H = 164.0, 130.0, 60.0


def _mode_label(report: dict) -> str:
    """Keep fictional and historical data unmistakable in shared graph exports."""
    labels = []
    if report.get("mode") == "demo":
        labels.append(tr("演示数据"))
    if report.get("mode") == "pcap":
        labels.append(tr("历史抓包"))
    elif report.get("historical"):
        labels.append(tr("历史快照"))
    return " · ".join(labels)


def _clean(value: object, maximum: int = 300) -> str:
    """Constrain untrusted network labels to readable text only."""
    text = "".join(char if ord(char) >= 32 and not 127 <= ord(char) <= 159 else " "
                   for char in str(value or ""))
    return text[:maximum]


def _display_name(node: dict) -> str:
    """Choose the user-visible device label while preserving logical-segment meaning."""
    if node.get("kind") == "segment":
        return tr("逻辑网段")
    value = node.get("display_name") or node.get("hostname") or node.get("label")
    if value:
        return _clean(localized_device_name({**node, "display_name": value}))
    fallback = ("本机电脑" if node.get("kind") == "local" else
                "默认网关" if node.get("kind") == "gateway" else
                "邻居通告设备" if node.get("kind") == "neighbor" else
                DEVICE_LABELS[device_icon_name(node)])
    return _clean(localized_device_name({**node, "display_name": fallback, "name_source": "generated"}))


class _NodeItem(QGraphicsObject):
    """A draggable, keyboard-focusable device card with an actual SVG pictogram."""

    def __init__(self, data: dict, view: "TopologyView"):
        super().__init__()
        self.data_record = data
        self.node_id = str(data["id"])
        self.view = view
        self.card_height = _SEGMENT_H if data.get("kind") == "segment" else _CARD_H
        self.edges: list[_EdgeItem] = []
        self.pictogram = renderer(device_icon_name(data), view.tokens["text"])
        self.hovered = False
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
                      QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
                      QGraphicsItem.GraphicsItemFlag.ItemIsFocusable |
                      QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.retranslate()
        self.setZValue(2)

    def retranslate(self):
        """Refresh only human-readable metadata, retaining node identity/position."""
        data = self.data_record
        detail = [str(data.get("ip") or data.get("label") or ""), _display_name(data)]
        if data.get("mac"):
            detail.append(str(data["mac"]))
        detail.append(translate_text(data.get("type_reason") or "图标用于展示设备类型；未知设备可手动标注"))
        detail.append(tr(_STATUS.get(data.get("status"), "未验证")))
        if data.get("kind") == "neighbor":
            detail.append(tr("根据 LLDP 通告绘制，未验证物理直连"))
        self.setToolTip("\n".join(_clean(item) for item in detail if item))
        self.update()

    def boundingRect(self) -> QRectF:
        """Include the selected border in the item's redraw bounds."""
        return QRectF(-2, -2, _CARD_W + 4, self.card_height + 4)

    def _text(self, painter: QPainter, rect: QRectF, text: str, *, size: int,
              color: str, bold: bool = False, monospace: bool = False):
        """Draw centered, safely elided card text with a consistent hierarchy."""
        font = QFont(QApplication.font())
        if monospace:
            font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPixelSize(size)
        font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(color))
        metrics = QFontMetricsF(font)
        value = metrics.elidedText(_clean(text), Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip, value)

    def paint(self, painter: QPainter, option, widget=None):
        """Render a concrete device, address and evidence status in the active theme."""
        theme = self.view.tokens
        selected = self.isSelected() or self.hasFocus()
        is_segment = self.data_record.get("kind") == "segment"
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        background = theme["accent_soft"] if selected else theme["surface_alt"] if is_segment else theme["surface"]
        stroke = theme["accent"] if selected else theme["border"]
        pen = QPen(QColor(stroke), 2.1 if selected else 1.1)
        if is_segment:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(QRectF(0, 0, _CARD_W, self.card_height), 11, 11)
        if self.hovered and not selected:
            painter.setPen(QPen(QColor(theme["accent"]), 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(0, 0, _CARD_W, self.card_height), 11, 11)
        name = _display_name(self.data_record)
        address = _clean(self.data_record.get("ip") or self.data_record.get("label") or "")
        if is_segment:
            address = address.replace("逻辑网段 ", "")
            # The logical grouping gets a compact diagram node, leaving the
            # available vertical space for readable actual device cards.
            self.pictogram.render(painter, QRectF(8, 5, 40, 40))
            self._text(painter, QRectF(49, 4, 108, 19), name, size=12,
                       color=theme["text"], bold=True)
            self._text(painter, QRectF(49, 24, 108, 16), address, size=10,
                       color=theme["muted"], monospace=True)
            self._text(painter, QRectF(5, 43, _CARD_W - 10, 14), tr("地址分组 · 非物理设备"), size=9,
                       color=theme["muted"])
            return
        elif self.data_record.get("kind") == "neighbor" and not self.data_record.get("ip"):
            address = (tr("通告端口 {port}", port=_clean(self.data_record["port_id"])) if self.data_record.get("port_id")
                       else _clean(self.data_record.get("mac") or tr("地址未知")))
        self.pictogram.render(painter, QRectF((_CARD_W - 60) / 2, 4, 60, 60))
        self._text(painter, QRectF(8, 66, _CARD_W - 16, 22), name, size=14,
                   color=theme["text"], bold=True)
        self._text(painter, QRectF(7, 89, _CARD_W - 14, 19), address, size=12,
                   color=theme["muted"], monospace=True)
        status = self.data_record.get("status", "unverified")
        if is_segment:
            label, tone = "地址分组 · 非物理设备", theme["muted"]
        elif self.data_record.get("kind") == "neighbor":
            label, tone = "协议通告 · 未确认直连", theme["muted"]
        else:
            label = _STATUS.get(status, "未验证")
            if self.view.report.get("historical") or self.view.report.get("mode") == "pcap":
                label = {"local": "历史本机配置", "responded": "历史响应记录",
                         "observed": "历史观察记录", "cached": "历史缓存记录",
                         "configured": "历史配置记录"}.get(status, "历史未验证记录")
                if self.view.report.get("mode") == "pcap" and status == "observed":
                    label = "历史抓包记录"
            label = tr(label)
            if self.view.report.get("mode") == "demo":
                label = tr("演示 · ") + label
            historical = self.view.report.get("historical") or self.view.report.get("mode") == "pcap"
            tone = theme["muted"] if historical else theme["positive"] if status in ("local", "responded", "observed") else theme["warning"]
        if is_segment or self.data_record.get("kind") == "neighbor":
            label = tr(label)
        self._text(painter, QRectF(6, 110, _CARD_W - 12, 17), label, size=11, color=tone)
        if self.data_record.get("type_source") in ("manual", "user", "hint", "inferred", "hostname"):
            badge = "标注" if self.data_record.get("type_source") in ("manual", "user") else "推测"
            self._text(painter, QRectF(_CARD_W - 39, 6, 34, 17), tr(badge), size=9, color=theme["muted"])

    def itemChange(self, change, value):
        """Update only connected edges while the user drags a node."""
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for edge in self.edges:
                edge.update_path()
        return super().itemChange(change, value)

    def hoverEnterEvent(self, event):
        """Expose a visible hover state without changing selection."""
        self.hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        """Return to the persistent selected or unselected card state."""
        self.hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        """Use a closed hand while dragging and retain Qt selection semantics."""
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        """Expand the scene after a completed move so a dragged node stays reachable."""
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)
        self.view._refresh_scene_bounds()


class _EdgeItem(QGraphicsPathItem):
    """Evidence-labelled relation between two movable device cards."""

    def __init__(self, data: dict, source: _NodeItem, target: _NodeItem, view: "TopologyView"):
        super().__init__()
        self.data_record, self.source, self.target, self.view = data, source, target, view
        self.traffic_lane = sum(edge.data_record.get("kind") == "observed-traffic" for edge in view.edges)
        source.edges.append(self)
        target.edges.append(self)
        self.setZValue(0)
        self.retranslate()
        self.update_path()

    def retranslate(self):
        """Translate relation semantics without rewriting observed link metadata."""
        data = self.data_record
        self.setToolTip(tr(_EDGE_LABELS.get(data.get("kind"), "关系")) + "\n" +
                        _clean(data.get("label")) + "\n" +
                        tr("网段归属推断，未验证物理接线" if data.get("kind") == "subnet-membership" else
                           "关系来自观测或配置，不等于直接物理接线"))
        self.update()

    def update_path(self):
        """Connect card boundaries, bending vertical relationships around the labels."""
        source_h, target_h = self.source.card_height, self.target.card_height
        a = self.source.pos() + QPointF(_CARD_W / 2, source_h / 2)
        b = self.target.pos() + QPointF(_CARD_W / 2, target_h / 2)
        path = QPainterPath()
        if self.data_record.get("kind") == "observed-traffic":
            # Traffic crosses hierarchy levels; route it through a side corridor so
            # an observed conversation never looks like a physical node in the path.
            bounds = QRectF()
            for item in self.view.nodes.values():
                bounds = bounds.united(item.sceneBoundingRect())
            right = (a.x() + b.x()) / 2 > bounds.center().x()
            outer_x = bounds.right() + 28 + self.traffic_lane % 4 * 12 if right else bounds.left() - 28 - self.traffic_lane % 4 * 12
            if abs(a.y() - b.y()) < min(source_h, target_h) * .45:
                start = a - QPointF(0, source_h / 2)
                end = b - QPointF(0, target_h / 2)
                upper_y = min(start.y(), end.y()) - 26 - self.traffic_lane % 4 * 8
                points = [start, QPointF(start.x(), upper_y), QPointF(end.x(), upper_y), end]
            else:
                direction = 1 if b.y() > a.y() else -1
                start = a + QPointF(0, direction * source_h / 2)
                end = b - QPointF(0, direction * target_h / 2)
                first_y, last_y = start.y() + direction * 22, end.y() - direction * 22
                points = [start, QPointF(start.x(), first_y), QPointF(outer_x, first_y),
                          QPointF(outer_x, last_y), QPointF(end.x(), last_y), end]
            path.moveTo(points[0])
            for index, point in enumerate(points[1:-1], 1):
                before, after = points[index - 1], points[index + 1]
                incoming, outgoing = point - before, after - point
                in_length = math.hypot(incoming.x(), incoming.y())
                out_length = math.hypot(outgoing.x(), outgoing.y())
                radius = min(10, in_length / 2, out_length / 2)
                if in_length and out_length:
                    path.lineTo(point - incoming * (radius / in_length))
                    path.quadTo(point, point + outgoing * (radius / out_length))
                else:
                    path.lineTo(point)
            path.lineTo(points[-1])
        elif abs(a.y() - b.y()) < min(source_h, target_h) * 0.45:
            direction = 1 if b.x() >= a.x() else -1
            start = a + QPointF(direction * _CARD_W / 2, 0)
            end = b - QPointF(direction * _CARD_W / 2, 0)
            path.moveTo(start)
            path.lineTo(end)
        else:
            direction = 1 if b.y() > a.y() else -1
            start = a + QPointF(0, direction * source_h / 2)
            end = b - QPointF(0, direction * target_h / 2)
            middle = (start.y() + end.y()) / 2
            path.moveTo(start)
            path.cubicTo(QPointF(start.x(), middle), QPointF(end.x(), middle), end)
        self.setPath(path)
        self.update_style()

    def update_style(self):
        """Keep configuration, inferred membership and traffic visually distinct."""
        kind = self.data_record.get("kind")
        theme = self.view.tokens
        if kind == "observed-traffic":
            color, width = theme["positive"], 1.8
        elif kind == "lldp-advertisement":
            color, width = theme["warning"], 1.6
        elif self.data_record.get("confidence") == "configured":
            color, width = theme["accent"], 1.7
        else:
            color, width = theme["muted"], 1.35
        pen = QPen(QColor(color), width)
        if kind == "lldp-advertisement" or self.data_record.get("confidence") == "inferred":
            pen.setDashPattern([4, 4])
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        self.setPen(pen)
        self.setVisible(kind != "observed-traffic" or self.view.show_traffic)

    def boundingRect(self) -> QRectF:
        """Allow the short relationship label around the line midpoint to repaint."""
        return super().boundingRect().adjusted(-120, -20, 120, 20)

    def paint(self, painter: QPainter, option, widget=None):
        """Draw the relation and, for small graphs, its short evidence label."""
        super().paint(painter, option, widget)
        kind = self.data_record.get("kind")
        if kind == "subnet-membership" or len(self.view.nodes) > 25:
            return
        middle = self.path().pointAtPercent(0.5)
        label = tr(_EDGE_LABELS.get(kind, "关系"))
        font = QFont(QApplication.font())
        font.setPixelSize(10)
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        label = metrics.elidedText(label, Qt.TextElideMode.ElideRight, 220)
        width = metrics.horizontalAdvance(label) + 14
        box = QRectF(middle.x() - width / 2, middle.y() - 13, width, 20)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.view.tokens["surface"]))
        painter.drawRoundedRect(box, 4, 4)
        painter.setPen(self.pen().color())
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, label)


class TopologyView(QGraphicsView):
    """Native topology workspace with selection, movement, zoom and honest export."""

    node_selected = Signal(str)
    node_activated = Signal(str)
    selection_changed = Signal(str)
    notice_changed = Signal(str)
    graph_limit = 300

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("topologyCanvas")
        self.tokens = dict(_DEFAULT_THEME)
        self.report: dict = {}
        self.nodes: dict[str, _NodeItem] = {}
        self.edges: list[_EdgeItem] = []
        self.show_traffic = True
        self.search = ""
        self.hidden_nodes = 0
        self._selected = ""
        self._fitting = False
        self._notice = ""
        self._native_gesture_active = False
        self._pinch_gesture_active = False
        self._zoom_has_padding = False
        self._shown_once = False
        # macOS and Wayland deliver native magnification. Registering Qt's
        # touch recognizer there as well can count the same pinch twice.
        self._pinch_fallback = (sys.platform != "darwin"
                                and not QApplication.platformName().lower().startswith("wayland"))
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._scene.selectionChanged.connect(self._selection_changed)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setRenderHints(QPainter.RenderHint.Antialiasing |
                            QPainter.RenderHint.TextAntialiasing |
                            QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.setBackgroundBrush(QColor(self.tokens["bg"]))
        if self._pinch_fallback:
            self.viewport().setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents)
            self.viewport().grabGesture(Qt.GestureType.PinchGesture)
        self.setAccessibleName(tr("网络拓扑画布"))
        self.setAccessibleDescription(tr("双指滑动平移，双指捏合或鼠标滚轮缩放；空白处拖动画布，点击设备查看详情。"))
        self.setMinimumSize(360, 260)
        self.set_report({})

    def set_report(self, report: dict):
        """Replace graph data using a private snapshot and retain only valid edges."""
        self.report = copy.deepcopy(report)
        self._selected = ""
        self.nodes.clear()
        self.edges.clear()
        self._scene.clear()
        raw_nodes = self.report.get("nodes") or self.report.get("devices") or []
        raw_nodes = [dict(node) for node in raw_nodes if isinstance(node, dict) and node.get("id")]
        unique: dict[str, dict] = {}
        for data in raw_nodes:
            unique.setdefault(str(data["id"]), data)
        # Retain navigation context before ordinary hosts when a huge result is clipped.
        special = [n for n in unique.values() if n.get("kind") in ("local", "gateway", "segment", "neighbor")]
        regular = [n for n in unique.values() if n.get("kind") not in ("local", "gateway", "segment", "neighbor")]
        visible = (special + regular)[:self.graph_limit]
        self.hidden_nodes = max(0, len(unique) - len(visible))
        for data in visible:
            item = _NodeItem(data, self)
            self.nodes[item.node_id] = item
            self._scene.addItem(item)
        for data in self.report.get("edges", []):
            if not isinstance(data, dict):
                continue
            source, target = self.nodes.get(str(data.get("source"))), self.nodes.get(str(data.get("target")))
            if source is None or target is None or source is target:
                continue
            item = _EdgeItem(copy.deepcopy(data), source, target, self)
            self.edges.append(item)
            self._scene.addItem(item)
        self.relayout()
        self.set_search(self.search)
        self._update_notice()
        self.notice_changed.emit(self._notice)
        self.viewport().update()

    def _update_notice(self):
        if self.hidden_nodes:
            self._notice = tr("画布显示 {visible} 个节点，另 {hidden} 个见设备清单；完整数据保留在 JSON。",
                              visible=len(self.nodes), hidden=self.hidden_nodes)
        elif self.nodes:
            self._notice = tr("拖动设备调整位置 · 拖动画布平移 · 滚轮或双指捏合缩放 · 点击设备查看依据")
        else:
            self._notice = tr("选择网卡后开始扫描，或点击演示查看拓扑效果。")

    def retranslate(self):
        """Keep the report, selection, layout, pan and zoom while changing labels."""
        self.setAccessibleName(tr("网络拓扑画布"))
        self.setAccessibleDescription(tr("双指滑动平移，双指捏合或鼠标滚轮缩放；空白处拖动画布，点击设备查看详情。"))
        for node in self.nodes.values():
            node.retranslate()
        for edge in self.edges:
            edge.retranslate()
        self._update_notice()
        self.set_search(self.search, reveal=False)
        self.viewport().update()

    def set_theme(self, tokens: dict):
        """Apply current theme values to the entire scene without losing positions."""
        self.tokens = {**_DEFAULT_THEME, **{k: str(v) for k, v in tokens.items() if k in _DEFAULT_THEME}}
        self.setBackgroundBrush(QColor(self.tokens["bg"]))
        for edge in self.edges:
            edge.update_style()
        for node in self.nodes.values():
            node.pictogram = renderer(device_icon_name(node.data_record), self.tokens["text"])
            node.update()
        self.viewport().update()

    def set_search(self, query: str, *, reveal: bool = True):
        """Dim unmatched records but preserve the topology and selected item."""
        self.search = str(query or "").casefold().strip()
        matches = set()
        for node_id, item in self.nodes.items():
            data = item.data_record
            haystack = " ".join(_clean(data.get(key)) for key in
                                ("ip", "mac", "label", "hostname", "display_name", "display_type"))
            haystack += " " + _display_name(data)
            matched = not self.search or self.search in haystack.casefold()
            item.setOpacity(1.0 if matched or data.get("kind") == "segment" else 0.24)
            if matched:
                matches.add(node_id)
        for edge in self.edges:
            edge.setOpacity(1.0 if not self.search or edge.source.node_id in matches or
                            edge.target.node_id in matches else 0.18)
        if reveal and self.search and len(matches) == 1:
            # A specific search should also reveal a hit outside the current pan.
            hit = self.nodes[next(iter(matches))]
            if self.transform().m11() < .5:
                self.resetTransform()
                self.scale(.75, .75)
            self.ensureVisible(hit, 40, 40)

    def set_show_traffic(self, enabled: bool):
        """Toggle observed-traffic overlays while keeping configured topology."""
        self.show_traffic = bool(enabled)
        for edge in self.edges:
            edge.update_style()

    def relayout(self):
        """Arrange gateway, local host, logical segments and visible endpoints."""
        if not self.nodes:
            self._scene.setSceneRect(QRectF(0, 0, 900, 520))
            self.fit_graph()
            return
        ordered = list(self.nodes.values())
        gateways = [item for item in ordered if item.data_record.get("kind") == "gateway"]
        locals_ = [item for item in ordered if item.data_record.get("kind") == "local"]
        neighbors = [item for item in ordered if item.data_record.get("kind") == "neighbor"]
        segments = [item for item in ordered if item.data_record.get("kind") == "segment"]
        clients = [item for item in ordered if item.data_record.get("kind") not in
                   ("local", "gateway", "neighbor", "segment")]
        cols = min(5, max(1, len(clients)))
        width = max(700.0, cols * 180.0)

        def rows(items: list[_NodeItem], y: float, columns: int = 5, gap: float = 240) -> float:
            row_height = max((item.card_height for item in items), default=_CARD_H) + 30
            for index, item in enumerate(items):
                row, col = divmod(index, columns)
                in_row = min(columns, len(items) - row * columns)
                item.setPos(width / 2 + (col - (in_row - 1) / 2) * gap - _CARD_W / 2,
                            y + row * row_height)
            return math.ceil(len(items) / columns) * row_height

        header_height = rows(gateways + locals_ + neighbors, 12, gap=280)
        segment_y = max(172.0, header_height + 12)
        segment_height = rows(segments, segment_y, gap=220)
        client_y = segment_y + segment_height if segments else max(172, header_height + 12)
        rows(clients, client_y, cols, 180)
        for edge in self.edges:
            edge.update_path()
        self._refresh_scene_bounds()
        self.fit_graph()

    def _refresh_scene_bounds(self):
        """Use node geometry rather than decorative edge labels to define the canvas."""
        if not self.nodes:
            return
        bounds = QRectF()
        for item in self.nodes.values():
            bounds = bounds.united(item.sceneBoundingRect())
        margin = 104 if any(e.data_record.get("kind") == "observed-traffic" for e in self.edges) else 48
        self._scene.setSceneRect(bounds.adjusted(-margin, -20, margin, 20))
        if self._zoom_has_padding:
            self.setSceneRect(self.sceneRect().united(self._scene.sceneRect()))

    def fit_graph(self):
        """Fit the graph with enough breathing room; large graphs remain zoomable."""
        if self._fitting or self.viewport().width() < 2 or self.viewport().height() < 2:
            return
        self._fitting = True
        try:
            # Zoom anchoring may add view-only pan room. A deliberate fit uses
            # the actual graph bounds again, keeping exports unaffected.
            self._zoom_has_padding = False
            self.setSceneRect(QRectF())
            self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        finally:
            self._fitting = False

    def zoom_in(self):
        """Increase the graph scale without requiring a mouse wheel."""
        self._zoom(1.18)

    def zoom_out(self):
        """Decrease the graph scale without requiring a mouse wheel."""
        self._zoom(1 / 1.18)

    def _zoom(self, factor: float, anchor: QPointF | None = None):
        """Apply one bounded increment around a viewport point, for all inputs."""
        current = self.transform().m11()
        if not math.isfinite(factor) or factor <= 0 or not math.isfinite(current) or current <= 0:
            return
        target = min(5.0, max(0.025, current * factor))
        if target == current:
            return
        point = QPointF(anchor) if anchor is not None else QPointF(self.viewport().rect().center())
        if not math.isfinite(point.x()) or not math.isfinite(point.y()):
            return
        inverse, invertible = self.viewportTransform().inverted()
        if not invertible:
            return
        scene_point = inverse.map(point)
        visible = QRectF(scene_point.x() - point.x() / target,
                         scene_point.y() - point.y() / target,
                         self.viewport().width() / target, self.viewport().height() / target)
        original_anchor = self.transformationAnchor()
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        try:
            self.scale(target / current, target / current)
            # If the graph is smaller than the viewport Qt normally recentres
            # it, pulling it away from the pinch point. View-only padding lets
            # the chosen point remain stable without enlarging scene exports.
            padding = 3.0 / target
            self.setSceneRect(self._scene.sceneRect().united(
                visible.adjusted(-padding, -padding, padding, padding)))
            self._zoom_has_padding = True
            self.centerOn(visible.center())
        finally:
            self.setTransformationAnchor(original_anchor)

    def _gesture_event(self, event) -> bool:
        """Consume each supported native/touch gesture once at its receiver."""
        if event.type() == QEvent.Type.NativeGesture:
            kind = event.gestureType()
            if kind == Qt.NativeGestureType.BeginNativeGesture:
                self._native_gesture_active = True
            elif kind == Qt.NativeGestureType.EndNativeGesture:
                self._native_gesture_active = False
            elif kind == Qt.NativeGestureType.ZoomNativeGesture:
                self._native_gesture_active = True
                # Qt documents value as an incremental delta: +.1 means 1.1x,
                # -.1 means .9x; it is neither a total scale nor wheel ticks.
                point = self.viewport().mapFromGlobal(event.globalPosition())
                self._zoom(1.0 + event.value(), point)
            else:
                return False
            event.accept()
            return True
        if event.type() == QEvent.Type.Gesture:
            pinch = event.gesture(Qt.GestureType.PinchGesture)
            if pinch is None:
                return False
            if pinch.state() in (Qt.GestureState.GestureStarted, Qt.GestureState.GestureUpdated):
                self._pinch_gesture_active = True
            elif pinch.state() in (Qt.GestureState.GestureFinished, Qt.GestureState.GestureCanceled):
                self._pinch_gesture_active = False
            if (self._pinch_fallback and not self._native_gesture_active
                    and pinch.state() != Qt.GestureState.GestureCanceled
                    and pinch.changeFlags() & QPinchGesture.ChangeFlag.ScaleFactorChanged):
                # QPinchGesture.scaleFactor() already represents one update;
                # dividing by lastScaleFactor() would apply the wrong delta.
                point = self.viewport().mapFromGlobal(pinch.centerPoint())
                self._zoom(pinch.scaleFactor(), point)
            event.accept(pinch)
            return True
        return False

    def viewportEvent(self, event):
        """The viewport receives trackpad gestures on macOS and most backends."""
        if self._gesture_event(event):
            return True
        return super().viewportEvent(event)

    def event(self, event):
        """Handle platforms that target the view instead; never redispatch it."""
        if event.type() in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate):
            # A hidden/inactive view may not receive the gesture's end event.
            self._native_gesture_active = False
            self._pinch_gesture_active = False
        if self._gesture_event(event):
            return True
        return super().event(event)

    def wheelEvent(self, event):
        """Pan two-finger scrolling; keep ordinary vertical mouse-wheel zoom."""
        # Some backends also emit scroll events during a recognized pinch.
        # That gesture already owns the transform, so do not apply it twice.
        if self._native_gesture_active or self._pinch_gesture_active:
            event.accept()
            return
        pixels = event.pixelDelta()
        angles = event.angleDelta()
        device = event.pointingDevice()
        smooth_scroll = (not pixels.isNull()
                         or event.phase() != Qt.ScrollPhase.NoScrollPhase
                         or (device is not None and device.type() == QInputDevice.DeviceType.TouchPad))
        horizontal_scroll = pixels.x() != 0 or angles.x() != 0
        # A horizontal component must never fall through to zoom just because
        # the same swipe also contains a small vertical component.
        if horizontal_scroll or smooth_scroll:
            delta = QPointF(pixels) if not pixels.isNull() else QPointF(angles) * (40.0 / 120.0)
            self._pan_pixels(delta)
            event.accept()
            return
        amount = angles.y()
        if amount:
            self._zoom(1.15 if amount > 0 else 1 / 1.15, event.position())
            event.accept()
        else:
            super().wheelEvent(event)

    def _pan_pixels(self, delta: QPointF):
        """Move canvas content by viewport pixels, even when it fits the view."""
        if delta.isNull() or not math.isfinite(delta.x()) or not math.isfinite(delta.y()):
            return
        current = self.transform().m11()
        inverse, invertible = self.viewportTransform().inverted()
        if not invertible or not math.isfinite(current) or current <= 0:
            return
        visible = inverse.mapRect(QRectF(self.viewport().rect()).translated(-delta))
        original_anchor = self.transformationAnchor()
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        try:
            # Extend only the view's navigation area; node positions, the scene
            # bounds used by exports and the graph scale remain unchanged.
            padding = 3.0 / current
            self.setSceneRect(self._scene.sceneRect().united(
                visible.adjusted(-padding, -padding, padding, padding)))
            self._zoom_has_padding = True
            self.centerOn(visible.center())
        finally:
            self.setTransformationAnchor(original_anchor)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(event.position().toPoint())
            if isinstance(item, _NodeItem) and item.data_record.get("kind") != "segment":
                self.select_node(item.node_id)
                self.node_activated.emit(item.node_id)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        """Provide accessible zoom, layout and fit shortcuts."""
        if event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_in()
        elif event.key() == Qt.Key.Key_Minus:
            self.zoom_out()
        elif event.key() == Qt.Key.Key_Home:
            self.relayout()
        elif event.key() == Qt.Key.Key_0:
            self.fit_graph()
        else:
            super().keyPressEvent(event)

    def select_node(self, node_id: str):
        """Select the corresponding record from a table or side-panel action."""
        item = self.nodes.get(str(node_id))
        if item is None:
            return
        if not item.isSelected() or len(self._scene.selectedItems()) != 1:
            self._scene.clearSelection()
            item.setSelected(True)
        item.setFocus(Qt.FocusReason.OtherFocusReason)
        self.ensureVisible(item, 30, 30)

    def _selection_changed(self):
        """Emit a single semantic selection signal for the current device."""
        selection = [item for item in self._scene.selectedItems() if isinstance(item, _NodeItem)]
        selected = selection[0].node_id if selection else ""
        if selected and selected != self._selected:
            self._selected = selected
            self.node_selected.emit(selected)
            self.selection_changed.emit(selected)
        elif not selected:
            self._selected = ""

    def resizeEvent(self, event):
        """Keep a first or empty scene fitted while preserving deliberate user zoom."""
        super().resizeEvent(event)
        if not getattr(self.window(), "_retranslating", False) and (not self.nodes or not self._shown_once):
            self.fit_graph()

    def showEvent(self, event):
        """Fit once after the view has its actual layout dimensions."""
        super().showEvent(event)
        if not self._shown_once:
            self._shown_once = True
            self.fit_graph()

    def drawBackground(self, painter: QPainter, rect: QRectF):
        """Draw an actual topology-canvas dot grid at a consistent scene spacing."""
        painter.fillRect(rect, QColor(self.tokens["bg"]))
        if self.transform().m11() < .15:
            return
        step = 24
        x0, y0 = math.floor(rect.left() / step) * step, math.floor(rect.top() / step) * step
        painter.setPen(QPen(QColor(self.tokens["grid"]), 1.0))
        for y in range(y0, math.ceil(rect.bottom()), step):
            for x in range(x0, math.ceil(rect.right()), step):
                painter.drawPoint(QPointF(x, y))

    def drawForeground(self, painter: QPainter, rect: QRectF):
        """Show an honest empty state and an unmistakable truncated-graph notice."""
        if not self.nodes:
            font = QFont(QApplication.font())
            font.setPixelSize(19)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor(self.tokens["text"]))
            painter.drawText(QRectF(100, 240, 700, 32), Qt.AlignmentFlag.AlignCenter, tr("你的网络，将在这里展开"))
            font.setPixelSize(13)
            font.setWeight(QFont.Weight.Normal)
            painter.setFont(font)
            painter.setPen(QColor(self.tokens["muted"]))
            painter.drawText(QRectF(80, 278, 740, 28), Qt.AlignmentFlag.AlignCenter,
                             tr("选择网卡并开始扫描，或打开演示查看设备图标和连接关系。"))
            instance = renderer("network")
            instance.render(painter, QRectF(410, 140, 80, 80))
        if self.hidden_nodes:
            painter.save()
            painter.resetTransform()
            width = min(self.viewport().width() - 24, 660)
            painter.fillRect(QRectF(12, 12, width, 30), QColor(self.tokens["surface"]))
            painter.setPen(QColor(self.tokens["warning"]))
            font = QFont(QApplication.font()); font.setPixelSize(11)
            painter.setFont(font)
            painter.drawText(QRectF(22, 12, width - 20, 30), Qt.AlignmentFlag.AlignVCenter,
                             tr("仅显示前 {limit} 个节点；另 {hidden} 个见设备清单 / JSON",
                                limit=self.graph_limit, hidden=self.hidden_nodes))
            painter.restore()

    def _export_layout(self, width: float) -> dict:
        """Measure translated headings/footer before assigning export space."""
        font = QFont(QApplication.font())
        font.setPixelSize(23); font.setWeight(QFont.Weight.DemiBold)
        mode = _mode_label(self.report)
        title = tr("JobsNetScoper · 网络逻辑拓扑") + (" · " + mode if mode else "")
        wrap = Qt.TextFlag.TextWordWrap
        def height(text, minimum):
            bounds = QFontMetricsF(font).boundingRect(QRectF(0, 0, width - 48, 10000), wrap, text)
            return max(minimum, math.ceil(bounds.height()) + 4)
        title_height = height(title, 35)
        font.setPixelSize(12); font.setWeight(QFont.Weight.Normal)
        scope = self.report.get("scope", {})
        interface = scope.get("interface")
        if self.report.get("mode") == "demo" and interface:
            interface = tr(interface)
        stamp = self.report.get("generated_at")
        dated = tr("快照日期：" if self.report.get("historical") else "报告时间：") + format_timestamp(stamp) if stamp else ""
        metadata = "   /   ".join(_clean(value) for value in
                                  (interface, scope.get("cidr"), dated) if value)
        metadata_height = height(metadata, 24)
        notice = tr("逻辑网段不是交换机；地址归属、通信与协议通告不等于已验证物理接线。")
        if self.hidden_nodes:
            notice += " " + tr("仅显示前 {count} 个节点；完整数据见设备清单与 JSON。", count=self.graph_limit)
        notice_height = height(notice, 24)
        legend_height = max(24, math.ceil(QFontMetricsF(font).height()) + 4)
        return {"title": title, "title_height": title_height, "metadata": metadata,
                "metadata_height": metadata_height, "notice": notice, "notice_height": notice_height,
                "legend_height": legend_height, "header": 14 + title_height + 5 + metadata_height + 12,
                "footer": legend_height + 8 + notice_height + 16}

    def _export_paint(self, painter: QPainter, target: QRectF):
        """Render the complete graph and a permanent evidence legend for sharing."""
        scene_rect = self._scene.sceneRect()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        painter.fillRect(target, QColor(self.tokens["bg"]))
        font = QFont(QApplication.font())
        font.setPixelSize(23); font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font); painter.setPen(QColor(self.tokens["text"]))
        layout = self._export_layout(target.width())
        text_flags = Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextDontClip
        painter.drawText(QRectF(24, 14, target.width() - 48, layout["title_height"]), text_flags, layout["title"])
        font.setPixelSize(12); font.setWeight(QFont.Weight.Normal)
        painter.setFont(font); painter.setPen(QColor(self.tokens["muted"]))
        painter.drawText(QRectF(24, 19 + layout["title_height"], target.width() - 48, layout["metadata_height"]),
                         text_flags, layout["metadata"])
        content = QRectF(0, layout["header"], target.width(), target.height() - layout["header"] - layout["footer"])
        # Export full records in this scene, independent of search dimming.
        opacity = {node_id: item.opacity() for node_id, item in self.nodes.items()}
        edge_opacity = [edge.opacity() for edge in self.edges]
        for item in self.nodes.values():
            item.setOpacity(1.0)
        for edge in self.edges:
            edge.setOpacity(1.0)
        try:
            self._scene.render(painter, content, scene_rect, Qt.AspectRatioMode.KeepAspectRatio)
        finally:
            for node_id, value in opacity.items():
                self.nodes[node_id].setOpacity(value)
            for edge, value in zip(self.edges, edge_opacity):
                edge.setOpacity(value)
        y = target.height() - layout["footer"] + 8
        samples = [("本机配置", self.tokens["accent"], False), ("网段归属推断", self.tokens["muted"], True),
                   ("通信观察", self.tokens["positive"], False), ("LLDP 通告", self.tokens["warning"], True)]
        x = 24
        for label, color, dashed in samples:
            pen = QPen(QColor(color), 2)
            if dashed:
                pen.setDashPattern([4, 4])
            painter.setPen(pen); painter.drawLine(QPointF(x, y + layout["legend_height"] / 2),
                                                QPointF(x + 24, y + layout["legend_height"] / 2))
            painter.setPen(QColor(self.tokens["muted"]))
            cell_width = (target.width() - 48) / 4
            text = QFontMetricsF(font).elidedText(tr(label), Qt.TextElideMode.ElideRight, cell_width - 40)
            painter.drawText(QRectF(x + 32, y, cell_width - 40, layout["legend_height"]),
                             Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextDontClip, text)
            x += cell_width
        painter.drawText(QRectF(24, y + layout["legend_height"] + 8, target.width() - 48, layout["notice_height"]),
                         text_flags, layout["notice"])

    def export_svg(self, path: Path):
        """Write a self-contained vector graph using the real current scene."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rect = self._scene.sceneRect()
        width = max(760, math.ceil(rect.width()))
        layout = self._export_layout(width)
        height = max(480, math.ceil(rect.height())) + layout["header"] + layout["footer"]
        generator = QSvgGenerator()
        generator.setFileName(str(path))
        generator.setSize(QSize(width, height))
        generator.setViewBox(QRectF(0, 0, width, height))
        generator.setTitle(tr("JobsNetScoper 网络逻辑拓扑") + (" — " + _mode_label(self.report) if _mode_label(self.report) else ""))
        generator.setDescription(tr("设备图标表示显示类型，逻辑关系不代表已验证物理接线。") +
                                 "\ngenerated_at=" + str(self.report.get("generated_at") or ""))
        painter = QPainter(generator)
        if not painter.isActive():
            raise OSError(f"无法创建 SVG：{path}")
        try:
            self._export_paint(painter, QRectF(0, 0, width, height))
        finally:
            painter.end()
        if not path.is_file() or path.stat().st_size == 0:
            raise OSError(f"SVG 导出失败：{path}")

    def export_png(self, path: Path):
        """Write a bounded high-density image of the graph, title and legend."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rect = self._scene.sceneRect()
        width = max(760, math.ceil(rect.width()))
        layout = self._export_layout(width)
        height = max(480, math.ceil(rect.height())) + layout["header"] + layout["footer"]
        scale = min(2.0, 12000 / width, 12000 / height, math.sqrt(32_000_000 / (width * height)))
        image = QImage(math.ceil(width * scale), math.ceil(height * scale), QImage.Format.Format_ARGB32)
        if image.isNull():
            raise OSError("PNG 尺寸超过可用内存；请导出 SVG。")
        image.fill(QColor(self.tokens["bg"]))
        painter = QPainter(image)
        painter.scale(scale, scale)
        try:
            self._export_paint(painter, QRectF(0, 0, width, height))
        finally:
            painter.end()
        if not image.save(str(path), "PNG"):
            raise OSError(f"PNG 导出失败：{path}")
