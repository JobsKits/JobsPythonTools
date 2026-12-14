"""Exercise both user choices through the capture controller."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jobs_screen_capture.app import CaptureApp, CaptureChoiceDialog
from PySide6.QtCore import QRect, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QLineEdit, QPushButton


class CaptureChoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.settings = QSettings(
            str(Path(workspace.name) / "test.ini"), QSettings.Format.IniFormat
        )
        with patch("jobs_screen_capture.app.QSettings", return_value=self.settings):
            self.controller = CaptureApp(self.app)
        self.controller.change_language("zh-Hans")
        self.addCleanup(self.controller.deleteLater)
        self.region = QRect(24, 26, 70, 45)
        self.screen = self.app.primaryScreen()
        self.image = QImage(70, 45, QImage.Format.Format_RGB32)
        self.image.fill(QColor("#247d63"))

    def test_screenshot_default_can_be_overridden_by_recording(self):
        for label, with_sound in (
            ("录制（带声音）", True),
            ("录制（不带声音）", False),
        ):
            with self.subTest(label=label):
                self.check_recording_choice(label, with_sound)

    def check_recording_choice(self, label, with_sound):
        with TemporaryDirectory() as directory:
            destination = Path(directory).resolve()

            def choose_recording():
                choice = self.controller.choice_dialog
                for button in choice.findChildren(QPushButton):
                    if button.text() == label:
                        button.click()
                        QTimer.singleShot(0, choose_directory)
                        return
                choice.reject()

            def choose_directory():
                dialog = self.controller.directory_dialog
                dialog.path.setText(str(destination))
                QTest.keyClick(dialog.path, Qt.Key.Key_Return)

            with patch.object(self.controller, "begin_countdown") as countdown:
                QTimer.singleShot(0, choose_recording)
                self.controller.region_selected(
                    "screenshot", self.region, self.screen, self.image
                )
                countdown.assert_called_once_with(
                    self.region, self.screen, destination, with_sound=with_sound
                )
            self.assertFalse(self.controller.history)

    def test_recording_default_can_be_overridden_by_screenshot(self):
        def choose_screenshot():
            choice = self.controller.choice_dialog
            for button in choice.findChildren(QPushButton):
                if button.text() == "截图":
                    button.click()
                    return
            choice.reject()

        with patch.object(self.controller, "show_editor") as editor:
            QTimer.singleShot(0, choose_screenshot)
            self.controller.region_selected(
                "recording", self.region, self.screen, self.image
            )
            editor.assert_called_once_with(self.image, self.region)
        self.assertEqual(len(self.controller.history), 1)
        self.assertIsNone(self.controller.directory_dialog)

    def test_enter_uses_preferred_choice_and_escape_cancels(self):
        for mode in ("screenshot", "recording"):
            with self.subTest(mode=mode):
                dialog = CaptureChoiceDialog(mode)
                dialog.show()
                buttons = dialog.findChild(QDialogButtonBox)
                self.assertEqual(
                    buttons.button(QDialogButtonBox.StandardButton.Cancel).text(),
                    "取消",
                )
                QTest.keyClick(dialog, Qt.Key.Key_Return)
                self.assertEqual(dialog.choice, mode)
        with patch.object(self.controller, "show_editor") as editor:
            QTimer.singleShot(
                0,
                lambda: QTest.keyClick(
                    self.controller.choice_dialog, Qt.Key.Key_Escape
                ),
            )
            self.controller.region_selected(
                "recording", self.region, self.screen, self.image
            )
            editor.assert_not_called()
        self.assertIsNone(self.controller.choice_dialog)
        self.assertFalse(self.controller.history)

    def test_recorder_audio_source_is_only_enabled_for_sound(self):
        for with_sound in (False, True):
            with self.subTest(with_sound=with_sound):
                with patch("jobs_screen_capture.app.RegionRecording") as recorder:
                    self.controller.start_recording(
                        self.region, Path("."), with_sound=with_sound
                    )
                    factory = recorder.call_args.kwargs["audio_source_factory"]
                    self.assertEqual(callable(factory), with_sound)
                self.controller.recorder = None

    def test_tray_action_opens_shortcut_settings_and_preserves_fields_on_language_change(
        self,
    ):
        with patch("jobs_screen_capture.app.activate_application"):
            self.controller.shortcut_action.trigger()
            QTest.qWait(170)
            dialog = self.controller.shortcut_dialog
            self.assertIsNotNone(dialog)
            self.assertTrue(dialog.isVisible())
            self.assertEqual(dialog.windowTitle(), "全局快捷键")
            field = dialog.findChild(QLineEdit)
            field.setText("Ctrl+Shift+J")
            self.controller.language_actions["en"].trigger()
            self.assertIs(self.controller.shortcut_dialog, dialog)
            self.assertNotEqual(dialog.windowTitle(), "全局快捷键")
            self.assertEqual(field.text(), "Ctrl+Shift+J")
            self.assertTrue(self.controller.language_actions["en"].isChecked())
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
            self.assertIsNone(self.controller.shortcut_dialog)
            with patch("jobs_screen_capture.app.QSettings", return_value=self.settings):
                reloaded = CaptureApp(self.app)
            self.addCleanup(reloaded.deleteLater)
            self.assertTrue(reloaded.language_actions["en"].isChecked())


if __name__ == "__main__":
    unittest.main()
