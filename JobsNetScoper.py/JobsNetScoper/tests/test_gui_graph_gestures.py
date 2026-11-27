"""Real Qt event regressions for wheel, pinch and the existing drag gestures."""

import copy
import math
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QInputDevice, QMouseEvent, QNativeGestureEvent, QPointingDevice, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGestureEvent, QPinchGesture

from netscope.gui.graph import TopologyView
from netscope.gui.service import gui_demo_report


class GraphGestureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.touchpad = QPointingDevice(
            "regression touchpad", 17, QInputDevice.DeviceType.TouchPad,
            QPointingDevice.PointerType.Finger,
            QInputDevice.Capability.Position, 2, 0,
        )

    def setUp(self):
        self.graph = TopologyView()
        self.graph.resize(900, 580)
        self.graph.set_report(gui_demo_report())
        self.graph.show()
        self.app.processEvents()
        self.graph.fit_graph()

    def tearDown(self):
        self.graph.close()
        self.graph.deleteLater()
        self.app.processEvents()

    def native(self, kind, value=0.0, point=None, *, target=None):
        viewport = self.graph.viewport()
        point = QPointF(point or QPointF(205, 170))
        target = target or viewport
        global_point = viewport.mapToGlobal(point)
        local = target.mapFromGlobal(global_point)
        event = QNativeGestureEvent(kind, self.touchpad, 2, local, local, global_point,
                                    value, QPointF(), 43)
        QApplication.sendEvent(target, event)
        return event

    def pinch(self, factor, point=None, *, last=1.0):
        gesture = QPinchGesture()
        gesture.setScaleFactor(factor)
        gesture.setLastScaleFactor(last)
        gesture.setChangeFlags(QPinchGesture.ChangeFlag.ScaleFactorChanged)
        gesture.setCenterPoint(self.graph.viewport().mapToGlobal(QPointF(point or QPointF(205, 170))))
        event = QGestureEvent([gesture])
        QApplication.sendEvent(self.graph.viewport(), event)
        return event

    def wheel(self, delta, point, *, pixels=False, horizontal=0,
              phase=Qt.ScrollPhase.NoScrollPhase, device=None):
        event = QWheelEvent(QPointF(point), self.graph.viewport().mapToGlobal(QPointF(point)),
                            QPoint(horizontal, delta) if pixels else QPoint(),
                            QPoint() if pixels else QPoint(horizontal, delta),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                            phase, False, Qt.MouseEventSource.MouseEventNotSynthesized,
                            device or QPointingDevice.primaryPointingDevice())
        QApplication.sendEvent(self.graph.viewport(), event)
        return event

    def scene_at(self, point):
        return self.graph.viewportTransform().inverted()[0].map(QPointF(point))

    def assert_anchor_stable(self, point, scene_before):
        mapped = self.graph.viewportTransform().map(scene_before)
        self.assertLess(abs(mapped.x() - point.x()), 1.5)
        self.assertLess(abs(mapped.y() - point.y()), 1.5)

    def test_native_viewport_updates_apply_incremental_delta_exactly_once(self):
        original = self.graph.transform().m11()
        self.native(Qt.NativeGestureType.BeginNativeGesture)
        first = self.native(Qt.NativeGestureType.ZoomNativeGesture, .1)
        self.assertTrue(first.isAccepted())
        self.assertAlmostEqual(original * 1.1, self.graph.transform().m11())
        second = self.native(Qt.NativeGestureType.ZoomNativeGesture, -.2)
        self.assertTrue(second.isAccepted())
        self.assertAlmostEqual(original * 1.1 * .8, self.graph.transform().m11())
        self.native(Qt.NativeGestureType.EndNativeGesture)
        self.assertFalse(self.graph._native_gesture_active)

    def test_native_event_sent_directly_to_view_also_scales_once(self):
        before = self.graph.transform().m11()
        point = QPointF(235, 190)
        scene_before = self.scene_at(point)
        event = self.native(Qt.NativeGestureType.ZoomNativeGesture, .25, point, target=self.graph)
        self.assertTrue(event.isAccepted())
        self.assertAlmostEqual(before * 1.25, self.graph.transform().m11())
        self.assert_anchor_stable(point, scene_before)

    def test_native_begin_end_and_rotation_do_not_change_scale_or_node_positions(self):
        before = self.graph.transform()
        positions = {key: node.pos() for key, node in self.graph.nodes.items()}
        for kind, amount in ((Qt.NativeGestureType.BeginNativeGesture, 0),
                             (Qt.NativeGestureType.RotateNativeGesture, 45),
                             (Qt.NativeGestureType.EndNativeGesture, 0)):
            self.native(kind, amount)
        self.assertEqual(before, self.graph.transform())
        self.assertEqual(positions, {key: node.pos() for key, node in self.graph.nodes.items()})

    def test_pinch_anchor_is_stable_even_when_zooming_smaller_than_viewport(self):
        point = QPointF(217.5, 166.5)
        for delta in (-.4, .15, .8, -.35):
            with self.subTest(delta=delta):
                scene_before = self.scene_at(point)
                self.native(Qt.NativeGestureType.ZoomNativeGesture, delta, point)
                self.assert_anchor_stable(point, scene_before)

    def test_zoom_limits_clamp_in_both_directions_and_allow_immediate_reversal(self):
        self.native(Qt.NativeGestureType.ZoomNativeGesture, 999)
        self.assertAlmostEqual(5, self.graph.transform().m11())
        self.native(Qt.NativeGestureType.ZoomNativeGesture, .5)
        self.assertAlmostEqual(5, self.graph.transform().m11())
        self.native(Qt.NativeGestureType.ZoomNativeGesture, -.9999)
        self.assertAlmostEqual(.025, self.graph.transform().m11())
        self.native(Qt.NativeGestureType.ZoomNativeGesture, -.5)
        self.assertAlmostEqual(.025, self.graph.transform().m11())
        self.native(Qt.NativeGestureType.ZoomNativeGesture, .1)
        self.assertAlmostEqual(.0275, self.graph.transform().m11())

    def test_invalid_native_values_do_not_corrupt_transform(self):
        before = self.graph.transform()
        for amount in (-1, -2, float("nan"), float("inf"), float("-inf")):
            with self.subTest(amount=amount):
                self.native(Qt.NativeGestureType.ZoomNativeGesture, amount)
                self.assertEqual(before, self.graph.transform())
                self.assertTrue(math.isfinite(self.graph.transform().m11()))

    def test_mouse_wheel_retains_original_direction_and_anchor(self):
        original = self.graph.transform().m11()
        point = QPointF(255, 185)
        scene_before = self.scene_at(point)
        event = self.wheel(120, point)
        self.assertTrue(event.isAccepted())
        self.assertAlmostEqual(original * 1.15, self.graph.transform().m11())
        self.assert_anchor_stable(point, scene_before)
        event = self.wheel(-120, point)
        self.assertTrue(event.isAccepted())
        self.assertAlmostEqual(original, self.graph.transform().m11())

    def assert_pan_pixels(self, scene_before, point, dx, dy):
        mapped = self.graph.viewportTransform().map(scene_before)
        self.assertLess(abs(mapped.x() - point.x() - dx), 1.5)
        self.assertLess(abs(mapped.y() - point.y() - dy), 1.5)

    def test_horizontal_pixel_swipe_with_vertical_jitter_pans_without_zoom(self):
        point = QPointF(255, 185)
        before = self.scene_at(point)
        scale = self.graph.transform().m11()
        positions = {key: item.pos() for key, item in self.graph.nodes.items()}
        scene_bounds = self.graph.scene().sceneRect()
        report = copy.deepcopy(self.graph.report)
        event = self.wheel(2, point, pixels=True, horizontal=43)
        self.assertTrue(event.isAccepted())
        self.assertEqual(scale, self.graph.transform().m11())
        self.assert_pan_pixels(before, point, 43, 2)
        self.assertEqual(positions, {key: item.pos() for key, item in self.graph.nodes.items()})
        self.assertEqual(scene_bounds, self.graph.scene().sceneRect())
        self.assertEqual(report, self.graph.report)

    def test_vertical_pixel_swipe_pans_and_direction_reverses(self):
        point = QPointF(255, 185)
        scale = self.graph.transform().m11()
        for amount in (-27, 35):
            with self.subTest(amount=amount):
                before = self.scene_at(point)
                self.wheel(amount, point, pixels=True)
                self.assertEqual(scale, self.graph.transform().m11())
                self.assert_pan_pixels(before, point, 0, amount)

    def test_horizontal_angle_only_scroll_never_falls_through_to_zoom(self):
        point = QPointF(255, 185)
        scale = self.graph.transform().m11()
        for horizontal, vertical in ((120, 0), (-120, 3)):
            with self.subTest(horizontal=horizontal, vertical=vertical):
                before = self.scene_at(point)
                self.wheel(vertical, point, horizontal=horizontal)
                self.assertEqual(scale, self.graph.transform().m11())
                self.assert_pan_pixels(before, point, horizontal / 3, vertical / 3)

    def test_scroll_phases_and_touchpad_device_identify_angle_only_panning(self):
        point = QPointF(255, 185)
        scale = self.graph.transform().m11()
        begin = self.wheel(0, point, phase=Qt.ScrollPhase.ScrollBegin)
        self.assertTrue(begin.isAccepted())
        for phase, device, delta in ((Qt.ScrollPhase.ScrollUpdate, None, 120),
                                     (Qt.ScrollPhase.ScrollMomentum, None, -120),
                                     (Qt.ScrollPhase.NoScrollPhase, self.touchpad, 60)):
            with self.subTest(phase=phase, delta=delta):
                before = self.scene_at(point)
                self.wheel(delta, point, phase=phase, device=device)
                self.assertEqual(scale, self.graph.transform().m11())
                self.assert_pan_pixels(before, point, 0, delta / 3)
        end = self.wheel(0, point, phase=Qt.ScrollPhase.ScrollEnd)
        self.assertTrue(end.isAccepted())

    def test_small_graph_can_pan_without_changing_scale_or_export_bounds(self):
        self.graph._zoom(.15)
        bounds = self.graph.scene().sceneRect()
        self.assertLess(self.graph.transform().mapRect(bounds).width(), self.graph.viewport().width())
        point = QPointF(450, 290)
        before = self.scene_at(point)
        scale = self.graph.transform().m11()
        self.wheel(24, point, pixels=True, horizontal=-96)
        self.assertEqual(scale, self.graph.transform().m11())
        self.assert_pan_pixels(before, point, -96, 24)
        self.assertEqual(bounds, self.graph.scene().sceneRect())
        self.graph.fit_graph()
        self.assertFalse(self.graph._zoom_has_padding)
        self.assertEqual(bounds, self.graph.sceneRect())

    def test_native_pinch_ignores_companion_wheels_then_scroll_resumes(self):
        point = QPointF(255, 185)
        original = self.graph.transform().m11()
        self.native(Qt.NativeGestureType.BeginNativeGesture)
        self.native(Qt.NativeGestureType.ZoomNativeGesture, .1, point)
        before = self.scene_at(point)
        for delta, horizontal, pixels in ((120, 0, False), (2, 30, True)):
            event = self.wheel(delta, point, pixels=pixels, horizontal=horizontal)
            self.assertTrue(event.isAccepted())
            self.assertAlmostEqual(original * 1.1, self.graph.transform().m11())
            self.assertEqual(before, self.scene_at(point))
        self.native(Qt.NativeGestureType.EndNativeGesture)
        self.wheel(0, point, pixels=True, horizontal=30)
        self.assertAlmostEqual(original * 1.1, self.graph.transform().m11())
        self.assert_pan_pixels(before, point, 30, 0)

    def test_interrupted_pinch_does_not_block_scrolling_after_view_returns(self):
        original = self.graph.transform().m11()
        self.native(Qt.NativeGestureType.BeginNativeGesture)
        self.graph.hide()
        self.graph.show()
        self.app.processEvents()
        self.assertFalse(self.graph._native_gesture_active)
        self.wheel(120, QPointF(255, 185))
        self.assertAlmostEqual(original * 1.15, self.graph.transform().m11())

    def test_qt_pinch_fallback_uses_scale_factor_increment_without_dividing_last(self):
        self.graph._pinch_fallback = True
        original = self.graph.transform().m11()
        self.pinch(1.1, last=.8)
        self.pinch(1.2, last=1.1)
        self.assertAlmostEqual(original * 1.1 * 1.2, self.graph.transform().m11())

    def test_native_sequence_suppresses_duplicate_touch_recognizer_updates(self):
        self.graph._pinch_fallback = True
        original = self.graph.transform().m11()
        self.native(Qt.NativeGestureType.BeginNativeGesture)
        self.native(Qt.NativeGestureType.ZoomNativeGesture, .1)
        self.pinch(1.1)
        self.assertAlmostEqual(original * 1.1, self.graph.transform().m11())
        self.native(Qt.NativeGestureType.EndNativeGesture)
        self.pinch(1.2)
        self.assertAlmostEqual(original * 1.1 * 1.2, self.graph.transform().m11())

    def test_macos_and_wayland_do_not_register_touch_fallback(self):
        for platform_name, backend in (("darwin", "cocoa"), ("linux", "wayland")):
            with self.subTest(platform=platform_name), patch("netscope.gui.graph.sys.platform", platform_name), patch(
                "netscope.gui.graph.QApplication.platformName", return_value=backend
            ):
                graph = TopologyView()
                self.assertFalse(graph._pinch_fallback)
                graph.deleteLater()

    def test_zoom_preserves_selection_report_and_export_bounds_then_fit_resets_padding(self):
        node_id = next(iter(self.graph.nodes))
        self.graph.select_node(node_id)
        report = copy.deepcopy(self.graph.report)
        bounds = self.graph.scene().sceneRect()
        self.native(Qt.NativeGestureType.ZoomNativeGesture, -.5)
        self.assertTrue(self.graph.nodes[node_id].isSelected())
        self.assertEqual(report, self.graph.report)
        self.assertEqual(bounds, self.graph.scene().sceneRect())
        self.assertTrue(self.graph._zoom_has_padding)
        self.graph.fit_graph()
        self.assertFalse(self.graph._zoom_has_padding)
        self.assertEqual(bounds, self.graph.sceneRect())

    def drag(self, start, end):
        viewport = self.graph.viewport()
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        move = QMouseEvent(QEvent.Type.MouseMove, QPointF(end), viewport.mapToGlobal(QPointF(end)),
                           Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(viewport, move)
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
        self.app.processEvents()

    def test_node_drag_still_moves_node_after_pinch_and_updates_scene(self):
        self.native(Qt.NativeGestureType.ZoomNativeGesture, .1, QPointF(450, 290))
        self.native(Qt.NativeGestureType.EndNativeGesture)
        node = next(item for item in self.graph.nodes.values() if item.data_record.get("kind") == "local")
        before = QPointF(node.pos())
        start = self.graph.mapFromScene(node.sceneBoundingRect().center())
        self.drag(start, start + QPoint(45, 25))
        self.assertGreater((node.pos() - before).manhattanLength(), 10)
        self.assertTrue(node.isSelected())
        self.assertTrue(self.graph.sceneRect().contains(node.sceneBoundingRect()))

    def test_blank_canvas_drag_still_pans_without_moving_nodes(self):
        self.graph._zoom(2.5)
        self.graph.centerOn(self.graph.scene().sceneRect().center())
        positions = {key: node.pos() for key, node in self.graph.nodes.items()}
        candidates = [QPoint(x, y) for y in range(15, 520, 30) for x in range(15, 840, 30)]
        start = next(point for point in candidates if self.graph.itemAt(point) is None)
        before = self.scene_at(QPointF(450, 290))
        self.drag(start, start + QPoint(45, 25))
        after = self.scene_at(QPointF(450, 290))
        self.assertGreater((after - before).manhattanLength(), 5)
        self.assertEqual(positions, {key: node.pos() for key, node in self.graph.nodes.items()})

    def test_keyboard_zoom_shortcuts_still_work(self):
        before = self.graph.transform().m11()
        QTest.keyClick(self.graph, Qt.Key.Key_Plus)
        self.assertAlmostEqual(before * 1.18, self.graph.transform().m11())
        QTest.keyClick(self.graph, Qt.Key.Key_Minus)
        self.assertAlmostEqual(before, self.graph.transform().m11())


if __name__ == "__main__":
    unittest.main()
