"""紧凑监控条与详情面板。Created by Jobs."""

from __future__ import annotations

from collections import deque
import math
import sys

from PySide6.QtCore import QAbstractAnimation, QPoint, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QPushButton, QStackedWidget, QStyle, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from .icons import metric_icon, process_icon
from .localization import DEFAULT_LANGUAGE, LANGUAGES, translate
from .metrics import Snapshot, available_interfaces, format_percent, format_rate
from .traffic import ProcessTraffic, TrafficSnapshot


def draw_readout(painter: QPainter, snapshot: Snapshot, width: int, height: int,
                 foreground: QColor) -> None:
    """菜单栏和任务栏共用排版，宽度固定，数值变化时不推动其它图标。"""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setPen(foreground)
    network_width = 104 if height <= 24 else 116
    column = (width - network_width) / 3
    size = 14 if height <= 24 else 17
    icon_top = (height - size) / 2
    groups = (
        ("cpu", "CPU", snapshot.cpu_percent),
        ("gpu", "GPU", snapshot.gpu_percent),
        ("memory", "MEM", snapshot.memory_percent),
    )
    large = QFont("Arial")
    large.setPixelSize(12 if height > 24 else 11)
    large.setBold(True)
    small = QFont("Arial")
    small.setPixelSize(9 if height > 24 else 8)
    top = max(0, (height - 24) / 2)
    for index, (icon, label, value) in enumerate(groups):
        x = index * column
        painter.drawImage(QRectF(x + 5, icon_top, size, size), metric_icon(icon, foreground.rgba()))
        text_left = x + size + 7
        text_width = column - size - 9
        painter.setFont(large)
        painter.drawText(QRectF(text_left, top, text_width, 14), Qt.AlignmentFlag.AlignCenter,
                         format_percent(value))
        painter.setFont(small)
        painter.drawText(QRectF(text_left, top + 13, text_width, 10),
                         Qt.AlignmentFlag.AlignCenter, label)
        separator = QColor(foreground)
        separator.setAlpha(85)
        painter.setPen(separator)
        painter.drawLine(QPoint(round(x + column), 4),
                         QPoint(round(x + column), height - 4))
        painter.setPen(foreground)
    painter.setFont(large)
    painter.drawImage(QRectF(3 * column + 6, icon_top, size, size),
                      metric_icon("network", foreground.rgba()))
    network_x = 3 * column + size + 10
    painter.drawText(QRectF(network_x, top, width - network_x, 13), Qt.AlignmentFlag.AlignVCenter,
                     f"↑ {format_rate(snapshot.upload_bps)}")
    painter.drawText(QRectF(network_x, top + 12, width - network_x, 13), Qt.AlignmentFlag.AlignVCenter,
                     f"↓ {format_rate(snapshot.download_bps)}")


def status_image(snapshot: Snapshot) -> QImage:
    image = QImage(280 * 2, 24 * 2, QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(2)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    draw_readout(painter, snapshot, 280, 24, QColor("black"))
    painter.end()
    return image


class CompactBar(QWidget):
    activated = Signal()
    menu_requested = Signal(QPoint)
    moved = Signal(QPoint)

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        if sys.platform == "darwin":
            # NSPanel 在应用失活时保持可见，避免后台刷新重新显示它而激活应用。
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(322, 36)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("单击查看详情；拖动调整位置；右键打开菜单")
        self.snapshot = Snapshot()
        self._drag_start: QPoint | None = None
        self._origin = QPoint()
        self._dragged = False

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.palette().window())
        draw_readout(painter, self.snapshot, self.width(), self.height(),
                     self.palette().windowText().color())

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.menu_requested.emit(event.globalPosition().toPoint())
        elif event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.globalPosition().toPoint()
            self._origin = self.pos()
            self._dragged = False

    def mouseMoveEvent(self, event) -> None:
        if self._drag_start is not None:
            offset = event.globalPosition().toPoint() - self._drag_start
            if offset.manhattanLength() > 4:
                self._dragged = True
            if self._dragged:
                self.move(self._origin + offset)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_start is not None:
            if self._dragged:
                self.moved.emit(self.pos())
            else:
                self.activated.emit()
            self._drag_start = None


