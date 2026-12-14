"""Tray application and screenshot/recording workflows."""

import argparse
from collections import deque
from datetime import datetime
from functools import partial
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryFile

from PySide6.QtCore import (
    QLockFile,
    QObject,
    QPoint,
    QRect,
    QSettings,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import (
    QActionGroup,
    QColor,
    QCursor,
    QDesktopServices,
    QIcon,
    QImage,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
)

from .editor import ImageEditor, ImagePin, animated_clipboard_file, image_from_clipboard
from .i18n import (
    LANGUAGES,
    configure,
    current_language,
    language_changes,
    language_icon,
    set_language,
    tr,
)
from .native import (
    MACOS,
    WINDOWS,
    GlobalShortcuts,
    parse_shortcut,
    screen_permission,
    visible_windows,
)
from .pin_backup import PinBackup
from .recording import Countdown, RegionRecording
from .selection import RegionSelector, capture_region

APP_NAME = "Jobs Screen Capture"
SHORTCUT_NAMES = {1: "截图", 2: "录制（带声音）", 3: "从剪贴板贴图"}
CAPTURE_CHOICES = {
    "screenshot": "截图",
    "recording": "录制（带声音）",
    "recording_silent": "录制（不带声音）",
}
DEFAULT_KEYS = (
    {1: "Ctrl+Cmd+A", 2: "Ctrl+Cmd+S", 3: "Ctrl+Cmd+D"}
    if MACOS
    else {
        1: "Ctrl+Alt+A",
        2: "Ctrl+Alt+S",
        3: "Ctrl+Alt+D",
    }
)
RECORDING_ESCAPE = 4


def tray_icon(recording=False):
    pixmap = QPixmap(88, 88)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if recording:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ef4444"))
        painter.drawEllipse(21, 21, 46, 46)
    else:
        painter.setPen(
            QPen(
                QColor("black") if MACOS else QColor("#12aa95"),
                6,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        for x, y, dx, dy in (
            (14, 14, 1, 1),
            (74, 14, -1, 1),
            (14, 74, 1, -1),
            (74, 74, -1, -1),
        ):
            painter.drawLine(x, y, x + dx * 17, y)
            painter.drawLine(x, y, x, y + dy * 17)
        painter.drawEllipse(34, 34, 20, 20)
    painter.end()
    icon = QIcon(pixmap)
    icon.setIsMask(MACOS and not recording)
    return icon


def center_dialog(dialog, screen):
    dialog.adjustSize()
    if screen is not None:
        dialog.move(screen.availableGeometry().center() - dialog.rect().center())
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()


def activate_application():
    if MACOS:
        from AppKit import NSApplication

        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)


class CaptureChoiceDialog(QDialog):
    def __init__(self, preferred):
        super().__init__()
        self.choice = None
        layout = QVBoxLayout(self)
        self.prompt = QLabel()
        layout.addWidget(self.prompt)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        self.choice_buttons = {}
        for mode in CAPTURE_CHOICES:
            button = buttons.addButton("", QDialogButtonBox.ButtonRole.ActionRole)
            button.clicked.connect(lambda _checked=False, mode=mode: self.choose(mode))
            self.choice_buttons[mode] = button
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.retranslate()
        default = self.choice_buttons[preferred]
        default.setDefault(True)
        default.setFocus()

    def choose(self, mode):
        self.choice = mode
        self.accept()

    def retranslate(self):
        self.setWindowTitle(tr("选区用途"))
        self.prompt.setText(tr("选择选区用途。"))
        self.cancel_button.setText(tr("取消"))
        for mode, button in self.choice_buttons.items():
            button.setText(tr(CAPTURE_CHOICES[mode]))


def system_audio_source(on_samples, on_error, *, region):
    if MACOS:
        from .macos_audio import MacAudioSource

        return MacAudioSource(on_samples, on_error, region=region)
    from .windows_audio import WindowsAudioSource

    return WindowsAudioSource(on_samples, on_error)


class DirectoryDialog(QDialog):
    def __init__(self, screen):
        super().__init__()
        self.setMinimumWidth(510)
        self.screen = screen
        self.directory = None
        self.desktop = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DesktopLocation
        )
        self.path = QLineEdit()
        self.path.setPlaceholderText(self.desktop)
        self.browse_button = QPushButton()
        self.browse_button.setAutoDefault(False)
        self.browse_button.clicked.connect(self.browse)
        path_row = QHBoxLayout()
        path_row.addWidget(self.path, 1)
        path_row.addWidget(self.browse_button)
        layout = QVBoxLayout(self)
        self.prompt = QLabel()
        self.prompt.setWordWrap(True)
        layout.addWidget(self.prompt)
        layout.addLayout(path_row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.start_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        self.start_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.retranslate()
        self.path.setFocus()

    def retranslate(self):
        self.setWindowTitle(tr("录屏保存位置"))
        self.path.setAccessibleName(tr("录屏保存目录"))
        self.browse_button.setText(tr("浏览…"))
        self.prompt.setText(tr("输入保存目录，直接按回车保存到系统桌面。"))
        self.start_button.setText(tr("开始倒计时"))
        self.cancel_button.setText(tr("取消"))

    def browse(self):
        directory = QFileDialog.getExistingDirectory(
            self,
            tr("选择录屏保存目录"),
            self.path.text().strip() or self.desktop,
        )
        if directory:
            self.path.setText(directory)

    def accept(self):
        value = self.path.text().strip() or self.desktop
        if not value:
            QMessageBox.warning(
                self, APP_NAME, tr("找不到系统桌面。请手动选择一个目录。")
            )
            return
        try:
            directory = Path(value).expanduser()
            if not directory.is_absolute() or not directory.is_dir():
                raise ValueError(tr("请选择一个已存在的绝对路径。"))
            with TemporaryFile(dir=directory):
                pass
        except (OSError, RuntimeError, ValueError) as error:
            QMessageBox.warning(self, tr("无法使用这个目录"), str(error))
            return
        self.directory = directory
        super().accept()


class CaptureApp(QObject):
    def __init__(self, app, state=None):
        super().__init__(app)
        self.app = app
        self.settings = QSettings()
        configure(self.settings)
        self.selection = None
        self.choice_dialog = None
        self.directory_dialog = None
        self.countdown = None
        self.recorder = None
        self.editors = set()
        self.pins = {}
        self.hidden_pins = set()
        self.pin_group = "默认"
        self.pin_groups = {self.pin_group}
        self.pin_backup = PinBackup(state / "贴图备份") if state is not None else None
        self.history = deque(maxlen=20)
        self.keys = {}
        self.registered = set()
        self.hotkeys = None
        self.shortcut_dialog = None
        self.shortcut_translation = None
        self.recording_escape = False
        self.quit_pending = False
        self.warning = None
        self.tray = QSystemTrayIcon(tray_icon(), self)
        self.tray.setToolTip(APP_NAME)
        self.menu = QMenu()
        self.menu_translations = []
        self.capture_action = self.menu.addAction(
            tr("截图"),
            lambda: QTimer.singleShot(120, lambda: self.select("screenshot")),
        )
        self.record_action = self.menu.addAction(
            tr("录制（带声音）"),
            lambda: QTimer.singleShot(120, self.toggle_recording),
        )
        self.stop_action = self.menu.addAction(
            tr("停止录屏并保存"), self.stop_recording
        )
        self.stop_action.setVisible(False)
        self.menu.addSeparator()
        self.paste_action = self.menu.addAction(tr("从剪贴板贴图"), self.paste)
        self.pin_menu = self.localized_menu(self.menu, "屏幕贴图")
        self.localized_action(self.pin_menu, "显示当前组贴图", self.show_pins)
        self.localized_action(self.pin_menu, "隐藏当前组贴图", self.hide_pins)
        self.localized_action(self.pin_menu, "关闭当前组贴图", self.close_pins)
        self.pin_menu.addSeparator()
        self.group_menu = self.localized_menu(self.pin_menu, "切换贴图组")
        self.group_menu.aboutToShow.connect(self.build_group_menu)
        self.localized_action(self.pin_menu, "新建贴图组…", self.create_pin_group)
        if self.pin_backup is not None:
            self.backup_action = self.localized_action(self.pin_menu, "退出时保留贴图")
            self.backup_action.setCheckable(True)
            self.backup_action.setChecked(
                self.settings.value("pins/backup", False, type=bool)
            )
            self.backup_action.toggled.connect(self.change_backup)
        self.history_menu = self.localized_menu(self.menu, "截图历史")
        self.history_menu.aboutToShow.connect(self.build_history_menu)
        self.menu.addSeparator()
        self.shortcut_action = self.localized_action(
            self.menu,
            "快捷键设置…",
            lambda: QTimer.singleShot(120, self.edit_shortcuts),
        )
        self.language_menu = self.localized_menu(self.menu, "语言")
        self.language_choices = QActionGroup(self.language_menu)
        self.language_actions = {}
        for code, label in LANGUAGES:
            action = self.language_menu.addAction(language_icon(code), label)
            action.setCheckable(True)
            action.triggered.connect(
                lambda _checked=False, code=code: self.change_language(code)
            )
            self.language_choices.addAction(action)
            self.language_actions[code] = action
        self.localized_action(self.menu, "退出", self.quit)
        self.menu.aboutToShow.connect(self.refresh_language)
        language_changes().connect(self.apply_language)
        self.refresh_language()
        self.tray.setContextMenu(self.menu)
        self.app.aboutToQuit.connect(self.cleanup_shortcuts)

    def localized_action(self, menu, source, handler=None):
        action = menu.addAction(tr(source))
        if handler is not None:
            action.triggered.connect(handler)
        self.menu_translations.append((action.setText, source))
        return action

    def localized_menu(self, menu, source):
        submenu = menu.addMenu(tr(source))
        self.menu_translations.append((submenu.setTitle, source))
        return submenu

    def change_language(self, code):
        set_language(code)

    def apply_language(self):
        self.refresh_language()
        for dialog in (self.choice_dialog, self.directory_dialog):
            if dialog is not None:
                dialog.retranslate()
        if self.shortcut_translation is not None:
            self.shortcut_translation()

    def refresh_language(self):
        for setter, source in self.menu_translations:
            setter(tr(source))
        if system := self.language_actions.get("system"):
            system.setText(tr("跟随系统"))
        self.language_actions[current_language()].setChecked(True)
        self.stop_action.setText(
            tr("停止录屏并保存") + ("   Esc" if self.recording_escape else "")
        )
        if self.recorder is not None:
            state = "正在录屏" if self.stop_action.isEnabled() else "正在保存"
            self.tray.setToolTip(f"{APP_NAME} · {tr(state)}")
        self.refresh_actions()

    def start(self):
        self.tray.show()
        try:
            self.hotkeys = GlobalShortcuts(
                self.app,
                {
                    1: lambda: self.select("screenshot"),
                    2: self.toggle_recording,
                    3: self.paste,
                    RECORDING_ESCAPE: self.stop_recording,
                },
            )
        except (OSError, RuntimeError, AttributeError) as error:
            self.notify("无法初始化全局快捷键", str(error))
        for identifier, default in DEFAULT_KEYS.items():
            saved = self.settings.value(f"shortcuts/{identifier}", default, type=str)
            try:
                shortcut, _, _ = parse_shortcut(saved)
            except ValueError:
                shortcut = default
            self.keys[identifier] = shortcut
            if self.hotkeys and self.hotkeys.register(identifier, shortcut):
                self.registered.add(identifier)
        self.refresh_actions()
        unavailable = [
            f"{tr(SHORTCUT_NAMES[key])}（{self.keys[key]}）"
            for key in self.keys.keys() - self.registered
        ]
        if unavailable:
            self.notify(
                "全局快捷键不可用",
                tr(
                    "{shortcuts}。请在菜单设置中改键，或从菜单启动。",
                    shortcuts="、".join(unavailable),
                ),
            )
        self.restore_pins()

    def notify(self, title, text):
        self.tray.showMessage(
            tr(title), tr(text), QSystemTrayIcon.MessageIcon.Information, 5500
        )

    def error(self, title, text):
        if self.warning is None:
            dialog = QMessageBox(QMessageBox.Icon.Warning, tr(title), tr(text))
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.finished.connect(self.clear_warning)
            self.warning = dialog
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()

    def clear_warning(self):
        self.warning = None

    def cleanup_shortcuts(self):
        if self.hotkeys is not None:
            self.hotkeys.close()
            self.hotkeys = None

    def refresh_actions(self):
        for identifier, action in (
            (1, self.capture_action),
            (2, self.record_action),
            (3, self.paste_action),
        ):
            label = tr(SHORTCUT_NAMES[identifier])
            shortcut = self.keys.get(identifier)
            if shortcut and identifier in self.registered:
                action.setText(f"{label}   {shortcut}")
            else:
                action.setText(label)

    def edit_shortcuts(self):
        if (
            self.selection
            or self.choice_dialog
            or self.directory_dialog
            or self.countdown
            or self.recorder
        ):
            self.notify("全局快捷键", "请先完成当前框选或录制。")
            return
        if self.shortcut_dialog is not None:
            activate_application()
            self.shortcut_dialog.raise_()
            self.shortcut_dialog.activateWindow()
            return
        dialog = QDialog()
        self.shortcut_dialog = dialog
        form = QFormLayout(dialog)
        fields = {}
        for identifier in SHORTCUT_NAMES:
            editor = QLineEdit(self.keys.get(identifier, DEFAULT_KEYS[identifier]))
            fields[identifier] = editor
            label = QLabel()
            label.setBuddy(editor)
            form.addRow(label, editor)
        modifiers = "Ctrl, Alt, Shift, Cmd" if MACOS else "Ctrl, Alt, Shift"
        hint = QLabel()
        hint.setWordWrap(True)
        form.addRow(hint)
        status = QLabel()
        status.setWordWrap(True)
        form.addRow(status)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        form.addRow(buttons)

        def save():
            try:
                proposed = {
                    identifier: parse_shortcut(field.text())[0]
                    for identifier, field in fields.items()
                }
                self.apply_shortcuts(proposed)
            except ValueError as error:
                status.setText(tr(str(error)))
                return
            dialog.accept()

        def restore():
            for identifier, field in fields.items():
                field.setText(DEFAULT_KEYS[identifier])

        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
            restore
        )

        def retranslate():
            dialog.setWindowTitle(tr("全局快捷键"))
            for identifier, field in fields.items():
                form.labelForField(field).setText(tr(SHORTCUT_NAMES[identifier]))
            hint.setText(tr("使用 {modifiers} 和一个字母或数字。", modifiers=modifiers))
            for role, label in (
                (QDialogButtonBox.StandardButton.Save, "保存"),
                (QDialogButtonBox.StandardButton.Cancel, "取消"),
                (QDialogButtonBox.StandardButton.RestoreDefaults, "恢复默认"),
            ):
                buttons.button(role).setText(tr(label))

        self.shortcut_translation = retranslate
        retranslate()
        dialog.finished.connect(lambda _result: self.close_shortcuts(dialog))
        dialog.setMinimumWidth(460)
        activate_application()
        center_dialog(dialog, self.app.screenAt(QCursor.pos()))

    def close_shortcuts(self, dialog):
        self.shortcut_dialog = None
        self.shortcut_translation = None
        dialog.deleteLater()

    def apply_shortcuts(self, proposed):
        if len(set(proposed.values())) != len(proposed):
            raise ValueError("每项功能需要使用不同的快捷键。")
        if self.hotkeys is None:
            raise ValueError("当前桌面会话没有可用的全局快捷键服务。")
        changed = {
            identifier
            for identifier in proposed
            if self.keys[identifier] != proposed[identifier]
        }
        pending = changed | (proposed.keys() - self.registered)
        previous = self.registered & pending
        for identifier in previous:
            self.hotkeys.unregister(identifier)
        self.registered -= previous
        installed = set()
        for identifier in sorted(pending):
            if not self.hotkeys.register(identifier, proposed[identifier]):
                for added in installed:
                    self.hotkeys.unregister(added)
                for restored in previous:
                    if self.hotkeys.register(restored, self.keys[restored]):
                        self.registered.add(restored)
                self.refresh_actions()
                raise ValueError(
                    tr(
                        "{shortcut} 无法注册，可能被其它应用占用。",
                        shortcut=proposed[identifier],
                    )
                )
            installed.add(identifier)
        self.registered |= installed
        self.keys = proposed
        for identifier, key in proposed.items():
            self.settings.setValue(f"shortcuts/{identifier}", key)
        self.settings.sync()
        self.refresh_actions()

    def select(self, mode):
        if any(
            (
                self.selection,
                self.choice_dialog,
                self.directory_dialog,
                self.countdown,
                self.recorder,
                self.shortcut_dialog,
                self.warning,
            )
        ):
            return
        if not screen_permission(request=True):
            self.error(
                "需要屏幕录制权限",
                "请在「系统设置 → 隐私与安全性 → 屏幕与系统音频录制」允许启动本程序的应用，"
                "然后重新启动 Jobs Screen Capture。",
            )
            return
        try:
            selector = RegionSelector(windows=visible_windows())
            self.selection = selector
            selector.selected.connect(
                lambda region, screen, image: self.region_selected(
                    mode, region, screen, image
                )
            )
            selector.cancelled.connect(self.clear_selection)
            selector.start()
        except RuntimeError as error:
            self.clear_selection()
            self.error("无法获取屏幕", str(error))

    def clear_selection(self):
        self.selection = None

    def region_selected(self, mode, region, screen, image):
        self.clear_selection()
        if screen not in self.app.screens():
            screen = self.app.primaryScreen()
        choice = CaptureChoiceDialog(mode)
        self.choice_dialog = choice
        center_dialog(choice, screen)
        accepted = choice.exec() == QDialog.DialogCode.Accepted
        selected_mode = choice.choice
        self.choice_dialog = None
        choice.deleteLater()
        if not accepted or self.quit_pending:
            return
        if selected_mode == "screenshot":
            self.remember_image(image)
            self.show_editor(image, region)
            return
        if selected_mode not in {"recording", "recording_silent"}:
            return
        if screen not in self.app.screens():
            screen = self.app.primaryScreen()
        dialog = DirectoryDialog(screen)
        self.directory_dialog = dialog
        center_dialog(dialog, screen)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        directory = dialog.directory
        self.directory_dialog = None
        dialog.deleteLater()
        if accepted and directory is not None and not self.quit_pending:
            self.begin_countdown(
                region, screen, directory, with_sound=selected_mode == "recording"
            )

    def remember_image(self, image):
        if image.isNull():
            return
        if not self.history or self.history[0][1] != image:
            self.history.appendleft((datetime.now(), QImage(image)))

    def build_history_menu(self):
        self.history_menu.clear()
        if not self.history:
            self.history_menu.addAction(tr("本次会话尚无截图")).setEnabled(False)
            return
        for when, image in self.history:
            thumbnail = image.scaled(
                32,
                32,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.history_menu.addAction(
                QIcon(QPixmap.fromImage(thumbnail)),
                f"{when:%H:%M:%S} · {image.width()} × {image.height()}",
                lambda _checked=False, item=image: self.show_editor(item),
            )
        self.history_menu.addSeparator()
        self.history_menu.addAction(tr("清空本次历史"), self.history.clear)

    def show_editor(self, image, region=None, pin=None):
        editor = ImageEditor(image, editing_pin=pin is not None)
        editor.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.editors.add(editor)
        editor.destroyed.connect(lambda: self.editors.discard(editor))
        editor.committed.connect(self.remember_image)
        editor.saved.connect(self.remember_image)
        editor.pinRequested.connect(
            lambda value: self.add_pin(
                value, region.topLeft() if region is not None else None
            ),
        )
        if pin is not None:
            editor.applyRequested.connect(lambda value: self.apply_pin_edit(pin, value))
        screen = self.app.screenAt(
            region.center() if region is not None else QCursor.pos()
        )
        center_dialog(editor, screen)

    def add_pin(
        self, image, position=None, *, group=None, animation_file=None, state=None
    ):
        if image.isNull():
            return
        pin = ImagePin(image, position, animation_file=animation_file)
        self.pins[pin] = group or self.pin_group
        self.pin_groups.add(self.pins[pin])
        pin.destroyed.connect(lambda: self.remove_pin(pin))
        pin.editRequested.connect(lambda value: self.show_editor(value, pin=pin))
        if state is not None:
            pin.restore_view(state)
        else:
            pin.show()
        return pin

    def remove_pin(self, pin):
        self.pins.pop(pin, None)
        self.hidden_pins.discard(pin)

    def apply_pin_edit(self, pin, image):
        if pin in self.pins:
            pin.replace_image(image)

    def paste(self):
        if (
            self.selection
            or self.choice_dialog
            or self.directory_dialog
            or self.countdown
            or self.recorder
        ):
            return
        image = image_from_clipboard()
        if image.isNull():
            self.notify(
                "剪贴板没有可贴出的内容", "先复制图片、文字、颜色值或图片文件。"
            )
            return
        self.add_pin(image, animation_file=animated_clipboard_file())

    def current_pins(self):
        return [pin for pin, group in self.pins.items() if group == self.pin_group]

    def show_pins(self):
        for pin in self.current_pins():
            pin.set_click_through(False)
            pin.show()

    def hide_pins(self):
        for pin in self.current_pins():
            pin.hide()

    def close_pins(self):
        for pin in self.current_pins():
            pin.close()

    def build_group_menu(self):
        self.group_menu.clear()
        for group in sorted(self.pin_groups):
            action = self.group_menu.addAction(
                tr(group) if group == "默认" else group,
                lambda _checked=False, name=group: self.switch_pin_group(name),
            )
            action.setCheckable(True)
            action.setChecked(group == self.pin_group)

    def create_pin_group(self):
        dialog = QInputDialog()
        dialog.setWindowTitle(tr("新建贴图组"))
        dialog.setLabelText(tr("组名称"))
        dialog.setOkButtonText(tr("确定"))
        dialog.setCancelButtonText(tr("取消"))
        if dialog.exec() == QDialog.DialogCode.Accepted and (
            name := dialog.textValue().strip()
        ):
            self.pin_groups.add(name)
            self.switch_pin_group(name)

    def switch_pin_group(self, group):
        if group == self.pin_group:
            return
        for pin in self.current_pins():
            self.hidden_pins.discard(pin)
            if not pin.isVisible():
                self.hidden_pins.add(pin)
            pin.hide()
        self.pin_group = group
        for pin in self.current_pins():
            if pin not in self.hidden_pins:
                pin.show()

    def change_backup(self, enabled):
        self.settings.setValue("pins/backup", enabled)
        if not enabled:
            try:
                self.pin_backup.clear()
            except OSError as error:
                self.error("无法清除贴图备份", str(error))

    def restore_pins(self):
        if self.pin_backup is None or not self.backup_action.isChecked():
            return
        try:
            entries, group = self.pin_backup.load()
            if isinstance(group, str) and group:
                self.pin_group = group
                self.pin_groups.add(group)
            for image, state in entries:
                x, y = state.pop("position")
                position = QPoint(x, y)
                if self.app.screenAt(position) is None:
                    position = (
                        self.app.primaryScreen().availableGeometry().topLeft()
                        + QPoint(24, 24)
                    )
                state["position"] = position
                state["image"] = image
                entry_group = state.get("group", "默认")
                visible = state.get("visible", True)
                state["visible"] = visible and entry_group == self.pin_group
                pin = self.add_pin(
                    image,
                    group=entry_group,
                    state=state,
                    animation_file=state.get("animation_file"),
                )
                if pin is not None and not visible:
                    self.hidden_pins.add(pin)
        except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
            self.notify("无法恢复部分贴图", str(error))

    def backup_pins(self):
        if self.pin_backup is None or not self.backup_action.isChecked():
            return
        entries = []
        for pin, group in self.pins.items():
            state = pin.snapshot()
            image = state.pop("image")
            position = state["position"]
            state["position"] = [position.x(), position.y()]
            state["group"] = group
            if group != self.pin_group:
                state["visible"] = pin not in self.hidden_pins
            entries.append((image, state))
        self.pin_backup.save(entries, self.pin_group)

    def toggle_recording(self):
        if self.countdown or self.recorder:
            self.stop_recording()
        else:
            self.select("recording")

    def begin_countdown(self, region, screen, directory, *, with_sound):
        escape = self.hotkeys and self.hotkeys.register_escape(RECORDING_ESCAPE)
        self.recording_escape = bool(escape)
        self.stop_action.setText(tr("停止录屏并保存") + ("   Esc" if escape else ""))
        self.stop_action.setVisible(True)
        if not escape:
            self.notify("Esc 快捷键不可用", "录屏可从托盘菜单停止。")
        screen = screen if screen in self.app.screens() else self.app.primaryScreen()
        if screen is None:
            self.end_recording()
            self.error("无法开始录屏", "录屏显示器已断开。")
            return
        countdown = Countdown(screen)
        self.countdown = countdown
        countdown.cancelled.connect(self.countdown_cancelled)
        countdown.finished.connect(
            lambda: self.start_recording(region, directory, with_sound=with_sound)
        )
        countdown.start()

    def countdown_cancelled(self):
        self.clear_countdown()
        self.end_recording()

    def clear_countdown(self):
        countdown = self.countdown
        self.countdown = None
        if countdown is not None:
            countdown.deleteLater()

    def start_recording(self, region, directory, *, with_sound):
        self.clear_countdown()
        self.tray.setIcon(tray_icon(recording=True))
        self.tray.setToolTip(f"{APP_NAME} · {tr('正在录屏')}")
        recorder = RegionRecording(
            QRect(region),
            directory,
            capture_region,
            self,
            live=True,
            audio_source_factory=partial(system_audio_source, region=QRect(region))
            if with_sound
            else None,
        )
        self.recorder = recorder
        recorder.finished.connect(self.recording_finished)
        recorder.failed.connect(self.recording_failed)
        recorder.interrupted.connect(lambda reason: self.notify("录屏已中断", reason))
        recorder.start()

    def stop_recording(self):
        if self.countdown is not None:
            self.countdown.cancel()
        elif self.recorder is not None:
            self.stop_action.setEnabled(False)
            self.tray.setToolTip(f"{APP_NAME} · {tr('正在保存')}")
            self.recorder.stop()

    def recording_finished(self, path):
        self.end_recording()
        if path is not None and not QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(path.parent))
        ):
            self.error("录屏已保存", str(path))

    def recording_failed(self, reason):
        self.end_recording()
        self.error("无法保存录屏", reason)

    def end_recording(self):
        if self.hotkeys:
            self.hotkeys.unregister(RECORDING_ESCAPE)
        self.recording_escape = False
        self.stop_action.setVisible(False)
        self.stop_action.setEnabled(True)
        self.tray.setIcon(tray_icon())
        self.tray.setToolTip(APP_NAME)
        recorder = self.recorder
        self.recorder = None
        if recorder is not None:
            recorder.deleteLater()
        if self.quit_pending:
            QTimer.singleShot(0, self.app.quit)

    def quit(self):
        try:
            self.backup_pins()
        except (OSError, ValueError, TypeError) as error:
            self.error("无法备份贴图", str(error))
            return
        self.quit_pending = True
        if self.recorder is not None or self.countdown is not None:
            self.stop_recording()
        else:
            self.app.quit()

    def activate(self, command):
        if command == "screenshot":
            self.select("screenshot")
        elif command == "record":
            self.select("recording")
        elif (
            dialog := self.shortcut_dialog
            or self.choice_dialog
            or self.directory_dialog
        ):
            activate_application()
            dialog.raise_()
            dialog.activateWindow()
        elif not (self.selection or self.countdown or self.recorder):
            self.menu.popup(QCursor.pos())


