"""Actual Qt tooltip events, screen placement, localization and input behavior."""
from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
    from PySide6.QtGui import QHelpEvent, QWheelEvent
    from PySide6.QtTest import QSignalSpy, QTest
    from PySide6.QtWidgets import (QApplication, QGraphicsScene, QGraphicsView,
                                   QPushButton, QToolTip, QWidget)
    from netscope.gui import i18n
    from netscope.gui.theme import stylesheet, tokens_for
    from netscope.gui.tooltips import install_tooltips
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is optional for CLI-only installations")
class TooltipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.previous_style = self.app.styleSheet()
        self.window = QWidget()
        self.window.setGeometry(40, 40, 620, 380)
        self.button = QPushButton("Capture", self.window)
        self.button.setGeometry(130, 120, 140, 42)
        self.button.setToolTip("Capture visible traffic")
        self.window.show()
        self.app.processEvents()
        self.manager = install_tooltips(self.window)

    def tearDown(self):
        self.manager.hide()
        self.window.close()
        self.window.deleteLater()
        QToolTip.hideText()
        self.app.setStyleSheet(self.previous_style)
        i18n.set_language("zh_CN")
        i18n.apply_language_font(self.app)
        self.app.processEvents()

    def _hover(self, widget=None):
        widget = widget or self.button
        point = widget.rect().center()
        QTest.mouseMove(widget, point)
        event = QHelpEvent(QEvent.Type.ToolTip, point, widget.mapToGlobal(point))
        QApplication.sendEvent(widget, event)
        self.app.processEvents()
        return event

    def test_localized_bubble_points_at_button_with_close_gap_and_theme(self):
        self.assertIs(self.manager, install_tooltips(self.window))
        for language in ("zh_CN", "en", "bo"):
            for mode in ("light", "dark"):
                with self.subTest(language=language, mode=mode):
                    i18n.set_language(language)
                    i18n.apply_language_font(self.app)
                    tokens = tokens_for(mode)
                    self.app.setStyleSheet(stylesheet(tokens))
                    self.manager.set_theme(tokens)
                    source = "被动嗅探本接口可见流量"
                    text = i18n.tr(source)
                    self.button.setToolTip(text)
                    self._hover()
                    bubble = self.manager.bubble
                    self.assertTrue(bubble.isVisible())
                    self.assertEqual(text, bubble.document.toPlainText())
                    self.assertEqual(text, bubble.accessibleName())
                    self.assertEqual(text, self.button.toolTip())
                    self.assertEqual(self.window.font(), bubble.document.defaultFont())
                    anchor = QRect(self.button.mapToGlobal(QPoint()), self.button.size())
                    self.assertEqual(anchor, bubble.anchor)
                    self.assertEqual("top", bubble.tail_side)
                    self.assertEqual(7, bubble.y() - anchor.y() - anchor.height())
                    self.assertLessEqual(bubble.width(), 400)
                    self.assertTrue(bubble.geometry().contains(QPoint(anchor.center().x(), bubble.y())))
                    self.assertEqual(tokens["surface"], bubble.tokens["surface"])
                    image = bubble.grab().toImage()
                    self.assertEqual(0, image.pixelColor(0, 0).alpha())
                    self.assertGreater(image.pixelColor(bubble.width() // 2, 2).alpha(), 0)
                    self.manager.hide()

    def test_screen_edges_choose_above_or_side_and_long_text_wraps(self):
        bubble = self.manager.bubble
        font = self.window.font()
        screen = QRect(0, 0, 800, 600)
        examples = ((QRect(10, 100, 40, 40), screen, "top"),
                    (QRect(720, 550, 50, 40), screen, "bottom"),
                    (QRect(250, 4, 50, 192), QRect(0, 0, 800, 200), "left"),
                    (QRect(720, 4, 50, 192), QRect(0, 0, 800, 200), "right"))
        for anchor, available, side in examples:
            with self.subTest(side=side):
                bubble.present("A readable tooltip near its control", font, anchor, available)
                self.assertEqual(side, bubble.tail_side)
                self.assertTrue(available.contains(bubble.geometry()), bubble.geometry())
                if side == "bottom":
                    self.assertEqual(7, anchor.y() - bubble.y() - bubble.height())
                elif side == "left":
                    self.assertEqual(7, bubble.x() - anchor.x() - anchor.width())
                elif side == "right":
                    self.assertEqual(7, anchor.x() - bubble.x() - bubble.width())
        for language in ("zh_CN", "en", "bo"):
            i18n.set_language(language)
            i18n.apply_language_font(self.app)
            text = "\n".join([i18n.tr("被动嗅探本接口可见流量")] * 4)
            bubble.present(text, self.window.font(), QRect(300, 100, 80, 40), screen)
            self.assertEqual(text, bubble.document.toPlainText())
            self.assertLessEqual(bubble.width(), 400)
            self.assertGreater(bubble.height(), 80)
            self.assertTrue(screen.contains(bubble.geometry()))
            self.assertGreaterEqual(bubble._body.height() - 2 * bubble.PAD_Y,
                                    bubble.document.size().height() - 1)

    def test_bubble_hides_on_leave_click_scroll_and_deactivation_without_eating_click(self):
        clicked = QSignalSpy(self.button.clicked)
        self._hover()
        self.assertTrue(self.manager.bubble.isVisible())
        QTest.mouseClick(self.button, Qt.MouseButton.LeftButton)
        self.assertFalse(self.manager.bubble.isVisible())
        self.assertEqual(1, clicked.count())
        self._hover()
        QApplication.sendEvent(self.button, QEvent(QEvent.Type.Leave))
        self.assertFalse(self.manager.bubble.isVisible())
        self._hover()
        point = QPointF(self.button.rect().center())
        wheel = QWheelEvent(point, QPointF(self.button.mapToGlobal(point.toPoint())), QPoint(),
                            QPoint(0, 120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                            Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(self.button, wheel)
        self.assertFalse(self.manager.bubble.isVisible())
        self._hover()
        QApplication.sendEvent(self.window, QEvent(QEvent.Type.WindowDeactivate))
        self.assertFalse(self.manager.bubble.isVisible())
        self._hover()
        self.button.setToolTip("Updated explanation")
        self.assertEqual("Updated explanation", self.manager.bubble.document.toPlainText())
        self.button.setToolTip("")
        self.assertFalse(self.manager.bubble.isVisible())

    def test_graph_item_tooltip_keeps_native_evidence_even_with_canvas_tooltip(self):
        scene = QGraphicsScene(self.window)
        item = scene.addRect(0, 0, 80, 40)
        item.setToolTip("Device evidence: 192.0.2.7")
        view = QGraphicsView(scene, self.window)
        view.setGeometry(300, 20, 260, 220)
        view.setToolTip("Canvas instructions")
        view.show()
        self.app.processEvents()
        point = view.mapFromScene(item.sceneBoundingRect().center())
        event = QHelpEvent(QEvent.Type.ToolTip, point, view.viewport().mapToGlobal(point))
        self.assertFalse(self.manager.eventFilter(view.viewport(), event))
        QApplication.sendEvent(view.viewport(), event)
        self.app.processEvents()
        self.assertFalse(self.manager.bubble.isVisible())
        self.assertEqual("Device evidence: 192.0.2.7", QToolTip.text())


if __name__ == "__main__":
    unittest.main()