class Sparkline(QWidget):
    def __init__(self, color: str, ceiling: float | None = 100) -> None:
        super().__init__()
        self.values: deque[float | None] = deque(maxlen=60)
        self.color = QColor(color)
        self.ceiling = ceiling
        self.setMinimumHeight(26)

    def append(self, value: float | None) -> None:
        self.values.append(value)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.palette().mid().color()
        color.setAlpha(70)
        painter.setPen(color)
        painter.drawLine(0, self.height() - 2, self.width(), self.height() - 2)
        valid = [value for value in self.values if value is not None]
        if len(valid) < 2:
            return
        ceiling = self.ceiling or max(1024, max(valid) * 1.15)
        path = QPainterPath()
        connected = False
        # 缺测会断开曲线，不把不支持的 GPU 画成 0%。
        for index, value in enumerate(self.values):
            if value is None:
                connected = False
                continue
            x = index * (self.width() - 2) / 59
            y = self.height() - 3 - min(value / ceiling, 1) * (self.height() - 6)
            if connected:
                path.lineTo(x, y)
            else:
                path.moveTo(x, y)
                connected = True
        painter.setPen(QPen(self.color, 1.8))
        painter.drawPath(path)


class MetricCard(QFrame):
    def __init__(self, title: str, color: str) -> None:
        super().__init__()
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 6)
        self.title = QLabel(title)
        self.title.setStyleSheet("font-size: 11px; font-weight: 600;")
        self.value = QLabel("—")
        self.value.setStyleSheet("font-size: 28px; font-weight: 600;")
        self.chart = Sparkline(color)
        layout.addWidget(self.title)
        layout.addWidget(self.value)
        layout.addWidget(self.chart)

    def refresh(self, value: float | None) -> None:
        self.value.setText(format_percent(value))
        self.chart.append(value)


def memory_text(used: int, total: int, language: str = DEFAULT_LANGUAGE) -> str:
    if not total:
        return translate(language, "memory_waiting")
    return f"{used / 1024 ** 3:.1f} / {total / 1024 ** 3:.1f} GiB"