def connect_existing(name, command):
    socket = QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(350):
        return False
    socket.write(command.encode("ascii") + b"\n")
    socket.flush()
    if socket.bytesToWrite():
        socket.waitForBytesWritten(350)
    socket.disconnectFromServer()
    return True


def listen_for_launches(name, controller):
    server = QLocalServer(controller)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    QLocalServer.removeServer(name)
    if not server.listen(name):
        raise RuntimeError(server.errorString())

    def accept_connections():
        while server.hasPendingConnections():
            socket = server.nextPendingConnection()

            def read_message(connection=socket):
                if connection.canReadLine():
                    line = bytes(connection.readLine(32)).strip()
                    if line in {b"screenshot", b"record", b"menu"}:
                        controller.activate(line.decode("ascii"))
                    connection.disconnectFromServer()

            socket.readyRead.connect(read_message)
            socket.disconnected.connect(socket.deleteLater)
            QTimer.singleShot(1000, socket, socket.disconnectFromServer)
            read_message()

    server.newConnection.connect(accept_connections)
    return server


def main():
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument(
        "command", choices=("menu", "screenshot", "record"), nargs="?", default="menu"
    )
    args = parser.parse_args()
    app = QApplication([APP_NAME])
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationName("JobsScreenCapture")
    app.setOrganizationName("JobsKits")
    app.setOrganizationDomain("jobskits")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
    if not (MACOS or WINDOWS):
        QMessageBox.warning(None, APP_NAME, "请在 MacOS 或 WindowsOS 桌面会话运行。")
        return 2
    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.warning(None, APP_NAME, "当前桌面会话无法使用系统托盘。")
        return 2
    state = Path(
        QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation
        )
    )
    try:
        state.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        QMessageBox.warning(None, APP_NAME, str(error))
        return 2
    lock = QLockFile(str(state / "session.lock"))
    lock.setStaleLockTime(0)
    user_id = sha256(str(state).encode("utf-8")).hexdigest()[:18]
    name = f"jobs-capture-{user_id}"
    if not lock.tryLock(0):
        if connect_existing(name, args.command):
            return 0
        QMessageBox.warning(None, APP_NAME, "已有一个实例正在启动或退出。")
        return 1
    controller = CaptureApp(app, state)
    try:
        server = listen_for_launches(name, controller)
        controller.start()
        if args.command != "menu":
            QTimer.singleShot(250, lambda: controller.activate(args.command))
        return app.exec()
    finally:
        if "server" in locals():
            server.close()
        lock.unlock()
