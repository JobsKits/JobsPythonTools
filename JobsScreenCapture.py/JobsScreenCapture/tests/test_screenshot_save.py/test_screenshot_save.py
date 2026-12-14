"""Exercise screenshot saving through the editor's Save action."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jobs_screen_capture.editor import ImageEditor, ImagePin
from jobs_screen_capture.i18n import set_language, tr
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QAction, QColor, QImage
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QComboBox, QFileDialog, QMessageBox
from shiboken6 import isValid


class ScreenshotSaveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        set_language("zh-Hans")

    def open_editor(self, *, editing_pin=False):
        image = QImage(36, 28, QImage.Format.Format_RGB32)
        image.fill(QColor("#247d63"))
        editor = ImageEditor(image, editing_pin=editing_pin)
        editor.show()
        save = next(
            action
            for action in editor.findChildren(QAction)
            if action.text() == "保存…"
        )

        def close_editor():
            if isValid(editor):
                editor.close()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

        self.addCleanup(close_editor)
        return editor, save

    def test_successful_save_writes_png_emits_image_and_closes_editor(self):
        editor, save = self.open_editor()
        saved = QSignalSpy(editor.saved)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "截图 样例.png"
            with patch.object(
                QFileDialog, "getSaveFileName", return_value=(str(target), "PNG")
            ):
                save.trigger()
            actual = QImage(str(target))
        self.assertEqual(saved.count(), 1)
        self.assertEqual(actual, saved.at(0)[0])
        self.assertFalse(editor.isVisible())

    def test_cancelled_or_failed_save_keeps_editor_open(self):
        editor, save = self.open_editor()
        saved = QSignalSpy(editor.saved)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "missing" / "test.png"
            with (
                patch.object(
                    QFileDialog,
                    "getSaveFileName",
                    side_effect=[("", ""), (str(target), "PNG")],
                ),
                patch.object(QMessageBox, "warning") as warning,
            ):
                save.trigger()
                self.assertTrue(editor.isVisible())
                warning.assert_not_called()
                save.trigger()
                self.assertTrue(editor.isVisible())
                warning.assert_called_once()
        self.assertEqual(saved.count(), 0)

    def test_saving_a_pin_copy_keeps_its_editor_open(self):
        editor, save = self.open_editor(editing_pin=True)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "贴图.png"
            with patch.object(
                QFileDialog, "getSaveFileName", return_value=(str(target), "PNG")
            ):
                save.trigger()
            self.assertTrue(target.exists())
        self.assertTrue(editor.isVisible())

    def test_language_changes_keep_the_open_editor_and_jpeg_filter(self):
        editor, save = self.open_editor()
        pin = ImagePin(editor.canvas.image)
        self.addCleanup(pin.close)
        tools = editor.findChild(QComboBox)
        tools.setCurrentIndex(tools.findData("line"))
        self.addCleanup(set_language, "zh-Hans")
        set_language("en")
        self.assertTrue(editor.isVisible())
        self.assertEqual(editor.canvas.tool, "line")
        self.assertNotEqual(save.text(), "保存…")
        self.assertEqual(save.text(), tr("保存…"))
        self.assertNotEqual(pin.accessibleName(), "屏幕贴图")
        self.assertEqual(pin.accessibleName(), tr("屏幕贴图"))
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "test"
            selected_filter = f"{tr('JPEG 图片')} (*.jpg *.jpeg)"
            with patch.object(
                QFileDialog,
                "getSaveFileName",
                return_value=(str(target), selected_filter),
            ):
                save.trigger()
            self.assertTrue(target.with_suffix(".jpg").is_file())


if __name__ == "__main__":
    unittest.main()