class ProcessTrafficView(QWidget):
    """Keep the list in numeric PID order while refreshing each process row in place."""

    retry_requested = Signal()

    def __init__(self, language: str) -> None:
        super().__init__()
        self.language = language
        self.snapshot = TrafficSnapshot()
        self._rows: dict[str, QTreeWidgetItem] = {}
        self._processes: dict[str, ProcessTraffic] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        heading = QHBoxLayout()
        self.title = QLabel()
        self.title.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.scope = QLabel()
        heading.addWidget(self.title)
        heading.addStretch()
        heading.addWidget(self.scope)
        layout.addLayout(heading)
        self.pages = QStackedWidget()
        self.pages.setMinimumHeight(145)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setIconSize(QSize(20, 20))
        self.tree.setIndentation(17)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tree.setExpandsOnDoubleClick(True)
        self.tree.setStyleSheet("QTreeView::item { min-height: 25px; }")
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            self.tree.header().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemExpanded.connect(self._populate_details)
        self.pages.addWidget(self.tree)
        self.empty = QFrame()
        self.empty.setFrameShape(QFrame.Shape.StyledPanel)
        empty_layout = QVBoxLayout(self.empty)
        empty_layout.addStretch()
        self.message = QLabel()
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setWordWrap(True)
        self.empty_retry = QPushButton()
        self.empty_retry.clicked.connect(self.retry_requested)
        empty_layout.addWidget(self.message)
        empty_layout.addWidget(self.empty_retry, alignment=Qt.AlignmentFlag.AlignHCenter)
        empty_layout.addStretch()
        self.pages.addWidget(self.empty)
        layout.addWidget(self.pages, stretch=1)
        self.set_language(language)

    def set_language(self, language: str) -> None:
        self.language = language
        self.title.setText(self._tr("traffic"))
        self.scope.setText(self._tr("traffic_scope"))
        self.scope.setToolTip(self._tr("traffic_help"))
        self.tree.setAccessibleName(self._tr("traffic"))
        self.tree.setAccessibleDescription(self._tr("traffic_help"))
        self.tree.setHeaderLabels([self._tr("process"), self._tr("upload"), self._tr("download")])
        for column in (1, 2):
            self.tree.headerItem().setTextAlignment(column, Qt.AlignmentFlag.AlignRight)
        self.empty_retry.setText(self._tr("retry"))
        self.refresh(self.snapshot)

    def _tr(self, key: str, **values) -> str:
        return translate(self.language, key, **values)

    @staticmethod
    def _set_rates(item: QTreeWidgetItem, upload: float | None, download: float | None) -> None:
        for column, rate in enumerate((upload, download), start=1):
            item.setText(column, format_rate(rate))
            item.setTextAlignment(column, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def _populate_details(self, row: QTreeWidgetItem) -> None:
        identity = row.data(0, Qt.ItemDataRole.UserRole)
        process = self._processes.get(identity)
        if process is None:
            return
        details = {}
        if not any(detail.kind == "thread" for detail in process.details):
            details[("note", "threads")] = (self._tr("traffic_threads_unavailable"), None, None)
        if not process.details:
            details[("note", "connections")] = (self._tr("no_connections"), None, None)
        for detail in process.details:
            details[(detail.kind, detail.key)] = (detail.label, detail.upload_bps, detail.download_bps)
        existing = {tuple(row.child(index).data(0, Qt.ItemDataRole.UserRole)): row.child(index)
                    for index in range(row.childCount())}
        for key, child in existing.items():
            if key not in details:
                row.removeChild(child)
        for key, (label, upload, download) in details.items():
            child = existing.get(key)
            if child is None:
                child = QTreeWidgetItem(row)
                child.setData(0, Qt.ItemDataRole.UserRole, list(key))
            child.setText(0, label)
            child.setToolTip(0, label)
            if key[0] == "note":
                self.tree.setFirstColumnSpanned(
                    row.indexOfChild(child), self.tree.indexFromItem(row), True
                )
            else:
                self._set_rates(child, upload, download)

    def refresh(self, snapshot: TrafficSnapshot) -> None:
        self.snapshot = snapshot
        self._processes = {process.identity: process for process in snapshot.processes}
        ordered = sorted(self._processes.values(), key=lambda process: (process.pid, process.identity))
        self.tree.setUpdatesEnabled(False)
        try:
            for identity in self._rows.keys() - self._processes.keys():
                self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(self._rows.pop(identity)))
            for index, process in enumerate(ordered):
                row = self._rows.get(process.identity)
                if row is None:
                    row = QTreeWidgetItem()
                    row.setData(0, Qt.ItemDataRole.UserRole, process.identity)
                    row.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
                    # Insert newcomers without moving existing items or resetting their selection.
                    self.tree.insertTopLevelItem(index, row)
                    self._rows[process.identity] = row
                self._update_process(row, process)
                if row.isExpanded():
                    self._populate_details(row)
        finally:
            self.tree.setUpdatesEnabled(True)
        if snapshot.status == "ready" and snapshot.processes:
            self.pages.setCurrentWidget(self.tree)
            return
        key = {
            "ready": "traffic_empty", "warming_up": "traffic_waiting",
            "permission_required": "traffic_permission", "failed": "traffic_failed",
        }.get(snapshot.status, "traffic_unavailable")
        self.message.setText(self._tr(key))
        self.empty_retry.setVisible(snapshot.status != "warming_up")
        self.pages.setCurrentWidget(self.empty)

    def _update_process(self, row: QTreeWidgetItem, process: ProcessTraffic) -> None:
        pid = self._tr("pid", pid=process.pid)
        path_role = Qt.ItemDataRole.UserRole + 1
        if row.data(0, path_role) != process.executable:
            row.setData(0, path_role, process.executable)
            row.setIcon(0, process_icon(process.executable))
        row.setText(0, f"{process.name}  ·  {pid}" if process.name else pid)
        row.setToolTip(0, "\n".join(part for part in (process.name, pid, process.executable) if part))
        self._set_rates(row, process.upload_bps, process.download_bps)


