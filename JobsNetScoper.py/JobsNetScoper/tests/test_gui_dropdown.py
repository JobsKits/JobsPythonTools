"""Real Qt events for anchored, fully visible header choice panels."""

import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPixmap, QWheelEvent
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QPushButton, QWidget

from netscope.gui.dropdown import AnimatedHeaderCombo
from netscope.gui.theme import DARK, LIGHT, stylesheet


class HeaderDropdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.app.setStyleSheet(stylesheet(LIGHT))
        self.window = QWidget()
        self.window.setGeometry(30, 30, 680, 620)
        self.combo = AnimatedHeaderCombo(self.window)
        self.combo.setProperty("headerChoice", True)
        self.combo.setAccessibleName("Theme")
        for text, key in (("跟随系统", "system"), ("白天", "light"), ("黑夜", "dark")):
            self.combo.addItem(text, key)
        font = QFont(self.app.font())
        font.setPixelSize(18)
        self.combo.setFont(font)
        self.combo.setGeometry(80, 25, self.combo.ideal_width(112, include_all=True), 42)
        self.outside = QPushButton("Outside", self.window)
        self.outside.setGeometry(400, 350, 100, 40)
        self.window.show()
        self.window.activateWindow()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def opened(self):
        self.combo.showPopup()
        self.wait_phase("open")

    def wait_phase(self, phase, combo=None):
        combo = combo or self.combo
        deadline = time.monotonic() + 1.2
        while combo.popup_phase != phase and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertEqual(phase, combo.popup_phase)

    def closed(self):
        self.wait_phase("closed")
        self.assertFalse(self.combo.popup.isVisible())

    def test_theme_starts_below_button_and_all_three_rows_are_visible(self):
        self.combo.setCurrentIndex(1)
        self.opened()
        anchor = self.combo.mapToGlobal(QPoint(0, self.combo.height() + self.combo.POPUP_GAP))
        self.assertEqual(anchor.y(), self.combo.popup.y())
        view = self.combo.popup.view
        self.assertEqual(Qt.ScrollBarPolicy.ScrollBarAlwaysOff, view.verticalScrollBarPolicy())
        self.assertEqual(0, view.verticalScrollBar().maximum())
        for row in range(3):
            bounds = view.visualRect(self.combo.model().index(row, 0))
            self.assertTrue(view.viewport().rect().contains(bounds), (row, bounds, view.viewport().rect()))

    def test_open_and_close_reveal_from_same_top_without_resizing_text_rows(self):
        self.combo.showPopup()
        QTest.qWait(45)
        panel = self.combo.popup
        top, target, row = panel.y(), panel._target.height(), self.combo.row_height()
        intermediate = panel.height()
        self.assertGreater(intermediate, 1)
        self.assertLess(intermediate, target)
        self.assertEqual(row, panel.view.sizeHintForRow(0))
        QTest.qWait(170)
        self.assertEqual(target, panel.height())
        self.combo.hidePopup()
        QTest.qWait(90)
        self.assertTrue(panel.isVisible())
        self.assertEqual(top, panel.y())
        self.assertLess(panel.height(), target)
        self.assertEqual(row, panel.view.sizeHintForRow(0))
        self.closed()

    def test_mouse_choice_commits_only_once_after_animated_close(self):
        changed = QSignalSpy(self.combo.currentIndexChanged)
        activated = QSignalSpy(self.combo.activated)
        self.opened()
        view = self.combo.popup.view
        index = self.combo.model().index(2, 0)
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=view.visualRect(index).center())
        self.assertEqual("closing", self.combo.popup_phase)
        self.assertEqual(0, changed.count())
        # The user's next action may arrive before the 180ms animation ends.
        QTest.mouseClick(self.outside, Qt.MouseButton.LeftButton)
        self.closed()
        self.assertEqual("dark", self.combo.currentData())
        self.assertEqual(1, changed.count())
        self.assertEqual(1, activated.count())
        self.assertEqual([2], activated.at(0))

    def test_keyboard_navigation_escape_and_enter(self):
        self.combo.setFocus()
        QTest.keyClick(self.combo, Qt.Key.Key_Down)
        self.wait_phase("open")
        QTest.keyClick(self.combo, Qt.Key.Key_End)
        self.assertEqual(2, self.combo.popup.view.currentIndex().row())
        self.assertEqual(0, self.combo.currentIndex())
        QTest.keyClick(self.combo, Qt.Key.Key_Escape)
        self.closed()
        self.assertEqual(0, self.combo.currentIndex())
        QTest.keyClick(self.combo, Qt.Key.Key_Space)
        self.wait_phase("open")
        QTest.keyClick(self.combo, Qt.Key.Key_Down)
        QTest.keyClick(self.combo, Qt.Key.Key_Return)
        self.closed()
        self.assertEqual("light", self.combo.currentData())

    def test_outside_click_animates_close_and_preserves_selected_value(self):
        self.opened()
        clicked = QSignalSpy(self.outside.clicked)
        QTest.mouseClick(self.outside, Qt.MouseButton.LeftButton)
        self.assertEqual("closing", self.combo.popup_phase)
        self.assertTrue(self.combo.popup.isVisible())
        self.closed()
        self.assertEqual(1, clicked.count())
        self.assertEqual("system", self.combo.currentData())

    def test_toggle_can_reverse_close_without_leaving_a_second_panel(self):
        self.opened()
        QTest.mouseClick(self.combo, Qt.MouseButton.LeftButton)
        QTest.qWait(60)
        self.assertEqual("closing", self.combo.popup_phase)
        QTest.mouseClick(self.combo, Qt.MouseButton.LeftButton)
        self.wait_phase("open")
        self.assertEqual(1, len([widget for widget in QApplication.topLevelWidgets()
                                if widget.objectName() == "anchoredChoicePopup" and widget.isVisible()]))

    def test_switching_selectors_keeps_one_panel_and_commits_a_made_choice(self):
        other = AnimatedHeaderCombo(self.window)
        other.setGeometry(300, 25, 150, 42)
        other.addItem("Language", "en")
        other.show()
        self.opened()
        self.combo._activate_row(1)
        self.assertEqual("closing", self.combo.popup_phase)
        other.showPopup()
        self.assertFalse(self.combo.popup.isVisible())
        self.assertEqual("light", self.combo.currentData())
        self.wait_phase("open", other)
        self.assertTrue(other.popup.isVisible())
        self.combo.hidePopup()
        self.closed()

    def test_language_list_shows_every_row_when_screen_has_room(self):
        self.combo.clear()
        for index in range(11):
            self.combo.addItem(f"Language {index}", index)
        with patch.object(self.combo, "_available_geometry", return_value=QRect(0, 0, 1440, 1200)):
            self.opened()
            view = self.combo.popup.view
            self.assertEqual(11, self.combo._visible_rows)
            self.assertEqual(0, view.verticalScrollBar().maximum())
            self.assertTrue(view.viewport().rect().contains(view.visualRect(self.combo.model().index(10, 0))))

    def test_small_screen_fallback_uses_whole_rows_and_stays_below(self):
        self.combo.clear()
        for index in range(11):
            self.combo.addItem(f"Language {index}", index)
        anchor = self.combo.mapToGlobal(QPoint(0, self.combo.height() + self.combo.POPUP_GAP))
        available = QRect(0, 0, 800, anchor.y() + 3 * self.combo.row_height() + 20)
        with patch.object(self.combo, "_available_geometry", return_value=available):
            self.opened()
            self.assertEqual(anchor.y(), self.combo.popup.y())
            self.assertEqual(3, self.combo._visible_rows)
            self.assertGreater(self.combo.popup.view.verticalScrollBar().maximum(), 0)
            self.assertEqual(3 * self.combo.row_height(), self.combo.popup.view.viewport().height())
            QTest.keyClick(self.combo, Qt.Key.Key_End)
            view = self.combo.popup.view
            self.assertTrue(view.viewport().rect().contains(view.visualRect(self.combo.model().index(10, 0))))

    def test_icon_caption_width_and_popup_rows_reserve_flag_space(self):
        pixmap = QPixmap(48, 36)
        pixmap.fill(QColor("#de2910"))
        self.combo.setItemIcon(0, QIcon(pixmap))
        self.combo.setFixedWidth(self.combo.ideal_width(112, include_all=True))
        self.assertGreaterEqual(self.combo.caption_rect().width(), self.combo.caption_content_width())
        self.opened()
        self.assertTrue(self.combo._popup_has_icons)
        self.assertEqual(QSize(24, 18), self.combo.iconSize())
        self.assertGreater(self.combo.popup.width(), self.combo.fontMetrics().horizontalAdvance(self.combo.itemText(0)) + 60)

    def test_scrolling_language_popup_keeps_long_label_and_flag_readable(self):
        self.combo.clear()
        long_label = "Follow system preferences"
        pixmap = QPixmap(48, 36)
        pixmap.fill(QColor("#de2910"))
        for row in range(11):
            self.combo.addItem(QIcon(pixmap), long_label if row == 0 else f"Language {row}", row)
        self.combo.setCurrentIndex(1)
        anchor = self.combo.mapToGlobal(QPoint(0, self.combo.height() + self.combo.POPUP_GAP))
        available = QRect(0, 0, 900, anchor.y() + 3 * self.combo.row_height() + 20)
        with patch.object(self.combo, "_available_geometry", return_value=available):
            self.opened()
            view = self.combo.popup.view
            self.assertGreater(view.verticalScrollBar().maximum(), 0)
            # Actual row interior: 2px row inset, 10px text leading edge and
            # 30px for the current-selection checkmark, plus the flag column.
            text_room = view.visualRect(self.combo.model().index(0, 0)).width() - 44 - 32
            self.assertGreaterEqual(text_room, self.combo.fontMetrics().horizontalAdvance(long_label))

    def test_closed_wheel_does_not_change_theme(self):
        point = QPointF(self.combo.rect().center())
        event = QWheelEvent(point, self.combo.mapToGlobal(point), QPoint(), QPoint(0, -120),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                            Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(self.combo, event)
        self.assertEqual("system", self.combo.currentData())
        self.assertFalse(self.combo.popup_is_open())

    def test_programmatic_theme_change_repaints_without_losing_anchor(self):
        self.opened()
        y = self.combo.popup.y()
        self.combo.set_theme(DARK)
        self.combo.setItemText(0, "Follow system")
        self.app.processEvents()
        self.assertEqual(y, self.combo.popup.y())
        self.assertEqual(DARK["surface"], self.combo._tokens["surface"])
        self.assertEqual("open", self.combo.popup_phase)

    def test_owner_move_reanchors_and_hide_cleans_up_without_pending_commit(self):
        self.opened()
        before = self.combo.popup.pos()
        self.window.move(self.window.pos() + QPoint(20, 30))
        self.app.processEvents()
        self.assertEqual(before + QPoint(20, 30), self.combo.popup.pos())
        self.combo._activate_row(2)
        self.window.hide()
        self.app.processEvents()
        QTest.qWait(210)
        self.assertEqual("closed", self.combo.popup_phase)
        self.assertEqual("system", self.combo.currentData())
        self.assertFalse(self.combo._filter_installed)

    def test_disabled_row_is_skipped_by_keyboard_and_cannot_activate(self):
        self.combo.model().item(1).setEnabled(False)
        self.opened()
        QTest.keyClick(self.combo, Qt.Key.Key_Down)
        self.assertEqual(2, self.combo.popup.view.currentIndex().row())
        self.combo._activate_row(1)
        self.assertEqual("open", self.combo.popup_phase)
        QTest.keyClick(self.combo, Qt.Key.Key_Return)
        self.closed()
        self.assertEqual("dark", self.combo.currentData())

    def test_another_dialog_dismisses_panel_and_receives_its_keyboard_input(self):
        self.opened()
        dialog = QDialog(self.window)
        edit = QLineEdit(dialog)
        edit.setGeometry(10, 10, 180, 40)
        dialog.show()
        dialog.activateWindow()
        edit.setFocus()
        self.app.processEvents()
        QTest.keyClicks(edit, "notes")
        self.assertEqual("notes", edit.text())
        self.closed()
        self.assertEqual("system", self.combo.currentData())
        dialog.close()
        dialog.deleteLater()

    def test_main_window_resize_keeps_popup_under_moved_selector(self):
        from netscope.gui.main import MainWindow
        from netscope.gui.preferences import Preferences
        with tempfile.TemporaryDirectory(prefix="JobsNetScoper-dropdown-") as directory:
            preferences = Preferences(Path(directory) / "config.json")
            preferences.set("language", "zh_CN")
            preferences.set("theme", "light")
            with patch("netscope.gui.main.Path.home", return_value=Path(directory)):
                main = MainWindow(preferences, auto_refresh=False)
            try:
                main.resize(1500, 980)
                main.show()
                main.activateWindow()
                self.app.processEvents()
                combo = main.theme_combo
                # Give the real, resized widgets enough virtual desktop room;
                # this test isolates window resizing from the screen clamp.
                with patch.object(combo, "_available_geometry", return_value=QRect(0, 0, 2200, 1400)):
                    combo.showPopup()
                    self.wait_phase("open", combo)
                    main.resize(1120, 760)
                    self.app.processEvents()
                    QTest.qWait(30)
                    self.assertEqual("open", combo.popup_phase)
                    self.assertEqual(combo.mapToGlobal(QPoint(0, combo.height() + combo.POPUP_GAP)),
                                     combo.popup.pos())
                    for row in range(3):
                        view = combo.popup.view
                        self.assertTrue(view.viewport().rect().contains(view.visualRect(combo.model().index(row, 0))))
                combo.hidePopup()
                self.wait_phase("closed", combo)
                for combo in (main.interface_combo, main.type_combo, main.logs.level):
                    with self.subTest(selector=combo.accessibleName()):
                        combo.setEnabled(True)
                        with patch.object(combo, "_available_geometry", return_value=QRect(0, 0, 2200, 1400)):
                            combo.showPopup()
                            self.wait_phase("open", combo)
                            anchor = combo.mapToGlobal(QPoint(0, combo.height() + combo.POPUP_GAP))
                            self.assertEqual(anchor, combo.popup.pos())
                            self.assertEqual([combo.popup], [
                                widget for widget in self.app.topLevelWidgets()
                                if widget.objectName() == "anchoredChoicePopup" and widget.isVisible()
                            ])
                            combo.hidePopup()
                            self.wait_phase("closed", combo)
            finally:
                main.close()
                main.theme.deleteLater()
                main.deleteLater()
                self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
