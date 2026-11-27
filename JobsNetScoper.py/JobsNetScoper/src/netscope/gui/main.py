"""JobsNetScoper desktop workspace: functions, graphical topology and terminal."""

from __future__ import annotations

import ipaddress
import copy
import json
import logging
from logging.handlers import RotatingFileHandler
from math import ceil
from pathlib import Path

from PySide6.QtCore import QByteArray, QDir, QEvent, QLocale, QObject, QRect, QRectF, QSize, QSortFilterProxyModel, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QFontDatabase, QFontMetrics, QIcon, QKeySequence, QPainter, QPalette, QTextLayout, QTextOption
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter,
    QStyle, QStyleOptionButton, QStyleOptionToolButton,
    QTabWidget, QTableView, QToolButton, QVBoxLayout, QWidget,
)

from .. import __version__
from ..cli import parse_ports
from ..identification import advertised_device_model
from ..topology import eligible_interfaces
from .access_topology import AccessTopology
from .access_view import AccessTopologyView
from .graph import TopologyView
from .brand_logo import NetworkMark
from .connections import ConnectionDialog, system_version_label
from .dropdown import AnchoredComboBox, AnimatedHeaderCombo
from .icons import device_icon_name, icon, pixmap
from .language_flags import language_icon
from .i18n import (apply_language_font, current_language, format_number, format_timestamp, language_options,
                   localized_device_name, normalize_language, set_language as set_ui_language,
                   tr, translate_text)
from .log_panel import LogPanel
from .preferences import (DEVICE_TYPE_LABELS, DEVICE_TYPES, Preferences,
                          address_name_key, annotate_report, annotation_key, session_annotation_key, set_address_name)
from .tables import RecordsModel, status_label
from .theme import ThemeManager
from .tooltips import install_tooltips
from .worker import JobThread


_ITEM_SOURCE_ROLE = int(Qt.ItemDataRole.UserRole) + 41


def _bind(widget, setter: str, source, *arguments):
    """Retain app-owned text independently of its current on-screen language.

    A callable renders a dynamic message from its original data. Network names,
    user edits and raw evidence are never inferred from the displayed text.
    """
    bindings = getattr(widget, "_translation_bindings", None)
    if bindings is None:
        bindings = widget._translation_bindings = {}
    bindings[(setter, arguments)] = source
    getattr(widget, setter)(*arguments, source() if callable(source) else translate_text(source))


def _add_item(combo: QComboBox, source: str, value=None):
    """Translate a known UI choice while keeping its machine value unchanged."""
    combo.addItem(tr(source), value)
    combo.setItemData(combo.count() - 1, source, _ITEM_SOURCE_ROLE)
    combo.setItemData(combo.count() - 1, tr(source), Qt.ItemDataRole.ToolTipRole)


def _retranslate_widget(widget):
    """Refresh registered text without reconstructing controls or their models."""
    for (setter, arguments), source in getattr(widget, "_translation_bindings", {}).items():
        getattr(widget, setter)(*arguments, source() if callable(source) else translate_text(source))
    if isinstance(widget, QComboBox):
        blocked = widget.blockSignals(True)
        try:
            for index in range(widget.count()):
                source = widget.itemData(index, _ITEM_SOURCE_ROLE)
                if source is not None:
                    widget.setItemText(index, tr(source))
                    widget.setItemData(index, tr(source), Qt.ItemDataRole.ToolTipRole)
        finally:
            widget.blockSignals(blocked)


def _input_heights(container):
    """Fit real script metrics even when Qt retains a previous locale's hint."""
    app_height = QFontMetrics(QApplication.font()).height() if current_language() == "bo" else 0
    for widget in container.findChildren(QWidget):
        if not isinstance(widget, (QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox)):
            continue
        if isinstance(widget, QLineEdit) and isinstance(widget.parentWidget(), (QSpinBox, QDoubleSpinBox, QComboBox)):
            continue
        widget.setMinimumHeight(max(36, widget.fontMetrics().height() + 16, app_height + 16))


