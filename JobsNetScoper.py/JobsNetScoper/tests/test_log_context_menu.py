"""Regression coverage for visible, localized log menus and Qt fallback text."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QPoint, Qt, QTimer, QTranslator
    from PySide6.QtGui import QContextMenuEvent, QKeySequence, QTextCursor
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLineEdit, QMenu, QPlainTextEdit
    from netscope.gui import i18n
    from netscope.gui.log_panel import LogPanel
    from netscope.gui.theme import stylesheet, tokens_for
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is optional for CLI-only installations")
class LogContextMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.previous_style = self.app.styleSheet()
        self.panel = LogPanel()
        self.panel.resize(1100, 340)
        self.panel.show()
        self.app.processEvents()

    def tearDown(self):
        self.panel.close()
        self.panel.deleteLater()
        self.app.setStyleSheet(self.previous_style)
        i18n.set_language("zh_CN")
        i18n.apply_language_font(self.app)
        self.app.processEvents()

    def _right_click(self, inspect):
        """Send a right click and the platform context event, then use the popup."""
        observed, failures = [], []

        def visit_popup():
            menu = self.app.activePopupWidget()
            if not isinstance(menu, QMenu):
                return
            observed.append(menu.objectName())
            try:
                inspect(menu)
            except Exception as exc:
                failures.append(exc)
            finally:
                menu.close()

        timer = QTimer(self.panel)
        timer.setSingleShot(True)
        timer.timeout.connect(visit_popup)
        timer.start(0)
        viewport = self.panel.view.viewport()
        point = QPoint(24, 24)
        QTest.mouseClick(viewport, Qt.MouseButton.RightButton, pos=point)
        if not observed:
            # Offscreen Qt does not synthesize the native context-menu event
            # from a mouse release. Deliver the same event the desktop sends.
            timer.start(0)
            event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, point,
                                     viewport.mapToGlobal(point))
            QApplication.sendEvent(viewport, event)
        timer.stop()
        timer.deleteLater()
        self.app.processEvents()
        self.assertEqual(["logContextMenu"], observed)
        if failures:
            raise failures[0]

    def test_right_click_copy_has_text_icons_shortcuts_and_preserves_scrollback(self):
        for number in range(140):
            self.panel.append("INFO", f"raw capture {number:03d} /tmp/用户/trace.pcap " + "payload-metadata " * 15)
        original = list(self.panel.records)
        for language in ("zh_CN", "en", "bo"):
            for appearance in ("light", "dark"):
                with self.subTest(language=language, appearance=appearance):
                    i18n.set_language(language)
                    i18n.apply_language_font(self.app)
                    tokens = tokens_for(appearance)
                    self.app.setStyleSheet(stylesheet(tokens))
                    self.panel.set_theme(tokens)
                    self.panel.retranslate()
                    self.app.processEvents()
                    self.panel.follow.setChecked(False)
                    block = self.panel.view.document().findBlockByNumber(20)
                    cursor = QTextCursor(self.panel.view.document())
                    cursor.setPosition(block.position() + 17)
                    cursor.setPosition(block.position() + 43, QTextCursor.MoveMode.KeepAnchor)
                    self.panel.view.setTextCursor(cursor)
                    self.panel.view.verticalScrollBar().setValue(18)
                    self.panel.view.horizontalScrollBar().setValue(12)
                    selected = self.panel.view.textCursor().selectedText()
                    position = (cursor.anchor(), cursor.position())
                    scroll = (self.panel.view.verticalScrollBar().value(),
                              self.panel.view.horizontalScrollBar().value())

                    def copy_from_menu(menu):
                        actions = [action for action in menu.actions() if not action.isSeparator()]
                        self.assertEqual([i18n.tr("全选"), i18n.tr("删除"), i18n.tr("复制")], [a.text() for a in actions])
                        self.assertTrue(all(not a.icon().isNull() for a in actions))
                        self.assertEqual(QKeySequence(QKeySequence.StandardKey.SelectAll), actions[0].shortcut())
                        self.assertEqual(QKeySequence(QKeySequence.StandardKey.Copy), actions[2].shortcut())
                        self.assertTrue(all(a.isEnabled() for a in actions))
                        QTest.mouseClick(menu, Qt.MouseButton.LeftButton,
                                         pos=menu.actionGeometry(actions[2]).center())

                    self._right_click(copy_from_menu)
                    self.assertEqual(selected, self.app.clipboard().text())
                    cursor = self.panel.view.textCursor()
                    self.assertEqual(position, (cursor.anchor(), cursor.position()))
                    self.assertEqual(scroll, (self.panel.view.verticalScrollBar().value(),
                                              self.panel.view.horizontalScrollBar().value()))
                    self.assertEqual(original, list(self.panel.records))
                    self.assertFalse(self.panel.follow.isChecked())

    def test_select_all_and_copy_use_editor_keyboard_semantics_without_mutating_logs(self):
        raw = "driver output /tmp/用户/unknown.pcap"
        self.panel.append("SUCCESS", "任务完成。")
        self.panel.append("INFO", raw)
        original = list(self.panel.records)
        for language in ("zh_CN", "en", "bo"):
            with self.subTest(language=language):
                i18n.set_language(language)
                i18n.apply_language_font(self.app)
                self.panel.retranslate()
                cursor = self.panel.view.textCursor()
                cursor.clearSelection()
                self.panel.view.setTextCursor(cursor)
                self.app.clipboard().setText("untouched")

                def select_from_menu(menu):
                    actions = [a for a in menu.actions() if not a.isSeparator()]
                    self.assertEqual([True, False, False], [action.isEnabled() for action in actions])
                    QTest.mouseClick(menu, Qt.MouseButton.LeftButton,
                                     pos=menu.actionGeometry(actions[0]).center())

                self._right_click(select_from_menu)
                expected = self.panel.view.toPlainText()
                self.assertEqual(expected, self.panel.view.textCursor().selectedText().replace("\u2029", "\n"))
                self.assertEqual("untouched", self.app.clipboard().text())
                self.panel.view.setFocus()
                QTest.keySequence(self.panel.view, QKeySequence(QKeySequence.StandardKey.Copy))
                self.assertEqual(expected, self.app.clipboard().text())
                cursor = self.panel.view.textCursor()
                cursor.clearSelection()
                self.panel.view.setTextCursor(cursor)
                QTest.keySequence(self.panel.view, QKeySequence(QKeySequence.StandardKey.SelectAll))
                self.assertEqual(expected, self.panel.view.textCursor().selectedText().replace("\u2029", "\n"))
                self.assertEqual(original, list(self.panel.records))
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "raw.log"
            self.panel.save_to(target)
            self.assertEqual("\n".join(self.panel._format(record, localized=False) for record in original) + "\n",
                             target.read_text(encoding="utf-8"))

    def test_empty_log_menu_disables_all_actions(self):
        def inspect(menu):
            actions = [action for action in menu.actions() if not action.isSeparator()]
            self.assertEqual(3, len(actions))
            self.assertTrue(all(action.text().strip() for action in actions))
            self.assertTrue(all(not action.isEnabled() for action in actions))
        self._right_click(inspect)

    def test_delete_selection_removes_only_intersecting_visible_records(self):
        self.panel.append("INFO", "first")
        self.panel.append("WARN", "kept hidden")
        self.panel.append("INFO", "second\ncontinuation")
        self.panel.append("INFO", "third")
        self.panel.level.setCurrentIndex(1)
        document = self.panel.view.document()
        cursor = QTextCursor(document)
        cursor.setPosition(document.findBlockByNumber(2).position() + 1)
        cursor.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
        self.panel.view.setTextCursor(cursor)

        def delete_from_menu(menu):
            action = next(a for a in menu.actions() if a.objectName() == "logDeleteSelection")
            self.assertTrue(action.isEnabled())
            QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(action).center())

        self._right_click(delete_from_menu)
        self.assertEqual(["first", "kept hidden", "third"], [record[2] for record in self.panel.records])
        self.assertIn("first", self.panel.view.toPlainText())
        self.assertIn("third", self.panel.view.toPlainText())
        self.assertNotIn("second", self.panel.view.toPlainText())
        self.assertNotIn("continuation", self.panel.view.toPlainText())
        self.assertFalse(self.panel.view.textCursor().hasSelection())

    def test_unknown_qt_strings_fall_through_and_standard_menus_remain_readable(self):
        class EarlierTranslator(QTranslator):
            def isEmpty(self):
                return False

            def translate(self, context, sourceText, disambiguation=None, n=-1):
                return "Earlier translation" if sourceText == "External label" else None

        earlier = EarlierTranslator(self.app)
        self.app.installTranslator(earlier)
        try:
            for language in ("zh_CN", "en", "bo"):
                with self.subTest(language=language):
                    i18n.set_language(language)
                    i18n.apply_language_font(self.app)
                    self.assertEqual("Earlier translation", QApplication.translate("External", "External label"))
                    self.assertEqual("Untranslated label", QApplication.translate("External", "Untranslated label"))
                    self.assertNotEqual("C", QKeySequence(QKeySequence.StandardKey.Copy).toString())
                    for editor in (QPlainTextEdit("log record"), QLineEdit("search")):
                        editor.setReadOnly(True)
                        menu = editor.createStandardContextMenu()
                        labels = [action.text().split("\t")[0].replace("&", "")
                                  for action in menu.actions() if not action.isSeparator()]
                        self.assertTrue(labels)
                        self.assertTrue(all(label.strip() for label in labels), labels)
                        self.assertIn(i18n.tr("复制"), labels)
                        self.assertIn(i18n.tr("全选"), labels)
                        menu.deleteLater()
                        editor.deleteLater()
        finally:
            self.app.removeTranslator(earlier)
            earlier.deleteLater()


if __name__ == "__main__":
    unittest.main()