class LiveDot(QWidget):
    """在可见的采集面板内，用独立小区域绘制平缓呼吸。"""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(18, 18)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._live = False
        self._pulse = QVariantAnimation(self)
        self._pulse.setDuration(2600)
        self._pulse.setStartValue(0.0)
        self._pulse.setEndValue(1.0)
        self._pulse.setLoopCount(-1)
        self._pulse.valueChanged.connect(lambda: self.update())

    def set_live(self, live: bool) -> None:
        self._live = live
        self._sync_animation()

    def _sync_animation(self) -> None:
        if self.isVisible() and self._live and self.style().styleHint(
            QStyle.StyleHint.SH_Widget_Animation_Duration, None, self
        ):
            if self._pulse.state() != QAbstractAnimation.State.Running:
                self._pulse.start()
        else:
            self._pulse.stop()
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_animation()

    def hideEvent(self, event) -> None:
        self._pulse.stop()
        super().hideEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        color = self.palette().windowText().color()
        if self._live:
            dark = self.palette().window().color().lightness() < 128
            color = QColor("#50d3a1" if dark else "#087d61")
        phase = 0.0
        if self._pulse.state() == QAbstractAnimation.State.Running:
            phase = (1.0 - math.cos(math.tau * self._pulse.currentValue())) / 2.0
            halo = QColor(color)
            halo.setAlphaF(0.2 * phase)
            painter.setBrush(halo)
            painter.drawEllipse(QRectF(3 - phase, 3 - phase, 12 + phase * 2, 12 + phase * 2))
        color.setAlphaF(0.6 + phase * 0.4 if self._live else 0.55)
        size = 8 + phase
        painter.setBrush(color)
        painter.drawEllipse(QRectF((18 - size) / 2, (18 - size) / 2, size, size))