def label(text: str, name="", *, wrap=False) -> QLabel:
    """Keep all displayed network or imported text in Qt plain-text mode."""
    widget = QLabel()
    _bind(widget, "setText", text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    if wrap:
        # Native word-wrap minimums can treat Tibetan syllable runs as one
        # unbreakable word. Let the assigned viewport width govern wrapping.
        widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    if name:
        widget.setObjectName(name)
    return widget


def field_label(text: str, field: QWidget) -> QLabel:
    """Associate translated form labels and screen-reader names with inputs."""
    widget = label(text, wrap=True)
    widget.setBuddy(field)
    _bind(field, "setAccessibleName", text)
    return widget


class _TranslatedDialog:
    """Reapply explicit button labels after Qt handles its LanguageChange event."""

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.LanguageChange:
            QTimer.singleShot(0, self.retranslate)

    def retranslate(self):
        for widget in (self, *self.findChildren(QObject)):
            _retranslate_widget(widget)


class _FileDialog(_TranslatedDialog, QFileDialog):
    """Keep application-specific file chooser labels after a locale refresh."""


class _MessageDialog(_TranslatedDialog, QMessageBox):
    """Keep explicit translated confirmation buttons in every Qt locale."""


class CaptureRepairDialog(_TranslatedDialog, QDialog):
    """Explain denial and offer temporary access through macOS authorization."""

    def __init__(self, detail: str, parent=None):
        super().__init__(parent)
        _bind(self, "setWindowTitle", "修复抓包权限")
        self.setMinimumWidth(500)
        body = QVBoxLayout(self)
        body.setContentsMargins(20, 20, 20, 20)
        body.setSpacing(14)
        body.addWidget(label(detail, wrap=True))
        scope = "为当前登录账户开放已有 BPF 抓包设备的读写权限；本账户的其他程序也将获得访问权限。\n\n不会安装后台服务；重启或设备重建后可能失效。由 macOS 请求管理员授权。"
        body.addWidget(label(scope, "muted", wrap=True))
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton()
        _bind(cancel, "setText", "取消")
        cancel.setDefault(True)
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        repair = QPushButton()
        _bind(repair, "setText", "修复抓包权限")
        repair.setObjectName("primary")
        repair.setAutoDefault(False)
        repair.clicked.connect(self.accept)
        actions.addWidget(repair)
        body.addLayout(actions)
        cancel.setFocus()


class CaptureContextDialog(_TranslatedDialog, QDialog):
    """Collect the historical network context for an imported capture file."""

    def __init__(self, interface: dict | None, parent=None):
        super().__init__(parent)
        _bind(self, "setWindowTitle", "抓包文件的网络环境")
        self.setMinimumWidth(440)
        interface = interface or {}
        body = QVBoxLayout(self)
        body.addWidget(label("填写抓包时的网络信息，用于识别局域网中的发送者。", "muted", wrap=True))
        form = QFormLayout()
        self.local_ip = QLineEdit(interface.get("ipv4", ""))
        network = ""
        if interface.get("ipv4"):
            network = str(ipaddress.IPv4Network(f"{interface['ipv4']}/{interface['prefixlen']}", strict=False))
        self.cidr = QLineEdit(network)
        self.gateway = QLineEdit(interface.get("gateway") or "")
        _bind(self.local_ip, "setPlaceholderText", "例如 192.168.1.23")
        _bind(self.cidr, "setPlaceholderText", "例如 192.168.1.0/24")
        _bind(self.gateway, "setPlaceholderText", "可选")
        form.addRow(field_label("抓包时本机 IPv4", self.local_ip), self.local_ip)
        form.addRow(field_label("抓包时网段", self.cidr), self.cidr)
        form.addRow(field_label("网关", self.gateway), self.gateway)
        body.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        _bind(buttons.button(QDialogButtonBox.StandardButton.Ok), "setText", "开始分析")
        _bind(buttons.button(QDialogButtonBox.StandardButton.Cancel), "setText", "取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        body.addWidget(buttons)
        _input_heights(self)


class _WrappingButtonText:
    """Let native buttons accommodate long translations in narrow sidebars."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def setText(self, text):
        self._unwrapped_text = str(text)
        self._wrap_text()

    def _wrap_text(self):
        text = getattr(self, "_unwrapped_text", None)
        if text is None:
            return
        tool_button = isinstance(self, QToolButton)
        style_option = QStyleOptionToolButton() if tool_button else QStyleOptionButton()
        self.initStyleOption(style_option)
        if self.property("dataTool"):
            style = self.style()
            available = style.subElementRect(QStyle.SubElement.SE_PushButtonContents, style_option, self).width()
            if not self.icon().isNull():
                available -= self.iconSize().width() + 6
            if self.menu() is not None:
                available -= style.pixelMetric(QStyle.PixelMetric.PM_MenuButtonIndicator, style_option, self)
        else:
            available = self.width() - (46 if not self.icon().isNull() else 30)
        available = max(32, available)
        layout = QTextLayout(text, self.font())
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        lines = []
        text_height = 0.0
        layout.beginLayout()
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(available)
            lines.append(text[line.textStart():line.textStart() + line.textLength()].strip())
            text_height += line.height()
        layout.endLayout()
        wrapped = "\n".join(lines)
        if super().text() != wrapped:
            super().setText(wrapped)
        # Wrapping happens during resize, after the parent layout may have
        # cached the old single-line hint. Reserve the measured text height
        # explicitly, including this style's actual padding and borders.
        self.initStyleOption(style_option)
        contents_type = QStyle.ContentsType.CT_ToolButton if tool_button else QStyle.ContentsType.CT_PushButton
        # Native text painting can round a glyph's ink bounds one pixel above
        # QTextLayout's line height. Keep a small reserve at both baselines.
        height = self.style().sizeFromContents(contents_type, style_option, QSize(0, ceil(text_height) + 2), self).height()
        if self.minimumHeight() != height:
            self.setMinimumHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._wrap_text()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._wrap_text()

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        size.setWidth(0)
        return size


class _ActionButton(_WrappingButtonText, QPushButton):
    """A regular keyboard-accessible QPushButton with wrapping text."""


class _SettingsButton(_WrappingButtonText, QToolButton):
    """A regular expandable tool button that also accommodates long labels."""


class _BannerLabel(QLabel):
    """Keep full notices accessible while compact windows reserve room for the map."""

    def __init__(self):
        super().__init__()
        self._full_text = ""
        self._compact_notice = False
        self.setObjectName("banner")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def text(self):
        return self._full_text

    def setText(self, text):
        self._full_text = str(text)
        self.setAccessibleName(self._full_text)
        self._refresh_text()

    def set_compact(self, compact):
        self._compact_notice = bool(compact)
        self.setWordWrap(not compact)
        self._refresh_text()

    def _refresh_text(self):
        if not hasattr(self, "_full_text"):
            return
        shown = self._full_text
        if self._compact_notice:
            shown = self.fontMetrics().elidedText(shown.replace("\n", " · "), Qt.TextElideMode.ElideRight,
                                                  max(32, self.width() - 24))
        if super().text() != shown:
            super().setText(shown)
        self.setToolTip(self._full_text if self._compact_notice else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh_text()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._refresh_text()


class _HeaderStatus(QFrame):
    """A single-line result status with a tooltip for the full caption."""

    ICON_SIZE = 22
    ICON_GAP = 7
    SIDE_PADDING = 12

    def __init__(self):
        super().__init__()
        self.setObjectName("modeBadge")
        self._text = ""
        self._icon = QIcon()
        self.setProperty("iconName", "radar")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def text(self):
        return self._text

    def setText(self, text):
        self._text = str(text)
        self.setAccessibleName(self._text)
        self.setToolTip(self._text)
        self.update()

    def setIcon(self, value):
        self._icon = value
        self.update()

    def icon(self):
        return self._icon

    def caption_width(self):
        return self.fontMetrics().horizontalAdvance(self._text) + self.ICON_SIZE + self.ICON_GAP + 2 * self.SIDE_PADDING

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        leading = self.ICON_SIZE + self.ICON_GAP
        area = self.rect().adjusted(self.SIDE_PADDING, 0, -self.SIDE_PADDING, 0)
        text = self.fontMetrics().elidedText(self._text, Qt.TextElideMode.ElideRight, area.width() - leading)
        x = max(area.x(), (self.width() - self.fontMetrics().horizontalAdvance(text) - leading) // 2)
        self._icon.paint(painter, QRect(x, (self.height() - self.ICON_SIZE) // 2,
                                       self.ICON_SIZE, self.ICON_SIZE))
        area.setLeft(x + leading)
        painter.drawText(area, Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine, text)


class MainWindow(QMainWindow):
    """A single desktop window with asynchronous operations and a bottom terminal."""

    task_finished = Signal(str, bool)
    report_changed = Signal(dict)
    language_changed = Signal(str)

    def __init__(self, preferences: Preferences | None = None, *, auto_refresh=True):
        super().__init__()
        self.setObjectName("JobsNetScoperWindow")
        self.resize(1500, 980)
        self.setMinimumSize(1120, 760)
        self.preferences = preferences or Preferences()
        self.access_topology = AccessTopology(self.preferences)
        self.language_choice = normalize_language(self.preferences.get("language", "system"))
        set_ui_language(self.language_choice)
        self._retranslating = False
        self.theme = ThemeManager(QApplication.instance(), self.preferences)
        apply_language_font(QApplication.instance(), current_language())
        self.setLocale(QLocale(current_language()))
        self.setWindowTitle("JobsNetScoper")
        self.setAccessibleName("JobsNetScoper")
        self.snapshot = {}
        self.report = None
        self.raw_report = None
        self.paths = {}
        self.selected_id = None
        self.job = None
        self.busy = False
        self._close_after_job = False
        self._last_success = True
        self._job_kind = ""
        self._real_state = None
        self._job_has_preview = False
        self._capture_repair_offer = None
        self._interface_hint = self.preferences.get("last_interface", "")
        self.overrides = self.preferences.get("overrides", {})
        if not isinstance(self.overrides, dict):
            self.overrides = {}
        self._buttons = []
        self._busy_widgets = []
        self._init_logging()
        self._build_ui()
        self._build_menu()
        self.tooltip_manager = install_tooltips(self)
        _input_heights(self)
        self._size_mode_badge()
        self.theme.changed.connect(self._apply_theme)
        self._apply_theme(self.theme.tokens)
        self._restore_layout()
        self.setWindowIcon(icon("network", self.theme.tokens["accent"], 48))
        self._log("INFO", f"JobsNetScoper {__version__} 已启动。选择网卡后开始扫描，或点击“演示拓扑”查看界面。")
        self._log("INFO", "运行终端只读；滚动向上会暂停跟随，勾选“跟随最新”可回到底部。")
        if auto_refresh:
            QTimer.singleShot(0, lambda: self.start_job({"kind": "interfaces"}))
        else:
            _add_item(self.interface_combo, "尚未读取网络", None)
            _bind(self.interface_info, "setText", "演示不读取本机网络；点击刷新可加载真实网卡。")

    def _init_logging(self):
        """Write persistent rotating logs outside the read-only application bundle."""
        self.session_logger = logging.getLogger(f"jobsnetscope.gui.{id(self)}")
        self.session_logger.setLevel(logging.INFO)
        self.session_logger.propagate = False
        self.log_path = self.preferences.path.parent / "logs" / "JobsNetScoper.log"
        self._logging_error = None
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(self.log_path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            self.session_logger.addHandler(handler)
        except OSError as exc:
            self._logging_error = str(exc)

    def _button(self, text, name, callback=None, *, primary=False, tip=None):
        """Create a labelled action with a real icon, tooltip and focus target."""
        button = _ActionButton()
        _bind(button, "setText", text)
        button.setProperty("iconName", name)
        _bind(button, "setAccessibleName", tip or text)
        _bind(button, "setToolTip", tip or text)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        if callback:
            button.clicked.connect(callback)
        if primary:
            button.setObjectName("primary")
        self._buttons.append(button)
        return button

    def _build_ui(self):
        """Compose control pane, resizable canvas/details, and a full-width log terminal."""
        body = QWidget()
        body.setObjectName("appBody")
        root = QVBoxLayout(body)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        header = self.header = QFrame()
        header.setObjectName("header")
        header_box = QHBoxLayout(header)
        header_box.setContentsMargins(22, 13, 20, 13)
        self.brand_block = QWidget()
        brand_box = QHBoxLayout(self.brand_block)
        brand_box.setContentsMargins(0, 0, 0, 0)
        brand_box.setSpacing(14)
        self.brand_icon = NetworkMark()
        self.brand_icon.set_motion_enabled(self.preferences.get("logo_animation", True))
        brand_box.addWidget(self.brand_icon)
        branding = QVBoxLayout()
        branding.setSpacing(1)
        self.brand_title = label("JobsNetScoper", "brandTitle")
        self.brand_title.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont))
        branding.addWidget(self.brand_title)
        self.brand_subtitle = label("网络拓扑与设备发现", "brandSub", wrap=True)
        self.brand_subtitle.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        branding.addWidget(self.brand_subtitle)
        brand_box.addLayout(branding)
        header_box.addWidget(self.brand_block)
        header_box.addStretch()
        self.header_tools = QWidget()
        self.header_tools_layout = QHBoxLayout(self.header_tools)
        self.header_tools_layout.setContentsMargins(0, 0, 0, 0)
        self.header_tools_layout.setSpacing(12)
        self.mode_badge = _HeaderStatus()
        _bind(self.mode_badge, "setText", "等待发现")
        self.header_tools_layout.addWidget(self.mode_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.header_settings = QWidget()
        settings_row = QHBoxLayout(self.header_settings)
        settings_row.setContentsMargins(0, 0, 0, 0)
        settings_row.setSpacing(18)
        self.theme_group = QWidget()
        appearance_row = QHBoxLayout(self.theme_group)
        appearance_row.setContentsMargins(0, 0, 0, 0)
        appearance_row.setSpacing(8)
        self.appearance_icon = QLabel()
        self.appearance_icon.setFixedSize(24, 24)
        appearance_row.addWidget(self.appearance_icon)
        self.appearance_label = label("主题", "headerFieldLabel")
        appearance_row.addWidget(self.appearance_label)
        self.theme_combo = AnimatedHeaderCombo()
        self.theme_combo.setProperty("headerChoice", True)
        self.theme_combo.setObjectName("themeSelector")
        for title, value in (("跟随系统", "system"), ("白天", "light"), ("黑夜", "dark")):
            _add_item(self.theme_combo, title, value)
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(self.theme.mode)))
        self.theme_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        _bind(self.theme_combo, "setAccessibleName", "界面外观：白天、黑夜、跟随系统")
        self.theme_combo.currentIndexChanged.connect(self._theme_chosen)
        self.appearance_label.setBuddy(self.theme_combo)
        appearance_row.addWidget(self.theme_combo)
        settings_row.addWidget(self.theme_group)
        self.language_group = QWidget()
        language_row = QHBoxLayout(self.language_group)
        language_row.setContentsMargins(0, 0, 0, 0)
        language_row.setSpacing(8)
        self.language_icon = QLabel()
        self.language_icon.setFixedSize(24, 24)
        language_row.addWidget(self.language_icon)
        self.language_label = label("语言", "headerFieldLabel")
        language_row.addWidget(self.language_label)
        self.language_combo = AnimatedHeaderCombo()
        self.language_combo.setProperty("headerChoice", True)
        self.language_combo.setObjectName("languageSelector")
        self.language_combo.setIconSize(QSize(24, 18))
        for title, code in language_options():
            if code == "system":
                _add_item(self.language_combo, "跟随系统", code)
            else:
                self.language_combo.addItem(title, code)
            self.language_combo.setItemIcon(self.language_combo.count() - 1, language_icon(code, size=24))
        self.language_combo.setCurrentIndex(max(0, self.language_combo.findData(self.language_choice)))
        self.language_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        _bind(self.language_combo, "setAccessibleName", "界面语言")
        _bind(self.language_combo, "setToolTip", "选择界面语言")
        self.language_label.setBuddy(self.language_combo)
        self.language_combo.currentIndexChanged.connect(self._language_chosen)
        language_row.addWidget(self.language_combo)
        settings_row.addWidget(self.language_group)
        self.header_tools_layout.addWidget(self.header_settings, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header_box.addWidget(self.header_tools)
        root.addWidget(header)
        self.main_splitter = QSplitter(Qt.Orientation.Vertical)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(9)
        workspace = QWidget()
        workspace.setObjectName("workspace")
        workspace_box = QHBoxLayout(workspace)
        workspace_box.setContentsMargins(14, 14, 14, 0)
        workspace_box.setSpacing(12)
        workspace_box.addWidget(self._build_controls())
        self.work_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.work_splitter.setChildrenCollapsible(False)
        self.work_splitter.setHandleWidth(9)
        self.work_splitter.addWidget(self._build_content())
        self.work_splitter.addWidget(self._build_details())
        self.work_splitter.setStretchFactor(0, 4)
        self.work_splitter.setStretchFactor(1, 1)
        self.work_splitter.setSizes([930, 270])
        workspace_box.addWidget(self.work_splitter, 1)
        self.main_splitter.addWidget(workspace)
        self.logs = LogPanel()
        self.logs.setMinimumHeight(150)
        self.main_splitter.addWidget(self.logs)
        self.main_splitter.setStretchFactor(0, 4)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([715, 190])
        root.addWidget(self.main_splitter, 1)
        self.setCentralWidget(body)
        _bind(self.statusBar(), "showMessage", "就绪 · 所有结果在本机处理")
        self._update_actions()

    def _build_controls(self):
        """Build source selection and functional buttons with editable scan settings."""
        frame = QFrame()
        frame.setObjectName("controlPanel")
        frame.setFixedWidth(248)
        outer = QVBoxLayout(frame)
        outer.setContentsMargins(0, 0, 0, 0)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QFrame()
        inner.setObjectName("sideInner")
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(15, 17, 15, 16)
        layout.setSpacing(10)
        layout.addWidget(label("网络发现", "sectionTitle", wrap=True))
        layout.addSpacing(5)
        layout.addWidget(label("网络接口", "muted", wrap=True))
        nic_row = QHBoxLayout()
        nic_row.setSpacing(6)
        self.interface_combo = AnchoredComboBox()
        self.interface_combo.setMinimumWidth(0)
        self.interface_combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        _bind(self.interface_combo, "setAccessibleName", "选择网络接口")
        self.interface_combo.currentIndexChanged.connect(self._interface_changed)
        nic_row.addWidget(self.interface_combo, 1)
        self.refresh_button = self._button("", "refresh", lambda: self.start_job({"kind": "interfaces"}), tip="刷新网络接口")
        self.refresh_button.setFixedWidth(36)
        nic_row.addWidget(self.refresh_button)
        layout.addLayout(nic_row)
        self.interface_info = label("正在读取网卡…", "muted", wrap=True)
        layout.addWidget(self.interface_info)
        layout.addSpacing(2)
        layout.addWidget(label("扫描网段", "muted", wrap=True))
        self.cidr_edit = QLineEdit()
        _bind(self.cidr_edit, "setPlaceholderText", "自动识别（可填写 CIDR）")
        _bind(self.cidr_edit, "setToolTip", "留空自动选择范围；只能探测所选网卡的直连子网。")
        layout.addWidget(self.cidr_edit)
        self.advanced_toggle = _SettingsButton()
        _bind(self.advanced_toggle, "setText", "扫描与嗅探设置")
        _bind(self.advanced_toggle, "setToolTip", "扫描与嗅探设置")
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.advanced_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.advanced_toggle.toggled.connect(self._advanced_changed)
        layout.addWidget(self.advanced_toggle)
        self.advanced = QWidget()
        form = QFormLayout(self.advanced)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setContentsMargins(0, 3, 0, 3)
        form.setVerticalSpacing(8)
        self.timeout = QDoubleSpinBox()
        self.timeout.setRange(0.2, 5.0)
        self.timeout.setSingleStep(0.2)
        self.timeout.setValue(0.8)
        _bind(self.timeout, "setSuffix", " 秒")
        self.workers = QSpinBox()
        self.workers.setRange(1, 64)
        self.workers.setValue(24)
        self.max_hosts = QSpinBox()
        self.max_hosts.setRange(1, 4096)
        self.max_hosts.setValue(254)
        self.ports_edit = QLineEdit()
        _bind(self.ports_edit, "setPlaceholderText", "可选：80,443")
        for title, widget in (("超时", self.timeout), ("并发", self.workers), ("地址上限", self.max_hosts), ("TCP 端口", self.ports_edit)):
            form.addRow(field_label(title, widget), widget)
        layout.addWidget(self.advanced)
        self.advanced.hide()
        self.seconds = QSpinBox()
        self.seconds.setRange(1, 3600)
        self.seconds.setValue(30)
        _bind(self.seconds, "setSuffix", " 秒")
        self.packet_limit = QSpinBox()
        self.packet_limit.setRange(1, 1_000_000)
        self.packet_limit.setSingleStep(1000)
        self.packet_limit.setValue(20000)
        form.addRow(field_label("嗅探时长", self.seconds), self.seconds)
        form.addRow(field_label("报文上限", self.packet_limit), self.packet_limit)
        layout.addSpacing(4)
        self.scan_button = self._button("开始扫描", "scan", lambda: self.start_kind("scan"), primary=True)
        layout.addWidget(self.scan_button)
        secondary = QHBoxLayout()
        secondary.setSpacing(8)
        self.sniff_button = self._button("嗅探", "sniff", lambda: self.start_kind("sniff"), tip="被动嗅探本接口可见流量")
        self.cache_button = self._button("缓存", "cache", lambda: self.start_kind("observe"), tip="仅读取邻居缓存，不主动探测")
        secondary.addWidget(self.sniff_button)
        secondary.addWidget(self.cache_button)
        layout.addLayout(secondary)
        self.stop_button = self._button("停止任务", "stop", self.cancel_job)
        self.stop_button.setObjectName("danger")
        layout.addWidget(self.stop_button)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        self.progress_label = label("就绪", "muted", wrap=True)
        layout.addWidget(self.progress_label)
        layout.addSpacing(5)
        layout.addWidget(label("数据与工具", "sectionTitle", wrap=True))
        self.import_button = self._button("导入报告", "import", self.import_report, tip="打开已有 network.json 报告")
        self.pcap_button = self._button("导入抓包", "import", self.import_pcap, tip="离线分析 pcap / pcapng 抓包文件")
        self.open_report_button = self._button("查看报告", "folder", self.open_html,
                                               tip="在浏览器中查看本次生成的 HTML 报告")
        self.export_button = self._button("导出", "export")
        export_menu = QMenu(self.export_button)
        self.export_actions = []
        for text, callback in (("保存完整报告（HTML / JSON / CSV）", self.export_report),
                               ("导出拓扑 PNG", lambda: self.export_graph("png")),
                               ("导出拓扑 SVG", lambda: self.export_graph("svg"))):
            action = export_menu.addAction("")
            _bind(action, "setText", text)
            action.triggered.connect(callback)
            self.export_actions.append(action)
        self.export_button.setMenu(export_menu)
        self.demo_button = self._button("演示拓扑", "demo", self.toggle_demo)
        self.doctor_button = self._button("环境诊断", "info", lambda: self.start_job({"kind": "doctor"}))
        utilities = QGridLayout()
        utilities.setSpacing(8)
        utilities.setColumnStretch(0, 1)
        utilities.setColumnStretch(1, 1)
        for index, button in enumerate((self.import_button, self.pcap_button, self.open_report_button,
                                        self.export_button, self.demo_button, self.doctor_button)):
            button.setProperty("dataTool", True)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
            utilities.addWidget(button, index // 2, index % 2)
        layout.addLayout(utilities)
        layout.addStretch()
        note = label("图中展示可观察的设备与逻辑关系。网段归属不等于物理接线。", "muted", wrap=True)
        layout.addSpacing(10)
        layout.addWidget(note)
        area.setWidget(inner)
        outer.addWidget(area)
        self._busy_widgets = [self.interface_combo, self.refresh_button, self.cidr_edit, self.timeout,
                              self.workers, self.max_hosts, self.ports_edit, self.seconds, self.packet_limit,
                              self.import_button, self.pcap_button, self.demo_button, self.doctor_button]
        return frame

    def _new_table(self, kind):
        """Build a sortable virtual table sharing the workspace search query."""
        table = QTableView()
        model = RecordsModel(kind)
        proxy = QSortFilterProxyModel(self)
        proxy.setSourceModel(model)
        proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        proxy.setFilterKeyColumn(-1)
        proxy.setSortRole(Qt.ItemDataRole.UserRole)
        table.setModel(proxy)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.setSortingEnabled(True)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(42)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        return table, model, proxy

    def _build_content(self):
        """Make the topology the main surface with full data tables as alternate views."""
        frame = QFrame()
        frame.setObjectName("contentPanel")
        frame.setMinimumWidth(450)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 11, 12, 10)
        layout.setSpacing(10)
        self.content_heading = QWidget()
        row = QHBoxLayout(self.content_heading)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(label("网络拓扑", "sectionTitle"))
        self.result_summary = label("尚无观测结果", "muted")
        row.addStretch()
        row.addWidget(self.result_summary)
        layout.addWidget(self.content_heading)
        tools = QHBoxLayout()
        tools.setSpacing(6)
        self.search_edit = QLineEdit()
        _bind(self.search_edit, "setPlaceholderText", "搜索设备名称、IP 或 MAC")
        _bind(self.search_edit, "setAccessibleName", "搜索设备名称、IP 或 MAC")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(160)
        self.search_edit.textChanged.connect(self._search_changed)
        tools.addWidget(self.search_edit, 1)
        self.show_traffic = QCheckBox()
        _bind(self.show_traffic, "setText", "通信线")
        self.show_traffic.setChecked(True)
        _bind(self.show_traffic, "setToolTip", "显示或隐藏本次观察到的通信关系")
        tools.addWidget(self.show_traffic)
        self.graph_tools = [self.show_traffic]
        self.graph = TopologyView()
        self.graph.setMinimumHeight(160)
        _bind(self.graph, "setToolTip", "配置关系为路由配置；网段虚线表示地址分组；通信线为观察记录；LLDP 线为收到的邻居通告。拖动平移，滚轮缩放。")
        self.graph.node_selected.connect(self.select_node)
        self.graph.node_activated.connect(self.connect_device)
        self.show_traffic.toggled.connect(self.graph.set_show_traffic)
        for name, text, callback in (("zoom-out", "缩小", self.graph.zoom_out), ("zoom-in", "放大", self.graph.zoom_in),
                                     ("fit", "适应画布", self.graph.fit_graph), ("layout", "重新排列", self.graph.relayout)):
            button = self._button("", name, callback, tip=text)
            button.setFixedWidth(34)
            tools.addWidget(button)
            self.graph_tools.append(button)
        layout.addLayout(tools)
        self.banner = _BannerLabel()
        _bind(self.banner, "setText", "选择网络接口并开始扫描，或使用左侧“演示拓扑”查看完整效果。")
        layout.addWidget(self.banner)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.graph, "")
        _bind(self.tabs, "setTabText", "拓扑画布", 0)
        self.device_table, self.device_model, self.device_proxy = self._new_table("devices")
        self.device_table.clicked.connect(self._table_clicked)
        self.device_table.doubleClicked.connect(lambda index: (self._table_clicked(index), self.connect_device()))
        self.device_table.selectionModel().currentRowChanged.connect(lambda current, _previous: self._table_clicked(current))
        self.tabs.addTab(self.device_table, "")
        _bind(self.tabs, "setTabText", "设备清单", 1)
        self.flow_table, self.flow_model, self.flow_proxy = self._new_table("flows")
        self.tabs.addTab(self.flow_table, "")
        _bind(self.tabs, "setTabText", "通信关系", 2)
        self.access_view = AccessTopologyView(self.access_topology)
        self.access_view.node_selected.connect(self._access_node_selected)
        self.access_view.node_activated.connect(self.connect_device)
        self.tabs.addTab(self.access_view, "")
        _bind(self.tabs, "setTabText", "接入拓扑", 3)
        layout.addWidget(self.tabs, 1)
        self.graph_legend = label("配置关系  ─   网段归属  ···   通信观察  ─   LLDP 邻居通告  ···", "legendLabel")
        self.graph_legend.setWordWrap(True)
        layout.addWidget(self.graph_legend)
        self.graph_help = label("拖动设备可调整位置；触控板双指滑动平移、捏合缩放，鼠标滚轮缩放。点击设备查看依据或连接。", "muted", wrap=True)
        layout.addWidget(self.graph_help)
        self.tabs.currentChanged.connect(self._update_graph_tools)
        return frame

    def _build_details(self):
        """Expose identity evidence and a reversible manual name/icon annotation."""
        frame = QFrame()
        frame.setObjectName("detailsPanel")
        frame.setMinimumWidth(235)
        frame.setMaximumWidth(340)
        outer = QVBoxLayout(frame)
        outer.setContentsMargins(0, 0, 0, 0)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QFrame()
        inner.setObjectName("sideInner")
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(15, 17, 15, 16)
        layout.setSpacing(10)
        layout.addWidget(label("设备详情", "sectionTitle", wrap=True))
        identity = QHBoxLayout()
        identity.setSpacing(10)
        identity_text = QVBoxLayout()
        identity_text.setSpacing(6)
        self.detail_title = label("选择一个设备", "detailTitle", wrap=True)
        identity_text.addWidget(self.detail_title)
        self.detail_type = label("在画布或设备清单中点击。", "muted", wrap=True)
        identity_text.addWidget(self.detail_type)
        identity.addLayout(identity_text, 1)
        self.detail_icon = QLabel()
        self.detail_icon.setObjectName("detailDeviceIcon")
        self.detail_icon.setFixedSize(64, 64)
        self.detail_icon.hide()
        identity.addWidget(self.detail_icon, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(identity)
        self.detail_facts = label("", wrap=True)
        self.detail_facts.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.detail_facts)
        self.connection_button = self._button("连接设备", "folder", self.connect_device)
        layout.addWidget(self.connection_button)
        layout.addSpacing(5)
        layout.addWidget(label("设备标注", "sectionTitle", wrap=True))
        self.name_edit = QLineEdit()
        _bind(self.name_edit, "setPlaceholderText", "输入便于识别的名称")
        _bind(self.name_edit, "setAccessibleName", "输入便于识别的名称")
        self.name_edit.setMaxLength(100)
        layout.addWidget(self.name_edit)
        self.os_version_edit = QLineEdit()
        self.os_version_edit.setMaxLength(120)
        _bind(self.os_version_edit, "setPlaceholderText", "系统版本（手动）")
        _bind(self.os_version_edit, "setAccessibleName", "系统版本（手动）")
        self.os_version_edit.hide()
        layout.addWidget(self.os_version_edit)
        self.type_combo = AnchoredComboBox()
        self.type_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for key in DEVICE_TYPES:
            _add_item(self.type_combo, DEVICE_TYPE_LABELS.get(key, key), key)
        _bind(self.type_combo, "setAccessibleName", "手动指定设备类型和图标")
        layout.addWidget(self.type_combo)
        self.annotation_button = self._button("保存标注", "save", self.apply_annotation)
        self.reset_annotation_button = self._button("恢复自动判断", "refresh", self.reset_annotation)
        layout.addWidget(self.annotation_button)
        layout.addWidget(self.reset_annotation_button)
        self.annotation_note = label("类型不确定时显示未知设备；你可以手动选择电脑、手机等图标。", "muted", wrap=True)
        layout.addWidget(self.annotation_note)
        layout.addSpacing(8)
        layout.addWidget(label("发现依据", "sectionTitle", wrap=True))
        self.evidence_box = QPlainTextEdit()
        self.evidence_box.setReadOnly(True)
        self.evidence_box.setMinimumHeight(130)
        self.evidence_box.setMaximumHeight(270)
        _bind(self.evidence_box, "setPlaceholderText", "选中设备后显示来源、状态和观察时间。")
        _bind(self.evidence_box, "setAccessibleName", "发现依据")
        layout.addWidget(self.evidence_box)
        layout.addStretch()
        area.setWidget(inner)
        outer.addWidget(area)
        return frame

    def _build_menu(self):
        """Provide familiar desktop menus and keyboard access to main operations."""
        file_menu = self.menuBar().addMenu("")
        _bind(file_menu, "setTitle", "文件")
        for text, shortcut, callback in (("打开报告…", "Ctrl+O", self.import_report),
                                         ("导入抓包文件…", "", self.import_pcap),
                                         ("导出报告…", "Ctrl+E", self.export_report),
                                         ("打开输出目录", "", self.open_output_folder),
                                         ("退出", "Ctrl+Q", self.close)):
            action = QAction(self)
            _bind(action, "setText", text)
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(callback)
            file_menu.addAction(action)
        view_menu = self.menuBar().addMenu("")
        _bind(view_menu, "setTitle", "视图")
        for text, callback in (("适应画布", self.graph.fit_graph), ("重新排列", self.graph.relayout),
                               ("查找设备", lambda: self.search_edit.setFocus()),
                               ("查看日志", lambda: self.logs.view.setFocus())):
            action = view_menu.addAction("")
            _bind(action, "setText", text)
            action.triggered.connect(callback)
            if text == "查找设备":
                action.setShortcut(QKeySequence.StandardKey.Find)
        view_menu.addSeparator()
        self.animation_action = view_menu.addAction("")
        _bind(self.animation_action, "setText", "标志动画")
        self.animation_action.setCheckable(True)
        self.animation_action.setChecked(self.preferences.get("logo_animation", True))
        self.animation_action.toggled.connect(self._animation_changed)
        help_menu = self.menuBar().addMenu("")
        _bind(help_menu, "setTitle", "帮助")
        for text, callback in (("环境诊断", lambda: self.start_job({"kind": "doctor"})),
                               ("关于 JobsNetScoper", self.about)):
            action = help_menu.addAction("")
            _bind(action, "setText", text)
            action.triggered.connect(callback)

    def _apply_theme(self, tokens: dict):
        """Repaint all custom views and action icons together."""
        self.graph.set_theme(tokens)
        self.access_view.set_theme(tokens)
        self.logs.set_theme(tokens)
        self.tooltip_manager.set_theme(tokens)
        self.brand_icon.set_theme(tokens)
        for combo in (self.theme_combo, self.language_combo, self.interface_combo, self.type_combo):
            combo.set_theme(tokens)
        self._set_detail_icon(self._find_node(self.selected_id))
        self.appearance_icon.setPixmap(icon("palette", size=24).pixmap(24, 24))
        self.language_icon.setPixmap(icon("globe", size=24).pixmap(24, 24))
        self.mode_badge.setIcon(icon(self.mode_badge.property("iconName"), tokens["accent"], self.mode_badge.ICON_SIZE))
        for button in self._buttons:
            color = tokens["accent_text"] if button.objectName() == "primary" else tokens["text"]
            if button.objectName() == "danger":
                color = tokens["danger"]
            size = 14 if button.property("dataTool") else 18
            button.setIcon(icon(button.property("iconName"), color, size))
            button.setIconSize(QSize(size, size))
        self._size_mode_badge()
        for model in (self.device_model, self.flow_model):
            model.tokens = tokens
            if model.rowCount():
                model.dataChanged.emit(model.index(0, 0), model.index(model.rowCount() - 1, model.columnCount() - 1))

    def _animation_changed(self, enabled):
        self.brand_icon.set_motion_enabled(enabled)
        self.preferences.set("logo_animation", bool(enabled))
        try:
            self.preferences.flush()
        except OSError as exc:
            self.show_error(str(exc))

    def _theme_chosen(self):
        """Apply and persist a visible light/dark/system choice."""
        try:
            self.theme.set_mode(self.theme_combo.currentData())
        except OSError as exc:
            self.show_error("外观设置保存失败：" + str(exc))

    def _language_chosen(self):
        """Apply the selected native-language entry without affecting any task."""
        self.set_language(self.language_combo.currentData())

    def _size_mode_badge(self):
        """Fit the selected script's fonts in the single header row."""
        controls = (self.mode_badge, self.theme_combo, self.language_combo)
        # Keep the selected script's font family when QSS fixes header typography.
        families = QApplication.font().families()
        for widget in (*controls, self.appearance_label, self.language_label):
            font = widget.font()
            if font.families() != families:
                font.setFamilies(families)
                widget.setFont(font)
        height = max(40, *(widget.fontMetrics().height() + 12 for widget in controls))
        self.mode_badge.setFixedSize(min(240, max(132, self.mode_badge.caption_width())), height)
        self.theme_combo.setFixedSize(self.theme_combo.ideal_width(minimum=112, include_all=True), height)
        self.language_combo.setFixedSize(self.language_combo.ideal_width(minimum=152, include_all=True), height)
        for combo in controls[1:]:
            combo.setToolTip(combo.currentText())
        for group in (self.theme_group, self.language_group, self.header_settings, self.header_tools, self.header):
            group.layout().invalidate()
            group.updateGeometry()
        body = self.centralWidget()
        if body is not None:
            body.layout().invalidate()
            body.layout().activate()

    def set_language(self, code: str, *, persist=True):
        """Switch visible language in place, retaining work and unsaved edits."""
        code = normalize_language(code)
        self.language_choice = code
        set_ui_language(code)
        self._retranslating = True
        try:
            apply_language_font(QApplication.instance(), current_language())
            self.setLocale(QLocale(current_language()))
            blocked = self.language_combo.blockSignals(True)
            self.language_combo.setCurrentIndex(max(0, self.language_combo.findData(code)))
            self.language_combo.blockSignals(blocked)
            for widget in (self, *self.findChildren(QObject)):
                _retranslate_widget(widget)
            _input_heights(self)
            self._size_mode_badge()
            self.graph.setMinimumHeight(120 if self.height() < 880 else 160)
            self.graph.retranslate()
            self.device_model.retranslate()
            self.flow_model.retranslate()
            self.logs.retranslate()
            self.access_view.retranslate()
            if self.selected_id:
                self.select_node(self.selected_id, preserve_edits=True)
        finally:
            self._retranslating = False
        self.language_changed.emit(current_language())
        if persist:
            try:
                self.preferences.set("language", code)
                self.preferences.flush()
            except OSError as exc:
                self.show_error("语言设置保存失败：" + str(exc))

    def changeEvent(self, event):
        """Re-resolve an OS locale change only while following system language."""
        super().changeEvent(event)
        if (event.type() == QEvent.Type.LocaleChange and hasattr(self, "language_combo")
                and self.language_choice == "system" and not self._retranslating):
            QTimer.singleShot(0, lambda: self.set_language("system", persist=False))

    def _advanced_changed(self, checked):
        """Reveal advanced controls without expanding the default workflow."""
        self.advanced.setVisible(checked)
        self.advanced_toggle.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)

    def _interface_changed(self):
        """Show source address and gateway for the selected real network interface."""
        interface = self.interface_combo.currentData()
        if isinstance(interface, dict):
            _bind(self.interface_info, "setText", lambda: tr("{address}\n网关  {gateway}",
                  address=f"{interface['ipv4']}/{interface['prefixlen']}",
                  gateway=interface.get("gateway") or tr("未发现")))
            self.interface_combo.setToolTip(f"{interface['name']} · {interface['ipv4']}/{interface['prefixlen']}")
            self._interface_hint = interface["ipv4"]
            self.preferences.set("last_interface", interface["ipv4"])
        else:
            _bind(self.interface_info, "setText", "没有可用 IPv4 网卡；请刷新或运行诊断，也可先查看演示。")
        self._update_actions()

    def _update_actions(self):
        """Keep actions consistent with available source, result and running task."""
        if not hasattr(self, "logs"):
            return
        has_interface = isinstance(self.interface_combo.currentData(), dict)
        for widget in self._busy_widgets:
            widget.setEnabled(not self.busy)
        for button in (self.scan_button, self.sniff_button, self.cache_button):
            button.setEnabled(has_interface and not self.busy)
        self.stop_button.setEnabled(self.busy and self._job_kind not in ("interfaces", "doctor", "export"))
        self.stop_button.setEnabled(self.stop_button.isEnabled() and self._job_kind != "repair-capture")
        has_report = self.report is not None
        self.export_button.setEnabled(has_report and not self.busy)
        for action in self.export_actions:
            action.setEnabled(has_report and not self.busy)
        self.open_report_button.setEnabled(bool(self.paths.get("html")) and not self.busy)
        demo = bool(self.report and self.report.get("mode") == "demo")
        _bind(self.demo_button, "setText", "返回真实网络" if demo else "演示拓扑")
        _bind(self.demo_button, "setToolTip", "返回真实网络" if demo else "演示拓扑")
        _bind(self.demo_button, "setAccessibleName", "返回真实网络" if demo else "演示拓扑")
        self.demo_button.setProperty("iconName", "network" if demo else "demo")
        self.demo_button.setIcon(icon("network" if demo else "demo", self.theme.tokens["text"], 14))
        self.brand_icon.set_busy(self.busy)
        self.access_view.set_busy(self.busy)
        node = self._find_node(self.selected_id) if has_report and self.selected_id else None
        local = self._is_current_local(node)
        action = "打开本机根目录" if local else "连接设备"
        for setter in ("setText", "setToolTip", "setAccessibleName"):
            _bind(self.connection_button, setter, action)
        self.connection_button.setEnabled((local and not self.busy) or self._can_connect(node))
        editable = bool(node and node.get("kind") not in ("segment", "manual-access-point") and not self.busy)
        for widget in (self.name_edit, self.type_combo, self.annotation_button, self.reset_annotation_button):
            widget.setEnabled(editable)
        os_editable = bool(node and node.get("kind") in ("device", "gateway"))
        self.os_version_edit.setEnabled(os_editable and not self.busy)
        self.os_version_edit.setVisible(os_editable)

    def _view_state(self):
        return {"positions": {key: item.pos() for key, item in self.graph.nodes.items()},
                "transform": self.graph.transform(),
                "scene_rect": self.graph.sceneRect(),
                "zoom_padding": getattr(self.graph, "_zoom_has_padding", False),
                "center": self.graph.mapToScene(self.graph.viewport().rect().center())}

    def _restore_view(self, state):
        for key, point in state.get("positions", {}).items():
            if key in self.graph.nodes:
                self.graph.nodes[key].setPos(point)
        self.graph._refresh_scene_bounds()
        self.graph._zoom_has_padding = state["zoom_padding"]
        self.graph.setSceneRect(state["scene_rect"].united(self.graph.scene().sceneRect())
                                if state["zoom_padding"] else QRectF())
        self.graph.setTransform(state["transform"])
        self.graph.centerOn(state["center"])

    def _preview_view_to_preserve(self):
        """Auto-fit growing results until the user pans, zooms or moves a node."""
        if not self._job_has_preview:
            return None
        current = self._view_state()
        previous = getattr(self, "_preview_last_view", None)
        if previous is not None:
            moved = any(current["positions"].get(key) != point for key, point in previous["positions"].items())
            panned = (current["center"] - previous["center"]).manhattanLength() > 1.0
            if moved or panned or current["transform"] != previous["transform"]:
                self._preview_keep_view = True
        return current if getattr(self, "_preview_keep_view", False) else None

    def _remember_real_view(self):
        """Keep real observations and their view separate from disposable demo data."""
        if self.report is not None and self.report.get("mode") != "demo":
            self._real_state = {"raw_report": copy.deepcopy(self.raw_report),
                                "paths": dict(self.paths), "selected_id": self.selected_id,
                                "view": self._view_state(), "search": self.search_edit.text(),
                                "tab": self.tabs.currentIndex(), "overrides": copy.deepcopy(self.overrides)}

    def toggle_demo(self):
        if self.busy:
            return
        if self.report and self.report.get("mode") == "demo":
            self.return_to_real()
        else:
            self.start_job({"kind": "demo"})

    def return_to_real(self):
        """Restore the last real report immediately, without rescanning the network."""
        if self.busy:
            return
        state = self._real_state
        if state is not None:
            self.raw_report = copy.deepcopy(state["raw_report"])
            # Keep persistent edits made in either mode, but restore only the
            # real report's session-scoped annotations.
            self.overrides = {key: value for key, value in self.overrides.items() if not key.startswith("session:")}
            self.overrides.update({key: value for key, value in state["overrides"].items() if key.startswith("session:")})
            self.report = annotate_report(self.raw_report, self.overrides)
            self.paths = dict(state["paths"])
            self.selected_id = state["selected_id"]
            self.search_edit.setText(state["search"])
            self._render_report()
            self._restore_view(state["view"])
            self.tabs.setCurrentIndex(state["tab"])
            self._log("INFO", "已返回上一次真实网络结果，无需重新扫描。")
        else:
            self.raw_report = self.report = None
            self.selected_id = None
            self.paths = {}
            self.graph.set_report({})
            self.device_model.set_records([])
            self.flow_model.set_records([])
            self.access_view.set_report(None)
            for index, text in ((1, "设备清单"), (2, "通信关系")):
                _bind(self.tabs, "setTabText", text, index)
            _bind(self.result_summary, "setText", "尚无观测结果")
            _bind(self.mode_badge, "setText", "等待发现")
            self.mode_badge.setProperty("iconName", "radar")
            self.mode_badge.setIcon(icon("radar", self.theme.tokens["accent"], self.mode_badge.ICON_SIZE))
            _bind(self.detail_title, "setText", "选择一个设备")
            _bind(self.detail_type, "setText", "在画布或设备清单中点击。")
            _bind(self.detail_facts, "setText", "")
            self._set_detail_icon(None)
            self.name_edit.clear()
            self.os_version_edit.clear()
            self.type_combo.setCurrentIndex(max(0, self.type_combo.findData("unknown")))
            self._editor_node_id = None
            _bind(self.annotation_note, "setText", "类型不确定时显示未知设备；你可以手动选择电脑、手机等图标。")
            _bind(self.evidence_box, "setPlainText", "")
            self._set_banner("选择网络接口并开始扫描，或使用左侧“演示拓扑”查看完整效果。")
        self._size_mode_badge()
        self._update_actions()
        _bind(self.statusBar(), "showMessage", "就绪")

    def start_kind(self, kind: str):
        """Build a validated job request from the current visible settings."""
        interface = self.interface_combo.currentData()
        if not isinstance(interface, dict):
            self.show_error("请选择可用网络接口；可先点击刷新或环境诊断。")
            return
        try:
            ports = parse_ports(self.ports_edit.text()) if self.ports_edit.text().strip() else []
            request = {"kind": kind, "interface": dict(interface),
                       "cidr": self.cidr_edit.text().strip() or None,
                       "timeout": self.timeout.value(), "workers": self.workers.value(),
                       "max_hosts": self.max_hosts.value(), "ports": ports,
                       "seconds": self.seconds.value(), "packet_limit": self.packet_limit.value()}
            self.start_job(request)
        except Exception as exc:
            self.show_error(str(exc))

    def start_job(self, request: dict):
        """Start one operation; isolate demo data and accept real incremental results."""
        if self.busy:
            self._log("WARN", "当前任务尚未结束，请等待或先停止。")
            return False
        if request["kind"] in ("scan", "sniff", "observe") and self.report and self.report.get("mode") == "demo":
            self.return_to_real()
        if request["kind"] == "demo":
            self._remember_real_view()
        self.busy = True
        self._job_has_preview = False
        self._preview_keep_view = False
        self._preview_last_view = None
        self._job_kind = request["kind"]
        self._last_success = False
        job_overrides = dict(self.overrides)
        if request["kind"] in ("scan", "observe", "sniff", "import-pcap", "demo", "load-report"):
            # Current-report edits without a reusable identity stay in the window.
            job_overrides = {key: value for key, value in job_overrides.items() if not key.startswith("session:")}
        request = {**request, "overrides": job_overrides}
        self.job = JobThread(request, self)
        self.job.event.connect(self._job_event)
        self.job.result_ready.connect(self._job_result)
        self.job.failed.connect(self._job_error)
        self.job.finished.connect(self._job_finished)
        names = {"interfaces": "刷新网络接口", "doctor": "环境诊断", "scan": "扫描局域网",
                 "observe": "读取邻居缓存", "sniff": "被动嗅探", "demo": "载入演示拓扑",
                 "load-report": "打开已有报告", "import-pcap": "分析抓包文件", "export": "保存报告",
                 "repair-capture": "修复抓包权限"}
        description = names.get(self._job_kind, self._job_kind)
        self.progress.setRange(0, 0)
        _bind(self.progress_label, "setText", lambda: tr("{description}…", description=tr(description)))
        _bind(self.statusBar(), "showMessage", lambda: tr("{description} · 界面可继续缩放与查看日志", description=tr(description)))
        self._log("INFO", description)
        self._update_actions()
        self.job.start()
        return True

    def cancel_job(self):
        """Request stopping once; partial results are collected by the backend."""
        if self.busy and self._job_kind == "repair-capture":
            self._set_banner("系统授权正在进行，请先在 macOS 授权窗口完成或取消。", "warning")
            return
        if self.job and self.busy:
            self.job.cancel()
            self.stop_button.setEnabled(False)
            _bind(self.progress_label, "setText", "正在停止并整理已获取结果…")
            self._log("WARN", "已请求停止任务，正在等待当前限时操作结束。")

    def _job_event(self, event: dict):
        """Render progress and log events delivered through queued Qt signals."""
        if event.get("type") == "log":
            self._log(event.get("level", "INFO"), event.get("message", ""))
        elif event.get("type") == "progress":
            done, total = int(event.get("done", 0)), int(event.get("total", 0))
            if total:
                self.progress.setRange(0, total)
                self.progress.setValue(done)
            phase = event.get("phase") or "已处理"
            phase = {"scan": "扫描局域网", "capture": "被动嗅探"}.get(phase, phase)
            _bind(self.progress_label, "setText", lambda: tr("{phase}  {done} / {total}",
                  phase=translate_text(phase), done=format_number(done), total=format_number(total)) if total else
                  tr("{phase}  {done}", phase=translate_text(phase), done=format_number(done)))
        elif event.get("type") == "preview" and event.get("report") is not None:
            # Sniff previews contain configuration only. Preserve an existing
            # result until capture returns data, even when access is denied.
            if self._job_kind == "sniff" and self.report is not None:
                return
            preserve = self._preview_view_to_preserve()
            if not self._job_has_preview:
                self.access_topology.start_report(event["report"])
            self._job_has_preview = True
            if event.get("snapshot") is not None:
                self.snapshot = event["snapshot"]
            self.overrides = {key: value for key, value in self.overrides.items() if not key.startswith("session:")}
            self.raw_report = event["report"]
            self.report = annotate_report(self.raw_report, self.overrides)
            self.paths = {}
            self._render_report()
            if preserve is not None:
                self._restore_view(preserve)
            self._preview_last_view = self._view_state()

    def _job_result(self, result: dict):
        """Install a completed snapshot and reports without discarding valid context on error."""
        self._last_success = True
        if result.get("snapshot") is not None and result.get("kind", self._job_kind) in ("interfaces", "doctor", "scan", "sniff", "observe"):
            self.snapshot = result["snapshot"]
            interfaces = eligible_interfaces(self.snapshot)
            self.interface_combo.blockSignals(True)
            self.interface_combo.clear()
            preferred = 0
            for i, interface in enumerate(interfaces):
                self.interface_combo.addItem(f"{interface['name']} · {interface['ipv4']}", interface)
                if interface["ipv4"] == self._interface_hint:
                    preferred = i
            if interfaces:
                self.interface_combo.setCurrentIndex(preferred)
            else:
                _add_item(self.interface_combo, "没有可用接口", None)
            self.interface_combo.blockSignals(False)
            self._interface_changed()
        if result.get("report") is not None:
            if result.get("report", {}).get("mode") == "demo":
                self._remember_real_view()
            preserve = self._preview_view_to_preserve()
            if self._job_kind != "export":
                self.overrides = {key: value for key, value in self.overrides.items() if not key.startswith("session:")}
                if not self._job_has_preview:
                    self.access_topology.start_report(result["report"])
            self.raw_report = result["report"]
            self.report = annotate_report(self.raw_report, self.overrides)
            self.paths = dict(result.get("paths") or {})
            self._render_report()
            if preserve is not None:
                self._restore_view(preserve)
        if result.get("paths"):
            self.paths = dict(result["paths"])
        if result.get("diagnostics"):
            self._log("INFO", json.dumps(result["diagnostics"], ensure_ascii=False, indent=2))
        if result.get("capture_repair"):
            repair = result["capture_repair"]
            status = repair.get("status")
            self._last_success = status == "repaired"
            message = repair.get("detail", "")
            self._log("SUCCESS" if self._last_success else "WARN", message)
            self._set_banner(message, "normal" if self._last_success else "warning")
            if self._last_success:
                self._log("INFO", "权限检查已通过，可重新扫描或点击“嗅探”。")
            self.progress.setRange(0, 100)
            self.progress.setValue(100 if self._last_success else 0)
            _bind(self.progress_label, "setText", "已完成" if self._last_success else "未执行抓包，请查看日志")
            return
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        _bind(self.progress_label, "setText", "已停止并保存部分结果" if result.get("cancelled") else "已完成")
        self._log("WARN" if result.get("cancelled") else "SUCCESS", "任务已停止，已有结果可查看。" if result.get("cancelled") else "任务完成。")

    def _job_error(self, message: str, trace: str, capture_access: dict | None = None):
        """Keep already-observed real data and show its incomplete state on failure."""
        self._last_success = False
        if (self._job_kind == "sniff" and capture_access
                and capture_access.get("status") == "permission_required"
                and capture_access.get("can_repair")):
            self._capture_repair_offer = capture_access.get("detail") or message
        if self._job_has_preview and self.raw_report:
            view = self._view_state()
            self.raw_report.setdefault("summary", {})["in_progress"] = False
            self.raw_report["summary"]["failed"] = True
            self.raw_report.setdefault("scope", {})["partial"] = True
            self.report = annotate_report(self.raw_report, self.overrides)
            self._render_report()
            self._restore_view(view)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        _bind(self.progress_label, "setText", "任务未完成，可修改参数后重试")
        self.show_error(message)
        self.session_logger.error(trace)

    def _job_finished(self):
        """Release a finished thread only after its result/error signals are handled."""
        kind = self._job_kind
        job = self.job
        self.busy = False
        self.job = None
        self._update_actions()
        _bind(self.statusBar(), "showMessage", "就绪" if self._last_success else "任务未完成 · 查看运行终端获取原因")
        if job:
            job.deleteLater()
        detail = self._capture_repair_offer
        self._capture_repair_offer = None
        if detail and not self._close_after_job:
            dialog = CaptureRepairDialog(detail, self)
            dialog.accepted.connect(lambda: self.start_job({"kind": "repair-capture"}))
            dialog.finished.connect(dialog.deleteLater)
            dialog.open()
        self.task_finished.emit(kind, self._last_success)
        if self._close_after_job:
            QTimer.singleShot(0, self.close)

    def _render_report(self):
        """Update graph, tables, legend and contextual status from one report object."""
        if self.report is None:
            return
        report = self.report
        self.graph.set_report(report)
        self.graph.set_show_traffic(self.show_traffic.isChecked())
        self.graph.set_search(self.search_edit.text())
        self.access_view.set_report(report)
        historical = report.get("historical") or report.get("mode") == "pcap"
        self.device_model.set_records(report.get("devices", []), historical=bool(historical))
        self.flow_model.set_records(report.get("flows", []), historical=bool(historical))
        _bind(self.tabs, "setTabText", lambda: tr("设备清单  {count}", count=len(report.get("devices", []))), 1)
        _bind(self.tabs, "setTabText", lambda: tr("通信关系  {count}", count=len(report.get("flows", []))), 2)
        observed = sum(d.get("kind") != "local" and d.get("status") in ("observed", "responded") for d in report.get("devices", []))
        _bind(self.result_summary, "setText", lambda: tr("{addresses} 个地址  ·  {observed} 个观测记录",
              addresses=len(report.get("devices", [])), observed=observed))
        if report.get("mode") == "demo":
            title = "演示数据"
            message = "演示模式：这里的设备、名称与通信均为合成示例。点击“返回真实网络”恢复真实结果。"
            severity = "warning"
        elif report.get("summary", {}).get("in_progress"):
            title = {"scan": "正在扫描", "sniff": "正在嗅探", "observe": "正在发现"}.get(report.get("mode"), "正在发现")
            scope = report.get("scope", {})
            message = lambda: tr("{interface} · {cidr} · 正在更新真实网络，已显示本机与当前发现结果。",
                                 interface=scope.get("interface", ""), cidr=scope.get("cidr", ""))
            severity = "normal"
        elif historical:
            title = "历史快照"
            message = lambda: tr("历史数据：{timestamp}。文件中的设备状态不代表当前在线。",
                                 timestamp=format_timestamp(report.get("generated_at")) or tr("时间未记录"))
            severity = "warning"
        else:
            title = {"scan": "扫描结果", "sniff": "嗅探结果", "observe": "缓存快照"}.get(report.get("mode"), "网络快照")
            scope = report.get("scope", {})
            message = lambda: (f"{scope.get('interface', '')}  ·  {scope.get('cidr', '')}  ·  {format_timestamp(report.get('generated_at', ''))}"
                               + ("  ·  " + tr("部分范围 / 部分结果") if scope.get("partial") else ""))
            severity = "warning" if scope.get("partial") else "normal"
        _bind(self.mode_badge, "setText", title)
        self.mode_badge.setProperty("iconName", {"demo": "play", "scan": "scan", "sniff": "radar", "observe": "eye"}.get(report.get("mode"), "folder" if historical else "network"))
        self.mode_badge.setIcon(icon(self.mode_badge.property("iconName"), self.theme.tokens["accent"], self.mode_badge.ICON_SIZE))
        self._size_mode_badge()
        self._set_banner(message, severity)
        nodes = report.get("nodes", [])
        selected = next((n for n in nodes if n.get("id") == self.selected_id), None)
        if not selected and isinstance(self.selected_id, str) and self.selected_id.startswith("manual-ap:"):
            selected = self._find_node(self.selected_id)
        selected = selected or next((n for n in nodes if n.get("kind") == "local"), nodes[0] if nodes else None)
        if selected:
            self.select_node(selected["id"])
            self.graph.select_node(selected["id"])
        else:
            self.selected_id = None
            _bind(self.detail_title, "setText", "暂无设备")
            _bind(self.detail_type, "setText", "当前报告没有可显示的节点。")
            _bind(self.detail_facts, "setText", "")
            self._set_detail_icon(None)
            self.name_edit.clear()
            self.os_version_edit.clear()
            self.type_combo.setCurrentIndex(0)
            _bind(self.annotation_note, "setText", "载入或发现设备后可查看依据与指定图标。")
            _bind(self.evidence_box, "setPlainText", "")
        self.report_changed.emit(report)
        self._update_actions()

    def _is_current_local(self, node):
        """Recognize only a local device recorded in the live workspace."""
        return bool(node and node.get("kind") == "local" and self.report
                    and self.report.get("mode") in ("scan", "sniff", "observe")
                    and not self.report.get("historical"))

    def _can_connect(self, node):
        if self.busy or not self.report or self.report.get("mode") == "demo" or not node or node.get("kind") == "segment":
            return False
        try:
            address = ipaddress.IPv4Address(node.get("ip", ""))
        except (TypeError, ValueError):
            return False
        return not (address.is_unspecified or address.is_multicast or address.is_loopback or int(address) == 0xffffffff)

    def connect_device(self, node_id=None):
        """Open the current local root or offer explicit native remote connection."""
        if isinstance(node_id, str):
            self.select_node(node_id)
        node = self._find_node(self.selected_id)
        if self._is_current_local(node) and not self.busy:
            if QDesktopServices.openUrl(QUrl.fromLocalFile(QDir.rootPath())):
                return True
            self.show_error("无法打开本机根目录。")
            return False
        if not self._can_connect(node):
            if self.report and self.report.get("mode") == "demo":
                self._log("WARN", "演示设备不能发起真实连接。")
            elif not self.busy:
                self._log("WARN", "请先选择一个有 IP 地址的真实设备。")
            return False
        dialog = ConnectionDialog(copy.deepcopy(node), self, allow_connection=True, theme_tokens=self.theme.tokens)
        dialog.message.connect(self._log)
        dialog.exec()
        return True

    def _find_node(self, node_id):
        """Prefer complete device metadata, then graph-only logical/LLDP nodes."""
        if not self.report or not isinstance(node_id, str) or not node_id:
            return None
        for key in ("devices", "nodes"):
            found = next((n for n in self.report.get(key, []) if n.get("id") == node_id), None)
            if found:
                return found
        if node_id.startswith("manual-ap:"):
            return next((point for point in self.access_topology.access_points(self.report)
                         if point["id"] == node_id), None)
        return None

    def _set_detail_icon(self, node):
        """Display the same bundled pictogram as the selected topology card."""
        if node:
            self.detail_icon.setPixmap(pixmap(device_icon_name(node), self.detail_icon.width(), self.theme.tokens["text"]))
        else:
            self.detail_icon.clear()
        self.detail_icon.setVisible(bool(node))

    def select_node(self, node_id: str, *, preserve_edits=False):
        """Show source, confidence and editable presentation for a selected node."""
        node = self._find_node(node_id)
        if not node:
            return
        preserve_edits = (preserve_edits or self._retranslating) and getattr(self, "_editor_node_id", None) == node_id
        name_dirty = preserve_edits and self.name_edit.text() != getattr(self, "_editor_name", "")
        type_dirty = preserve_edits and self.type_combo.currentData() != getattr(self, "_editor_type", "unknown")
        os_dirty = preserve_edits and self.os_version_edit.text() != getattr(self, "_editor_os_version", "")
        self.selected_id = node_id
        self._set_detail_icon(node)
        mode = str(self.report.get("mode", ""))
        _bind(self.detail_title, "setText", lambda: localized_device_name(node, mode))
        type_value = node.get("display_type", "unknown")
        source_labels = {"manual": "手动指定", "inferred": "线索推测", "role": "网络角色", "demo": "演示标签",
                         "unknown": "尚未识别", "local": "本机", "configured": "配置角色"}
        source = source_labels.get(node.get("type_source"), node.get("type_source") or "尚未识别")
        type_name = DEVICE_TYPE_LABELS.get(type_value, "逻辑网段" if node.get("kind") == "segment" else "未知设备")
        _bind(self.detail_type, "setText", lambda: f"{tr(type_name)} · {tr(source)}")
        historical = bool(self.report.get("historical") or self.report.get("mode") == "pcap")

        def facts_text():
            """Localize field labels and status while retaining observed values."""
            interface_name = node.get("interface")
            if node.get("kind") != "manual-access-point":
                interface_name = interface_name or self.report.get("scope", {}).get("interface")
            if mode == "demo" and interface_name:
                interface_name = tr(interface_name)
            facts = [("IP", node.get("ip")), ("MAC", node.get("mac")),
                     ("主机名", node.get("hostname")),
                     ("状态", status_label(node.get("status"), historical)),
                     ("网卡", interface_name),
                     ("最近观察", format_timestamp(node.get("last_seen"))), ("LLDP 端口", node.get("port_id"))]
            if node.get("kind") not in ("segment", "manual-access-point"):
                model = advertised_device_model(node)
                facts.extend((
                    ("设备型号", f"{model[0]} · {model[1]} {tr('设备通告')}" if model else tr("未识别")),
                    ("系统版本", system_version_label(node)),
                ))
            return "\n".join(f"{tr(key)}  {value}" for key, value in facts if value)

        _bind(self.detail_facts, "setText", facts_text)
        self._editor_node_id = node_id
        self._editor_name = localized_device_name(node, mode)
        self._editor_type = type_value
        self._editor_os_version = str(node.get("os_version") or "") if node.get("os_version_source") == "manual" else ""
        if not name_dirty:
            self.name_edit.setText(self._editor_name)
        if not type_dirty:
            self.type_combo.setCurrentIndex(max(0, self.type_combo.findData(type_value)))
        if not os_dirty:
            self.os_version_edit.setText(self._editor_os_version)
        reason = str(node.get("type_reason") or "类型不确定时保留未知状态，可以在这里指定图标。")
        key = annotation_key(node, self.report.get("scope", {}))
        if key:
            note = "标注按设备 MAC 与网段保存。"
        elif address_name_key(node, self.report):
            note = "名称按当前网段和 IP 保存；设备地址变更后可能需要重新标注。"
        else:
            note = "缺少稳定 MAC，标注仅用于当前结果。"
        if node.get("kind") == "manual-access-point":
            _bind(self.annotation_note, "setText", note)
        else:
            _bind(self.annotation_note, "setText", lambda: translate_text(reason) + "\n" + tr(note))

        def evidence_text():
            """Keep original evidence verbatim; translate only the surrounding UI."""
            evidence_lines = []
            for item in node.get("evidence", []):
                if isinstance(item, dict):
                    evidence_lines.append(str(item.get("source", "")) + " · "
                                          + str(item.get("confidence", "")) + "\n"
                                          + str(item.get("detail", ""))
                                          + (f"\n{item['timestamp']}" if item.get("timestamp") else ""))
                else:
                    evidence_lines.append(str(item))
            if node.get("mac_conflicts"):
                evidence_lines.append(tr("MAC 冲突：") + ", ".join(node["mac_conflicts"]))
            return "\n\n".join(evidence_lines) or tr("没有附加证据；不能仅凭图标确定设备型号或物理连接。")

        _bind(self.evidence_box, "setPlainText", evidence_text)
        if not self._retranslating:
            self._update_actions()

    def _annotation_key(self, node: dict) -> str:
        """Choose persistent MAC identity or a session-only node identity."""
        return annotation_key(node, self.report.get("scope", {})) or session_annotation_key(node)

    def apply_annotation(self):
        """Persist a display label/icon without rewriting discovery evidence."""
        node = self._find_node(self.selected_id)
        if not node or node.get("kind") in ("segment", "manual-access-point") or self.busy:
            return
        key = self._annotation_key(node)
        annotation = {"device_type": self.type_combo.currentData()}
        name = self.name_edit.text().strip()
        if name != getattr(self, "_editor_name", "") or node.get("name_source") == "manual":
            annotation["display_name"] = name
        if node.get("kind") in ("device", "gateway") and self.os_version_edit.text().strip():
            annotation["os_version"] = self.os_version_edit.text().strip()
        self.overrides[key] = annotation
        if "display_name" in annotation:
            set_address_name(self.overrides, node, self.report, name)
        self._save_overrides()
        self.report = annotate_report(self.raw_report, self.overrides)
        self._render_report()
        self._log("INFO", f"已更新 {node.get('ip') or node.get('label')} 的显示名称和设备图标。")
        self._invalidate_saved_report()

    def reset_annotation(self):
        """Remove a manual choice and reapply evidence-based presentation defaults."""
        node = self._find_node(self.selected_id)
        if not node or node.get("kind") in ("segment", "manual-access-point") or self.busy:
            return
        set_address_name(self.overrides, node, self.report, "")
        self.overrides.pop(self._annotation_key(node), None)
        self.overrides.pop(session_annotation_key(node), None)
        for group in ("devices", "nodes"):
            for original in self.raw_report.get(group, []):
                if original.get("id") == node.get("id"):
                    for field in ("display_name", "display_type", "type_source", "type_reason", "type_confidence", "name_source"):
                        original.pop(field, None)
                    if original.get("os_version_source") == "manual":
                        original.pop("os_version", None)
                        original.pop("os_version_source", None)
        self._save_overrides()
        self.report = annotate_report(self.raw_report, self.overrides)
        self._render_report()
        self._log("INFO", "已移除该设备的手动标注。")
        self._invalidate_saved_report()

    def _save_overrides(self):
        """Save reusable device and address annotations."""
        try:
            self.preferences.set("overrides", {k: v for k, v in self.overrides.items() if not k.startswith("session:")})
            self.preferences.flush()
        except (OSError, ValueError) as exc:
            self.show_error("标注已在当前窗口应用，但保存失败：" + str(exc))

    def _invalidate_saved_report(self):
        """Prevent opening an older export after an on-screen label was edited."""
        self.paths = {}
        self._update_actions()
        _bind(self.statusBar(), "showMessage", "标注已更新 · 导出报告可保存当前显示内容")

    def _search_changed(self, query):
        """Search every result view with the same plain text query."""
        self.graph.set_search(query)
        self.access_view.set_search(query)
        self.device_proxy.setFilterFixedString(query)
        self.flow_proxy.setFilterFixedString(query)

    def _access_node_selected(self, node_id):
        """Restore normal details when a manually added node is removed."""
        if node_id:
            self.select_node(node_id)
        elif self.selected_id and not self._find_node(self.selected_id):
            self.selected_id = None
            self._render_report()

    def _table_clicked(self, index):
        """Connect a sorted/filtered device row to its graph node and details."""
        if self._retranslating or not index.isValid():
            return
        source = self.device_proxy.mapToSource(index)
        if not source.isValid() or not 0 <= source.row() < len(self.device_model.records):
            return
        node = self.device_model.records[source.row()]
        self.select_node(node["id"])
        self.graph.select_node(node["id"])

    def _choose_path(self, title: str, filters="", initial="", *, save=False, directory=False) -> str:
        """Use a keyboard-accessible Qt chooser in the app's selected language."""
        dialog = _FileDialog(self)
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave if save else QFileDialog.AcceptMode.AcceptOpen)
        dialog.setFileMode(QFileDialog.FileMode.Directory if directory else
                           QFileDialog.FileMode.AnyFile if save else QFileDialog.FileMode.ExistingFile)
        if directory:
            dialog.setOption(QFileDialog.Option.ShowDirsOnly, True)
        _bind(dialog, "setWindowTitle", title)
        for key, source in ((QFileDialog.DialogLabel.LookIn, "位置"),
                            (QFileDialog.DialogLabel.FileName, "目录" if directory else "文件名"),
                            (QFileDialog.DialogLabel.FileType, "文件类型"),
                            (QFileDialog.DialogLabel.Accept, "选择目录" if directory else "保存" if save else "打开"),
                            (QFileDialog.DialogLabel.Reject, "取消")):
            _bind(dialog, "setLabelText", source, key)
        if filters:
            _bind(dialog, "setNameFilter", filters)
        if initial:
            if directory:
                dialog.setDirectory(initial)
            else:
                dialog.selectFile(initial)
        _input_heights(dialog)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                files = dialog.selectedFiles()
                return files[0] if files else ""
            return ""
        finally:
            dialog.deleteLater()

    def import_report(self):
        """Open a validated saved JSON report as a historical snapshot."""
        if self.busy:
            return
        name = self._choose_path("打开网络报告", "网络报告 (*.json)")
        if name:
            self.start_job({"kind": "load-report", "report_path": name})

    def import_pcap(self):
        """Choose a capture and gather explicit historical context before parsing."""
        if self.busy:
            return
        name = self._choose_path("导入抓包文件", "抓包文件 (*.pcap *.pcapng *.cap);;所有文件 (*)")
        if not name:
            return
        dialog = CaptureContextDialog(self.interface_combo.currentData(), self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.start_job({"kind": "import-pcap", "pcap_path": name,
                            "local_ip": dialog.local_ip.text().strip(), "cidr": dialog.cidr.text().strip(),
                            "gateway": dialog.gateway.text().strip() or None,
                            "seconds": self.seconds.value(), "packet_limit": self.packet_limit.value()})

    def export_report(self):
        """Write the visible report and annotations through the background service."""
        if self.busy or not self.report:
            return
        directory = self._choose_path("选择报告保存目录", initial=str(Path.home()), directory=True)
        if directory:
            self.start_job({"kind": "export", "report": self.report, "output_dir": directory})

    def export_graph(self, kind: str):
        """Export the actual current graphical scene into a shareable image/vector."""
        if not self.report or self.busy:
            return
        name = self._choose_path("导出拓扑图", lambda: tr("{kind} 文件 (*.{extension})",
                                 kind=kind.upper(), extension=kind), f"JobsNetScoper-topology.{kind}", save=True)
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() != "." + kind:
            path = path.with_suffix("." + kind)
        try:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            if kind == "svg":
                self.graph.export_svg(path)
            else:
                self.graph.export_png(path)
            self._log("SUCCESS", "拓扑图已导出：" + str(path))
        except Exception as exc:
            self.show_error("导出失败：" + str(exc))
        finally:
            QApplication.restoreOverrideCursor()

    def open_html(self):
        """Open the newest unchanged local HTML report, if one exists."""
        filename = self.paths.get("html")
        if filename and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(filename))):
            self.show_error("无法打开默认浏览器。报告位置：" + str(filename))

    def open_output_folder(self):
        """Reveal current output files through the platform's normal file manager."""
        path = Path(self.paths["html"]).parent if self.paths.get("html") else self.log_path.parent.parent
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self._log("WARN", "无法打开文件管理器；目录：" + str(path))

    def _set_banner(self, message, severity="normal"):
        """Show a persistent inline result or recovery message with themed severity."""
        _bind(self.banner, "setText", message)
        self.banner.setProperty("severity", severity)
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)

    def show_error(self, message: str):
        """Surface task failures in both the workspace and the scrollable terminal."""
        self._set_banner(str(message), "error")
        self._log("ERROR", str(message))

    def _log(self, level: str, message: str):
        """Send a readable message to the terminal and rotating session log."""
        self.logs.append(level, message)
        numeric = logging.ERROR if level == "ERROR" else logging.WARNING if level in ("WARN", "WARNING") else logging.INFO
        self.session_logger.log(numeric, message)

    def _restore_layout(self):
        """Restore prior window/splitter sizes only when valid saved bytes exist."""
        for key, restore in (("geometry", self.restoreGeometry), ("main_splitter", self.main_splitter.restoreState),
                             ("work_splitter", self.work_splitter.restoreState)):
            value = self.preferences.get(key)
            if isinstance(value, str) and len(value) < 12000:
                try:
                    restore(QByteArray.fromBase64(value.encode("ascii")))
                except (ValueError, UnicodeError, TypeError):
                    pass
        if self._logging_error:
            self.show_error("日志文件不可写，界面日志仍可使用：" + self._logging_error)

    def resizeEvent(self, event):
        """Give short windows a real canvas viewport instead of clipping its minimum."""
        super().resizeEvent(event)
        if hasattr(self, "graph_legend"):
            compact = self.height() < 880
            if getattr(self, "_compact", None) != compact:
                self._compact = compact
                self.brand_subtitle.setVisible(not compact)
                self.content_heading.setVisible(not compact)
                self.banner.set_compact(compact)
                self.graph.setMinimumHeight(120 if compact else 160)
                self._update_graph_tools()
                QTimer.singleShot(0, self.graph.fit_graph)

    def _update_graph_tools(self, *_args):
        """Keep canvas-only actions out of the access topology view."""
        access_visible = self.tabs.currentWidget() is self.access_view
        for control in self.graph_tools:
            control.setVisible(not access_visible)
        show_explanation = not access_visible and not getattr(self, "_compact", False)
        self.graph_legend.setVisible(show_explanation)
        self.graph_help.setVisible(show_explanation)

    def about(self):
        """Explain application identity and concrete discovery limits in-app."""
        dialog = _MessageDialog(self)
        dialog.setIcon(QMessageBox.Icon.Information)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setStandardButtons(QMessageBox.StandardButton.Ok)
        _bind(dialog, "setWindowTitle", "关于 JobsNetScoper")
        _bind(dialog, "setText", lambda: f"JobsNetScoper {__version__}\n\n"
              + tr("Python / PySide6 桌面网络发现工具。") + "\n"
              + tr("图标表示已知角色、明确线索或手动标注；未知类型保持未知。") + "\n"
              + tr("逻辑网段与通信关系不等于交换机物理接线。") + "\n\n"
              + tr("实时嗅探需要 Scapy 与系统抓包权限；Windows 还需 Npcap。") + "\n"
              + tr("日志：{path}", path=self.log_path))
        _bind(dialog.button(QMessageBox.StandardButton.Ok), "setText", "确定")
        dialog.exec()
        dialog.deleteLater()

    def closeEvent(self, event):
        """Stop cooperatively before destruction; never destroy a running QThread."""
        if self.busy and self._job_kind == "repair-capture":
            self._set_banner("系统授权正在进行，请先在 macOS 授权窗口完成或取消。", "warning")
            event.ignore()
            return
        if self.busy:
            if self._close_after_job:
                event.ignore()
                return
            dialog = _MessageDialog(self)
            dialog.setIcon(QMessageBox.Icon.Question)
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            dialog.setDefaultButton(QMessageBox.StandardButton.No)
            _bind(dialog, "setWindowTitle", "任务仍在运行")
            _bind(dialog, "setText", "是否停止当前任务并在保存已有结果后退出？")
            _bind(dialog.button(QMessageBox.StandardButton.Yes), "setText", "是")
            _bind(dialog.button(QMessageBox.StandardButton.No), "setText", "否")
            answer = dialog.exec()
            dialog.deleteLater()
            if answer == QMessageBox.StandardButton.Yes:
                self._close_after_job = True
                self.cancel_job()
            event.ignore()
            return
        try:
            self.preferences.set("geometry", bytes(self.saveGeometry().toBase64()).decode("ascii"))
            self.preferences.set("main_splitter", bytes(self.main_splitter.saveState().toBase64()).decode("ascii"))
            self.preferences.set("work_splitter", bytes(self.work_splitter.saveState().toBase64()).decode("ascii"))
            self.preferences.flush()
        except OSError:
            pass
        for handler in list(self.session_logger.handlers):
            handler.close()
            self.session_logger.removeHandler(handler)
        event.accept()
