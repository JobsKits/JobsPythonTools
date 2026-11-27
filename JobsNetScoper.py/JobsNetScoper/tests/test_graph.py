"""Native graph interaction and export regressions using synthetic network data."""

from __future__ import annotations

import copy
import os
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QFont, QImage
    from PySide6.QtTest import QSignalSpy, QTest
    from PySide6.QtWidgets import QApplication
    from netscope.gui.graph import TopologyView
    from netscope.gui.icons import device_icon_name
    from netscope.gui.icons import DEVICE_TYPES, icon, renderer, svg_bytes
    from netscope.gui.i18n import set_language
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False


def graph_fixture():
    """Small explicit scene; no hardware or network access is involved."""
    return {
        "mode": "demo", "generated_at": "2026-11-20T12:00:00+00:00",
        "scope": {"interface": "example-interface", "cidr": "192.168.10.0/24"},
        "nodes": [
            {"id": "local", "ip": "192.168.10.2", "kind": "local", "status": "local"},
            {"id": "gateway", "ip": "192.168.10.1", "kind": "gateway", "status": "configured"},
            {"id": "segment", "label": "192.168.10.0/24", "kind": "segment"},
            {"id": "phone", "ip": "192.168.10.10", "kind": "device", "status": "observed",
             "display_name": "测试手机", "display_type": "phone", "type_source": "manual"},
            {"id": "unknown", "ip": "192.168.10.11", "kind": "device", "status": "cached",
             "mac": "02:00:00:00:00:11"},
        ],
        "edges": [
            {"source": "local", "target": "gateway", "kind": "default-route", "confidence": "configured"},
            {"source": "local", "target": "segment", "kind": "subnet-membership", "confidence": "configured"},
            {"source": "phone", "target": "segment", "kind": "subnet-membership", "confidence": "inferred"},
            {"source": "unknown", "target": "segment", "kind": "subnet-membership", "confidence": "inferred"},
            {"source": "local", "target": "phone", "kind": "observed-traffic", "confidence": "observed"},
        ],
    }


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is optional for CLI-only installations")
class GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setFont(QFont("Noto Sans CJK SC", 10))

    def setUp(self):
        set_language("zh_CN")
        self.view = TopologyView()
        self.view.resize(1000, 560)
        self.view.set_report(graph_fixture())
        self.view.show()
        self.app.processEvents()

    def tearDown(self):
        self.view.close()
        self.view.deleteLater()
        self.app.processEvents()

    def test_all_device_and_toolbar_icons_are_local_valid_vectors(self):
        names = list(DEVICE_TYPES) + [
            "scan", "sniff", "cache", "stop", "refresh", "import", "folder",
            "export", "save", "settings", "search", "zoom-in", "zoom-out",
            "fit", "layout", "terminal", "clear", "copy", "demo", "network",
            "info", "help", "close", "check",
        ]
        for name in names:
            with self.subTest(name=name):
                data = svg_bytes(name)
                document = ET.fromstring(data)
                self.assertTrue(document.tag.endswith("svg"))
                self.assertTrue(renderer(name).isValid())
                self.assertFalse(icon(name, color="#16818b").isNull())
                self.assertNotIn(b"<image", data)
                self.assertNotIn(b"<script", data)
        with self.assertRaises(ValueError):
            icon("scan", color="not a color")

    def test_unknown_remote_hardware_is_never_invented(self):
        self.assertEqual(device_icon_name({"kind": "local"}), "laptop")
        self.assertEqual(device_icon_name({"kind": "gateway"}), "router")
        self.assertEqual(device_icon_name({"kind": "segment"}), "network")
        self.assertEqual(device_icon_name({"kind": "device", "mac": "00:11:22:33:44:55"}), "unknown")
        self.assertEqual(device_icon_name({"kind": "device", "display_type": "phone"}), "phone")
        self.assertEqual(device_icon_name({"kind": "device", "display_type": "unsupported"}), "unknown")

    def test_mouse_selection_emits_record_id_and_drag_updates_edges(self):
        spy = QSignalSpy(self.view.node_selected)
        item = self.view.nodes["phone"]
        point = self.view.mapFromScene(item.sceneBoundingRect().center())
        QTest.mouseClick(self.view.viewport(), Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, point)
        self.app.processEvents()
        self.assertTrue(item.isSelected())
        self.assertEqual(spy.count(), 1)
        self.assertEqual(spy.at(0), ["phone"])
        before = [edge.path() for edge in item.edges]
        position = item.pos()
        QTest.mousePress(self.view.viewport(), Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, point)
        QTest.mouseMove(self.view.viewport(), point + QPoint(30, 20), 10)
        QTest.mouseMove(self.view.viewport(), point + QPoint(60, 40), 10)
        QTest.mouseRelease(self.view.viewport(), Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier, point + QPoint(60, 40))
        self.app.processEvents()
        self.assertNotEqual(item.pos(), position)
        self.assertTrue(all(edge.path() != path for edge, path in zip(item.edges, before)))
        self.view.select_node("phone")
        self.assertEqual(spy.count(), 1)

    def test_theme_and_search_preserve_positions_and_report_data(self):
        report = graph_fixture()
        original = copy.deepcopy(report)
        self.view.set_report(report)
        self.view.select_node("phone")
        phone = self.view.nodes["phone"]
        phone.setPos(phone.pos() + QPointF(11, 9))
        position = phone.pos()
        self.view.set_theme({"bg": "#141b25", "surface": "#202b39", "text": "#e8eef7"})
        self.view.set_search("192.168.10.10")
        self.assertEqual(phone.pos(), position)
        self.assertTrue(phone.isSelected())
        self.assertEqual(phone.opacity(), 1.0)
        self.assertLess(self.view.nodes["unknown"].opacity(), .5)
        self.assertEqual(self.view.nodes["segment"].opacity(), 1.0)
        self.assertEqual(report, original)
        # The view owns a snapshot even if its caller updates the original report.
        report["nodes"][3]["display_name"] = "changed elsewhere"
        self.assertEqual(phone.data_record["display_name"], "测试手机")

    def test_traffic_toggle_preserves_configured_relationships(self):
        self.view.set_show_traffic(False)
        for edge in self.view.edges:
            self.assertEqual(edge.isVisible(), edge.data_record["kind"] != "observed-traffic")
        self.view.set_show_traffic(True)
        self.assertTrue(all(edge.isVisible() for edge in self.view.edges))

    def test_invalid_edges_duplicate_nodes_and_large_results_are_bounded(self):
        report = graph_fixture()
        report["nodes"] += [copy.deepcopy(report["nodes"][0])]
        report["edges"] += [{"source": "missing", "target": "phone"},
                            {"source": "phone", "target": "phone"}]
        self.view.set_report(report)
        self.assertEqual(len(self.view.nodes), 5)
        self.assertEqual(len(self.view.edges), 5)
        report["nodes"] += [{"id": f"extra-{index}", "kind": "device"} for index in range(302)]
        self.view.set_report(report)
        self.assertEqual(len(self.view.nodes), 300)
        self.assertEqual(self.view.hidden_nodes, 7)
        self.assertIn("segment", self.view.nodes)
        self.assertIn("另 7 个", self.view._notice)
        self.assertEqual(len(self.view.report["nodes"]), 308)

    def test_hierarchy_keeps_small_graph_readable_and_endpoints_at_most_five_per_row(self):
        report = graph_fixture()
        report["nodes"] += [{"id": f"extra-{index}", "kind": "device"} for index in range(3)]
        self.view.resize(906, 360)
        self.app.processEvents()
        self.view.set_report(report)
        self.view.fit_graph()
        rows = {}
        for item in self.view.nodes.values():
            if item.data_record.get("kind") == "device":
                rows.setdefault(item.y(), []).append(item)
        self.assertEqual(len(rows), 1)
        self.assertEqual(max(map(len, rows.values())), 5)
        self.assertLess(self.view.nodes["local"].y(), self.view.nodes["segment"].y())
        self.assertLess(self.view.nodes["segment"].y(), self.view.nodes["phone"].y())
        self.assertGreater(self.view.transform().m11(), .75)
        self.assertGreaterEqual(12 * self.view.transform().m11(), 9.5)

    def test_export_is_actual_self_contained_graph_with_demo_and_history_labels(self):
        self.view.set_search("192.168.10.10")
        opacity = {key: item.opacity() for key, item in self.view.nodes.items()}
        with tempfile.TemporaryDirectory() as directory:
            svg, png = Path(directory) / "graph.svg", Path(directory) / "graph.png"
            self.view.export_svg(svg)
            self.view.export_png(png)
            root = ET.fromstring(svg.read_text(encoding="utf-8"))
            text = "".join(root.itertext())
            self.assertIn("演示数据", text)
            self.assertIn("192.168.10.10", text)
            self.assertIn("测试手机", text)
            self.assertIn("网段归属推断", text)
            self.assertIn("2026-11-20", text)
            self.assertFalse(any(element.tag.endswith("image") for element in root.iter()))
            image = QImage(str(png))
            self.assertFalse(image.isNull())
            self.assertGreaterEqual(image.width(), 760)
            self.assertGreater(image.sizeInBytes(), 1_000_000)
            self.assertEqual(opacity, {key: item.opacity() for key, item in self.view.nodes.items()})
            report = graph_fixture()
            report.update(mode="scan", historical=True)
            report["nodes"][3]["display_name"] = "<script>alert(1)</script>"
            self.view.set_report(report)
            self.view.export_svg(svg)
            root = ET.fromstring(svg.read_text(encoding="utf-8"))
            text = "".join(root.itertext())
            self.assertIn("历史快照", text)
            self.assertIn("快照日期", text)
            self.assertIn("历史观察记录", text)
            self.assertFalse(any(element.tag.endswith("script") for element in root.iter()))

    def test_empty_scene_zoom_and_fit_are_recoverable(self):
        self.view.set_report({})
        self.assertFalse(self.view.nodes)
        start = self.view.transform().m11()
        self.view.zoom_in()
        self.assertGreater(self.view.transform().m11(), start)
        self.view.zoom_out()
        self.view.fit_graph()
        self.assertAlmostEqual(self.view.transform().m11(), start)
        self.view.relayout()
        self.view.select_node("missing")
        self.assertFalse(self.view.scene().selectedItems())


if __name__ == "__main__":
    unittest.main()