class MonitorPanel(QDialog):
    theme_changed = Signal(str)
    language_changed = Signal(str)
    traffic_visibility_changed = Signal(bool)
    interval_changed = Signal(float)
    interface_changed = Signal(str)
    bar_changed = Signal(bool)
    reset_requested = Signal()
    retry_requested = Signal()
    quit_requested = Signal()

    def __init__(self, theme: str, interval: float, interface: str,
                 bar_enabled: bool, windows: bool, language: str = DEFAULT_LANGUAGE) -> None:
        super().__init__()
        self.language = language
        self.windows = windows
        self.tray_unavailable = False
        self._snapshot: Snapshot | None = None
        self.setWindowTitle("Jobs System Monitor")
        self.resize(640, 735)
        self.setMinimumWidth(520)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 14)
        root.setSpacing(8)
        title_row = QHBoxLayout()
        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setStyleSheet("font-size: 23px; font-weight: 700;")
        title_row.addWidget(self.title, stretch=1)
        self.theme = QComboBox()
        for value in ("system", "light", "dark"):
            self.theme.addItem("", value)
        self.theme.setCurrentIndex(max(0, self.theme.findData(theme)))
        self.language_switch = QComboBox()
        for value, autonym in LANGUAGES.items():
            self.language_switch.addItem(autonym, value)
        self.language_switch.setCurrentIndex(max(0, self.language_switch.findData(language)))
        self.theme_label = QLabel()
        self.theme_label.setBuddy(self.theme)
        self.language_label = QLabel()
        self.language_label.setBuddy(self.language_switch)
        for label, combo in ((self.theme_label, self.theme), (self.language_label, self.language_switch)):
            control = QHBoxLayout()
            control.setSpacing(7)
            control.addWidget(label)
            control.addWidget(combo)
            title_row.addLayout(control)
        root.addLayout(title_row)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.state_label = QLabel()
        self.live_dot = LiveDot()
        status = QHBoxLayout()
        status.setSpacing(2)
        status.addWidget(self.live_dot)
        status.addWidget(self.state_label)
        summary_row = QHBoxLayout()
        summary_row.addWidget(self.summary)
        summary_row.addStretch()
        summary_row.addLayout(status)
        root.addLayout(summary_row)

        cards = QHBoxLayout()
        self.cpu = MetricCard("CPU", "#5396e8")
        self.gpu = MetricCard("GPU", "#bd82eb")
        self.memory = MetricCard("MEM", "#39b5a0")
        for card in (self.cpu, self.gpu, self.memory):
            cards.addWidget(card)
        root.addLayout(cards)
        self.hardware = QLabel()
        self.hardware.setWordWrap(True)
        self.hardware.setTextFormat(Qt.TextFormat.PlainText)
        root.addWidget(self.hardware)

        network = QFrame()
        network.setFrameShape(QFrame.Shape.StyledPanel)
        network_layout = QGridLayout(network)
        network_layout.setContentsMargins(14, 8, 14, 6)
        self.upload_label = QLabel()
        self.download_label = QLabel()
        network_layout.addWidget(self.upload_label, 0, 0)
        network_layout.addWidget(self.download_label, 0, 1)
        self.upload = QLabel("—")
        self.download = QLabel("—")
        for label in (self.upload, self.download):
            label.setStyleSheet("font-size: 24px; font-weight: 600;")
        network_layout.addWidget(self.upload, 1, 0)
        network_layout.addWidget(self.download, 1, 1)
        self.up_chart = Sparkline("#d39a3f", None)
        self.down_chart = Sparkline("#5396e8", None)
        network_layout.addWidget(self.up_chart, 2, 0)
        network_layout.addWidget(self.down_chart, 2, 1)
        root.addWidget(network)
        self.network_hint = QLabel()
        self.network_hint.setWordWrap(True)
        self.network_hint.setTextFormat(Qt.TextFormat.PlainText)
        root.addWidget(self.network_hint)

        self.traffic = ProcessTrafficView(language)
        self.traffic.retry_requested.connect(self.retry_requested)
        root.addWidget(self.traffic, stretch=1)

        settings = QGridLayout()
        settings.setHorizontalSpacing(12)
        self.interval = QComboBox()
        for value in (0.5, 1.0, 2.0, 5.0):
            self.interval.addItem("", value)
        self.interval.setCurrentIndex(max(0, self.interval.findData(interval)))
        self.interface = QComboBox()
        self.interface.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.interface.setMinimumContentsLength(14)
        self._selected_interface = interface
        self._network_name: str | None = None
        self.refresh_interfaces()
        self.reload_interfaces = QPushButton()
        self.interval_label = QLabel()
        self.interval_label.setBuddy(self.interval)
        self.interface_label = QLabel()
        self.interface_label.setBuddy(self.interface)
        settings.setColumnStretch(1, 1)
        settings.addWidget(self.interval_label, 0, 2)
        settings.addWidget(self.interval, 0, 3)
        settings.addWidget(self.interface_label, 0, 0)
        interface_row = QHBoxLayout()
        interface_row.setSpacing(6)
        interface_row.addWidget(self.interface, stretch=1)
        interface_row.addWidget(self.reload_interfaces)
        settings.addLayout(interface_row, 0, 1)
        root.addLayout(settings)
        self.bar_toggle = QCheckBox()
        self.bar_toggle.setChecked(bar_enabled)
        bar_row = QHBoxLayout()
        bar_row.addWidget(self.bar_toggle)
        bar_row.addStretch()
        self.reset = QPushButton()
        bar_row.addWidget(self.reset)
        root.addLayout(bar_row)
        self.note = QLabel()
        self.note.setWordWrap(True)
        root.addWidget(self.note)
        self.error = QLabel("")
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.hide()
        root.addWidget(self.error)
        footer = QHBoxLayout()
        self.retry = QPushButton()
        self.hide_button = QPushButton()
        self.quit_button = QPushButton()
        footer.addWidget(self.retry)
        footer.addStretch()
        footer.addWidget(self.hide_button)
        footer.addWidget(self.quit_button)
        root.addLayout(footer)

        self.theme.currentIndexChanged.connect(
            lambda: self.theme_changed.emit(self.theme.currentData()))
        self.language_switch.currentIndexChanged.connect(
            lambda: self.language_changed.emit(self.language_switch.currentData()))
        self.interval.currentIndexChanged.connect(
            lambda: self.interval_changed.emit(self.interval.currentData()))
        self.interface.currentIndexChanged.connect(self._select_interface)
        self.reload_interfaces.clicked.connect(self.refresh_interfaces)
        self.bar_toggle.toggled.connect(self.bar_changed)
        self.reset.clicked.connect(self.reset_requested)
        self.retry.clicked.connect(self.retry_requested)
        self.hide_button.clicked.connect(self.hide)
        self.quit_button.clicked.connect(self.quit_requested)
        self.set_language(language)

    def _tr(self, key: str, **values) -> str:
        return translate(self.language, key, **values)

    def set_language(self, language: str) -> None:
        """Retranslate the open panel without changing settings, selection or history."""
        self.language = language
        self.language_switch.blockSignals(True)
        self.language_switch.setCurrentIndex(self.language_switch.findData(language))
        self.language_switch.blockSignals(False)
        for widget, key in (
            (self.title, "title"), (self.summary, "summary"),
            (self.theme_label, "theme"), (self.language_label, "language"),
            (self.interface_label, "network_interface"), (self.interval_label, "interval"),
            (self.reload_interfaces, "refresh_interfaces"), (self.reset, "reset_position"),
            (self.bar_toggle, "taskbar_toggle" if self.windows else "floating_toggle"),
            (self.retry, "retry"), (self.hide_button, "hide_panel"), (self.quit_button, "quit"),
        ):
            widget.setText(self._tr(key))
        self.theme.setAccessibleName(self._tr("theme"))
        self.language_switch.setAccessibleName(self._tr("language"))
        for index in range(self.theme.count()):
            self.theme.setItemText(index, self._tr(self.theme.itemData(index)))
        for index in range(self.interval.count()):
            self.interval.setItemText(index, self._tr("seconds", value=f"{self.interval.itemData(index):g}"))
        self.interface.setItemText(0, self._tr("auto_interface"))
        self.memory.title.setText(self._tr("memory"))
        self.upload_label.setText(f"↑ {self._tr('upload')}")
        self.download_label.setText(f"↓ {self._tr('download')}")
        self.note.setText(self._tr("no_tray" if self.tray_unavailable else
                                   "windows_note" if self.windows else "mac_note"))
        self.traffic.set_language(language)
        self._refresh_labels()

    def _select_interface(self) -> None:
        self._selected_interface = self.interface.currentData() or ""
        self.interface_changed.emit(self._selected_interface)

    def refresh_interfaces(self) -> None:
        self.interface.blockSignals(True)
        self.interface.clear()
        self.interface.addItem(self._tr("auto_interface"), "")
        try:
            names = available_interfaces()
        except Exception:
            names = []
        if self._selected_interface and self._selected_interface not in names:
            names.append(self._selected_interface)
        for name in names:
            self.interface.addItem(name, name)
        self.interface.setCurrentIndex(max(0, self.interface.findData(self._selected_interface)))
        self.interface.blockSignals(False)

    def refresh(self, snapshot: Snapshot) -> None:
        self._snapshot = snapshot
        self.cpu.refresh(snapshot.cpu_percent)
        self.gpu.refresh(snapshot.gpu_percent)
        self.memory.refresh(snapshot.memory_percent)
        self.upload.setText(format_rate(snapshot.upload_bps))
        self.download.setText(format_rate(snapshot.download_bps))
        if snapshot.network_name != self._network_name:
            self.up_chart.values.clear()
            self.down_chart.values.clear()
            self._network_name = snapshot.network_name
        self.up_chart.append(snapshot.upload_bps)
        self.down_chart.append(snapshot.download_bps)
        self._refresh_labels()

    def _refresh_labels(self) -> None:
        snapshot = self._snapshot
        if snapshot is None:
            self.state_label.setText(self._tr("collector_connecting"))
            self.live_dot.set_live(False)
            self.hardware.setText(self._tr("reading_hardware"))
            self.network_hint.setText(self._tr("network_waiting"))
            return
        gpu_detail = (self._tr(snapshot.gpu_detail_key, error=snapshot.gpu_error)
                      if snapshot.gpu_detail_key else snapshot.gpu_detail)
        network_name = {"自动": self._tr("auto"), "无活动网卡": self._tr("no_active_interfaces")}
        self.hardware.setText(
            f"{self._tr('memory')} {memory_text(snapshot.memory_used, snapshot.memory_total, self.language)}\n"
            f"{snapshot.gpu_name or 'GPU'} · {gpu_detail}"
        )
        name = network_name.get(snapshot.network_name, snapshot.network_name) or self._tr("no_interfaces")
        self.network_hint.setText(self._tr("network_hint", name=name))
        self.state_label.setText(self._tr("collection_error" if snapshot.error else "live"))
        self.live_dot.set_live(not snapshot.error)
        errors = [f"{self._tr(key)} · {detail}" for key, detail in snapshot.error_details]
        self.error.setText("\n".join(errors) if errors else snapshot.error)
        self.error.setVisible(bool(snapshot.error))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.traffic_visibility_changed.emit(True)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.traffic_visibility_changed.emit(False)

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()
