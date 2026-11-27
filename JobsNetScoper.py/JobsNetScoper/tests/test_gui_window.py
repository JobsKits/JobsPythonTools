"""Offline desktop regressions; fake worker jobs never discover or capture traffic."""

from __future__ import annotations

import copy
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QDir, QPoint, Qt
    from PySide6.QtGui import QColor, QTextCursor
    from PySide6.QtTest import QSignalSpy, QTest
    from PySide6.QtWidgets import QApplication
    from netscope.gui.main import MainWindow
    from netscope.gui.icons import pixmap
    from netscope.gui.preferences import Preferences, annotate_report
    from netscope.gui.service import gui_demo_report
    from netscope.gui.tables import status_label
    from netscope.gui.theme import DARK, LIGHT
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False


def sample_report():
    """Reuse fictional fixture data under scan semantics, with no live I/O."""
    result = gui_demo_report()
    result["mode"] = "scan"
    return annotate_report(result)


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is optional for CLI-only installations")
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="JobsNetScoper-window-test-")
        self.root = Path(self.directory.name)
        self.home_patch = patch("netscope.gui.main.Path.home", return_value=self.root)
        self.home_patch.start()
        preferences = Preferences(self.root / "config.json")
        preferences.set("language", "zh_CN")
        self.window = MainWindow(preferences, auto_refresh=False)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        if self.window.job is not None:
            self.window.job.cancel()
            self.window.job.wait(1000)
            self.app.processEvents()
        self.window.close()
        self.window.theme.deleteLater()
        self.window.deleteLater()
        self.app.processEvents()
        self.home_patch.stop()
        self.directory.cleanup()

    def install_report(self, report=None, kind="scan", **values):
        self.window._job_kind = kind
        self.window._job_result({"kind": kind, "report": report or sample_report(), **values})
        self.app.processEvents()

    def wait_for_job(self):
        deadline = time.monotonic() + 4
        while self.window.busy and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertFalse(self.window.busy, "The fake worker did not finish in time")
        self.app.processEvents()

    def test_background_failure_keeps_the_previous_report_and_export(self):
        paths = {"html": str(self.root / "existing.html"), "json": str(self.root / "existing.json")}
        self.install_report(paths=paths)
        original = copy.deepcopy(self.window.report)
        ids = list(self.window.graph.nodes)
        spy = QSignalSpy(self.window.task_finished)
        with patch("netscope.gui.worker.run_job", side_effect=RuntimeError("synthetic capture unavailable")):
            self.assertTrue(self.window.start_job({"kind": "sniff"}))
            self.assertFalse(self.window.export_button.isEnabled())
            self.wait_for_job()
        self.assertEqual(self.window.report, original)
        self.assertEqual(list(self.window.graph.nodes), ids)
        self.assertEqual(self.window.paths, paths)
        self.assertTrue(self.window.export_button.isEnabled())
        self.assertIn("synthetic capture unavailable", self.window.banner.text())
        self.assertEqual(spy.at(0), ["sniff", False])

    def test_window_title_and_two_column_report_tools(self):
        window = self.window
        self.assertEqual("JobsNetScoper", window.windowTitle())
        pairs = ((window.import_button, window.pcap_button),
                 (window.open_report_button, window.export_button),
                 (window.demo_button, window.doctor_button))
        for left, right in pairs:
            self.assertIs(left.parentWidget(), right.parentWidget())
            self.assertEqual(left.y(), right.y())
            self.assertLess(left.mapToGlobal(QPoint(left.width(), 0)).x(), right.mapToGlobal(QPoint()).x())
            self.assertEqual(left.width(), right.width())
        self.assertEqual("导入报告", window.import_button.text().replace("\n", ""))
        self.assertEqual("查看报告", window.open_report_button.text().replace("\n", ""))
        self.assertFalse(window.open_report_button.isEnabled())
        self.install_report(paths={"html": str(self.root / "ready.html")})
        self.assertTrue(window.open_report_button.isEnabled())
        self.assertEqual(3, len(window.export_button.menu().actions()))

    def test_selected_device_pictogram_updates_with_device_type_and_theme(self):
        self.assertFalse(self.window.detail_icon.isVisible())
        self.install_report()
        local = next(n for n in self.window.report["nodes"] if n["kind"] == "local")
        detail = self.window.detail_icon
        with patch("netscope.gui.main.pixmap", wraps=pixmap) as asset:
            self.window.select_node(local["id"])
            self.assertTrue(detail.isVisible())
            self.assertFalse(detail.pixmap().isNull())
            asset.assert_called_with(local["display_type"], detail.width(), self.window.theme.tokens["text"])
            self.window.type_combo.setCurrentIndex(self.window.type_combo.findData("desktop"))
            self.window.apply_annotation()
            self.window.theme.set_mode("dark")
            asset.assert_called_with("desktop", detail.width(), DARK["text"])

    def test_log_scrollback_and_text_selection_survive_new_output(self):
        logs = self.window.logs
        logs.clear()
        for index in range(180):
            logs.append("INFO", f"synthetic log {index:03d}")
        self.app.processEvents()
        bar = logs.view.verticalScrollBar()
        self.assertGreater(bar.maximum(), 100)
        bar.setValue(12)
        self.assertFalse(logs.follow.isChecked())
        cursor = QTextCursor(logs.view.document())
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        cursor.movePosition(QTextCursor.MoveOperation.NextBlock, QTextCursor.MoveMode.MoveAnchor, 13)
        cursor.select(QTextCursor.SelectionType.LineUnderCursor)
        logs.view.setTextCursor(cursor)
        bar.setValue(12)
        previous, selected = bar.value(), logs.view.textCursor().selectedText()
        for index in range(20):
            logs.append("WARN", f"new output {index}")
        self.app.processEvents()
        self.assertEqual(bar.value(), previous)
        self.assertEqual(logs.view.textCursor().selectedText(), selected)
        logs.follow.setChecked(True)
        self.assertEqual(bar.value(), bar.maximum())
        logs.search.setText("new output")
        self.assertNotIn("synthetic log", logs.view.toPlainText())
        self.assertEqual(len(logs.records), 200)
        logs.save_to(self.root / "saved.log")
        self.assertIn("synthetic log", (self.root / "saved.log").read_text(encoding="utf-8"))

    def test_theme_switch_updates_graph_logs_and_tables_without_losing_selection(self):
        self.install_report()
        node_id = "host:192.168.10.42"
        self.window.graph.select_node(node_id)
        self.window.search_edit.setText("192.168.10.42")
        for mode, tokens in (("dark", DARK), ("light", LIGHT)):
            self.window.theme_combo.setCurrentIndex(self.window.theme_combo.findData(mode))
            self.app.processEvents()
            self.assertEqual(self.window.graph.tokens["bg"], tokens["bg"])
            self.assertEqual(self.window.logs._tokens["text"], tokens["text"])
            self.assertEqual(self.window.device_model.tokens["surface"], tokens["surface"])
            self.assertEqual(self.window.selected_id, node_id)
            self.assertTrue(self.window.graph.nodes[node_id].isSelected())
            self.assertEqual(self.window.device_proxy.rowCount(), 1)
        self.assertEqual(self.window.preferences.get("theme"), "light")

    def test_system_theme_responds_to_qt_signal_while_manual_choice_is_respected(self):
        self.install_report()
        hints = self.app.styleHints()
        self.window.theme_combo.setCurrentIndex(self.window.theme_combo.findData("system"))
        # Inject the OS-reported color through Qt's real signal. The offscreen
        # platform has no window manager whose desktop setting can be changed.
        with patch.object(hints, "colorScheme", return_value=Qt.ColorScheme.Dark):
            hints.colorSchemeChanged.emit(Qt.ColorScheme.Dark)
            QTest.qWait(15)
            self.assertEqual(self.window.theme.tokens["bg"], DARK["bg"])
            self.assertEqual(self.window.graph.tokens["text"], DARK["text"])
            self.assertEqual(self.window.logs._tokens["terminal"], DARK["terminal"])
        with patch.object(hints, "colorScheme", return_value=Qt.ColorScheme.Light):
            hints.colorSchemeChanged.emit(Qt.ColorScheme.Light)
            QTest.qWait(15)
            self.assertEqual(self.window.theme.tokens["bg"], LIGHT["bg"])
        self.window.theme_combo.setCurrentIndex(self.window.theme_combo.findData("light"))
        with patch.object(hints, "colorScheme", return_value=Qt.ColorScheme.Dark):
            hints.colorSchemeChanged.emit(Qt.ColorScheme.Dark)
            QTest.qWait(15)
            self.assertEqual(self.window.theme.mode, "light")
            self.assertEqual(self.window.graph.tokens["bg"], LIGHT["bg"])

    def test_manual_annotation_changes_display_but_preserves_discovery_evidence(self):
        self.install_report()
        node_id = "host:192.168.10.42"
        self.window.select_node(node_id)
        before = copy.deepcopy(self.window._find_node(node_id))
        self.window.paths = {"html": "older-export.html"}
        self.window.name_edit.setText("客厅屏幕")
        self.window.type_combo.setCurrentIndex(self.window.type_combo.findData("tv"))
        self.window.apply_annotation()
        changed = self.window._find_node(node_id)
        self.assertEqual(changed["display_name"], "客厅屏幕")
        self.assertEqual(changed["display_type"], "tv")
        self.assertEqual(changed["type_source"], "manual")
        for field in ("ip", "mac", "evidence", "status", "hostname"):
            self.assertEqual(changed.get(field), before.get(field))
        self.assertFalse(self.window.paths)
        self.assertTrue(self.window.preferences.get("overrides"))
        self.assertEqual(self.window.graph.nodes[node_id].data_record["display_type"], "tv")

    def test_reset_removes_manual_fields_already_embedded_in_a_loaded_report(self):
        report = sample_report()
        node_id = "host:192.168.10.42"
        for record in report["devices"] + report["nodes"]:
            if record["id"] == node_id:
                record.update(display_name="历史人工标注", display_type="server", type_source="manual", name_source="manual")
        report["historical"] = True
        self.install_report(report, kind="load-report")
        self.window.select_node(node_id)
        self.assertEqual(self.window.detail_title.text(), "历史人工标注")
        self.window.reset_annotation()
        restored = self.window._find_node(node_id)
        self.assertNotEqual(restored["type_source"], "manual")
        self.assertNotEqual(restored["display_name"], "历史人工标注")
        self.assertEqual(restored["hostname"], "我的手机")

    def test_ip_only_name_survives_rescan_and_restart_until_reset(self):
        report = sample_report()
        scope = report["scope"]
        scope.update(interface="example-interface", original_cidr="192.168.10.0/24", gateway="192.168.10.1")
        interface = {"name": scope["interface"], "ipv4": scope["source_ip"], "prefixlen": 24,
                     "gateway": scope["gateway"], "is_up": True}
        snapshot = {"interfaces": [interface]}
        node_id = "host:192.168.10.42"
        for record in report["devices"] + report["nodes"]:
            if record["id"] == node_id:
                record["mac"] = None
        window = self.window
        self.install_report(report, snapshot=snapshot)
        window.graph.select_node(node_id)
        original_name = window.detail_title.text()
        original_type = window.graph.nodes[node_id].data_record["display_type"]
        manual_name = "客厅设备"
        window.name_edit.setText(manual_name)
        window.type_combo.setCurrentIndex(window.type_combo.findData("printer"))
        QTest.mouseClick(window.annotation_button, Qt.MouseButton.LeftButton)
        self.assertEqual(window.detail_title.text(), manual_name)
        self.assertEqual(window.graph.nodes[node_id].data_record["display_type"], "printer")

        with patch("netscope.gui.worker.run_job", side_effect=RuntimeError("synthetic failure")):
            QTest.mouseClick(window.scan_button, Qt.MouseButton.LeftButton)
            self.wait_for_job()
        self.assertEqual(window.detail_title.text(), manual_name)
        self.assertEqual(window.graph.nodes[node_id].data_record["display_type"], "printer")

        def scan(request, emit, _stop_event):
            preview = copy.deepcopy(report)
            preview["summary"]["in_progress"] = True
            preview["scope"].update(cidr="192.168.10.0/25", partial=True)
            emit({"type": "preview", "report": annotate_report(preview, request["overrides"])})
            return {"kind": "scan", "report": annotate_report(report, request["overrides"])}

        rendered = []

        def capture_name(current_report):
            card = window.graph.nodes[node_id]
            rendered.append((bool(current_report["summary"].get("in_progress")),
                             window.detail_title.text(), card.data_record["display_name"],
                             card.data_record["display_type"]))

        window.report_changed.connect(capture_name)
        with patch("netscope.gui.worker.run_job", side_effect=scan):
            QTest.mouseClick(window.scan_button, Qt.MouseButton.LeftButton)
            self.wait_for_job()
        self.assertEqual(rendered, [(True, manual_name, manual_name, original_type),
                                    (False, manual_name, manual_name, original_type)])

        persisted = Preferences(window.preferences.path)
        window.close()
        window.theme.deleteLater()
        window.deleteLater()
        self.window = MainWindow(persisted, auto_refresh=False)
        self.window.show()
        self.install_report(report, snapshot=snapshot)
        self.window.graph.select_node(node_id)
        self.assertEqual(self.window.detail_title.text(), manual_name)
        QTest.mouseClick(self.window.reset_annotation_button, Qt.MouseButton.LeftButton)
        with patch("netscope.gui.worker.run_job", side_effect=scan):
            QTest.mouseClick(self.window.scan_button, Qt.MouseButton.LeftButton)
            self.wait_for_job()
        self.assertEqual(self.window.detail_title.text(), original_name)
        self.assertNotIn(manual_name, self.window.graph.nodes[node_id].toolTip())

    def test_demo_export_and_pcap_do_not_replace_live_interface_choices(self):
        interface = {"name": "example-interface", "ipv4": "192.168.10.23", "prefixlen": 24,
                     "gateway": "192.168.10.1", "is_up": True}
        self.window._job_result({"kind": "interfaces", "snapshot": {"interfaces": [interface]}})
        for kind, snapshot in (("demo", {"interfaces": []}), ("export", {}),
                               ("import-pcap", {"interfaces": [{**interface, "name": "offline-capture"}]})):
            with self.subTest(kind=kind):
                self.install_report(kind=kind, snapshot=snapshot)
                self.assertEqual(self.window.interface_combo.currentData()["name"], "example-interface")
                self.assertTrue(self.window.scan_button.isEnabled())

    def test_sorted_filtered_table_click_selects_the_corresponding_graph_node(self):
        self.install_report()
        self.window.tabs.setCurrentIndex(1)
        self.window.device_table.sortByColumn(0, Qt.SortOrder.DescendingOrder)
        self.window.search_edit.setText("192.168.10.42")
        self.app.processEvents()
        self.assertEqual(self.window.device_proxy.rowCount(), 1)
        index = self.window.device_proxy.index(0, 0)
        point = self.window.device_table.visualRect(index).center()
        QTest.mouseClick(self.window.device_table.viewport(), Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, point)
        self.app.processEvents()
        self.assertEqual(self.window.selected_id, "host:192.168.10.42")
        self.assertTrue(self.window.graph.nodes["host:192.168.10.42"].isSelected())
        self.assertIn("192.168.10.42", self.window.detail_facts.text())

    def test_keyboard_table_selection_updates_details_and_graph(self):
        self.install_report()
        self.window.tabs.setCurrentIndex(1)
        self.window.device_table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.app.processEvents()
        first = self.window.device_proxy.index(0, 0)
        QTest.mouseClick(self.window.device_table.viewport(), Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, self.window.device_table.visualRect(first).center())
        QTest.keyClick(self.window.device_table, Qt.Key.Key_Down)
        self.app.processEvents()
        current = self.window.device_proxy.mapToSource(self.window.device_table.currentIndex())
        wanted = self.window.device_model.records[current.row()]["id"]
        self.assertEqual(self.window.selected_id, wanted)
        self.assertTrue(self.window.graph.nodes[wanted].isSelected())

    def test_historical_records_are_qualified_in_details_and_table(self):
        report = sample_report()
        report["historical"] = True
        self.install_report(report, kind="load-report")
        self.window.select_node("host:192.168.10.42")
        self.assertIn("当时响应", self.window.detail_facts.text())
        self.assertNotIn("本次响应", self.window.detail_facts.text())
        model = self.window.device_model
        row = next(i for i, record in enumerate(model.records) if record["id"] == "host:192.168.10.42")
        self.assertEqual(model.data(model.index(row, 4)), status_label("responded", True))
        self.assertEqual(model.data(model.index(row, 4), Qt.ItemDataRole.ForegroundRole), QColor(model.tokens["muted"]))

    def test_empty_import_clears_previous_device_details(self):
        self.install_report()
        self.window.select_node("host:192.168.10.42")
        empty = sample_report()
        empty.update(devices=[], nodes=[], edges=[], flows=[], historical=True)
        self.install_report(empty, kind="load-report")
        self.assertFalse(self.window.selected_id)
        self.assertFalse(self.window.detail_icon.isVisible())
        self.assertNotIn("192.168.10.42", self.window.detail_facts.text())
        self.assertFalse(self.window.annotation_button.isEnabled())
        self.assertFalse(self.window.graph.nodes)

    def test_demo_and_logical_nodes_cannot_open_native_connections(self):
        self.install_report(gui_demo_report(), kind="demo")
        self.window.select_node("host:192.168.10.42")
        with patch("netscope.gui.main.ConnectionDialog") as dialog:
            self.assertFalse(self.window.connection_button.isEnabled())
            self.assertFalse(self.window.connect_device())
            dialog.assert_not_called()
        self.install_report()
        segment = next(n["id"] for n in self.window.report["nodes"] if n["kind"] == "segment")
        self.window.select_node(segment)
        self.assertFalse(self.window.connection_button.isEnabled())

    def test_real_selection_opens_choices_with_selected_ip_only(self):
        self.install_report()
        self.window.select_node("host:192.168.10.42")
        with patch("netscope.gui.main.ConnectionDialog") as dialog:
            self.assertTrue(self.window.connection_button.isEnabled())
            self.assertTrue(self.window.connect_device())
            passed = dialog.call_args.args[0]
            self.assertEqual(passed["ip"], "192.168.10.42")
            self.assertIsNot(passed, self.window._find_node(self.window.selected_id))
            self.assertTrue(dialog.call_args.kwargs["allow_connection"])
            dialog.return_value.exec.assert_called_once()
        self.window.busy = True
        try:
            self.window._update_actions()
            with patch("netscope.gui.main.ConnectionDialog") as dialog:
                self.assertFalse(self.window.connection_button.isEnabled())
                self.assertFalse(self.window.connect_device())
                dialog.assert_not_called()
        finally:
            self.window.busy = False

    def test_double_click_device_opens_choices_without_changing_zoom(self):
        self.install_report()
        graph = self.window.graph
        graph.fit_graph()
        self.app.processEvents()
        item = graph.nodes["host:192.168.10.42"]
        pos = graph.mapFromScene(item.sceneBoundingRect().center())
        scale = graph.transform().m11()
        with patch("netscope.gui.main.ConnectionDialog") as dialog:
            QTest.mouseDClick(graph.viewport(), Qt.MouseButton.LeftButton,
                             Qt.KeyboardModifier.NoModifier, pos)
            self.app.processEvents()
            dialog.assert_called_once()
            self.assertEqual(dialog.call_args.args[0]["ip"], "192.168.10.42")
        self.assertEqual(graph.transform().m11(), scale)

    def test_live_local_graph_and_table_double_click_open_local_root(self):
        self.install_report()
        window = self.window
        local = next(node for node in window.report["devices"] if node["kind"] == "local")
        self.assertEqual("打开本机根目录", window.connection_button.accessibleName())
        graph = window.graph
        graph.fit_graph()
        self.app.processEvents()
        point = graph.mapFromScene(graph.nodes[local["id"]].sceneBoundingRect().center())
        with patch("netscope.gui.main.QDesktopServices.openUrl", return_value=True) as opener, \
                patch("netscope.gui.main.ConnectionDialog") as dialog:
            QTest.mouseDClick(graph.viewport(), Qt.MouseButton.LeftButton, pos=point)
            window.tabs.setCurrentWidget(window.device_table)
            model = window.device_model
            index = next(i for i, node in enumerate(model.records) if node["id"] == local["id"])
            target = window.device_proxy.mapFromSource(model.index(index, 0))
            window.device_table.scrollTo(target)
            self.app.processEvents()
            viewport = window.device_table.viewport()
            point = window.device_table.visualRect(target).center()
            QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=point)
            QTest.mouseDClick(viewport, Qt.MouseButton.LeftButton, pos=point)
            self.assertEqual(2, opener.call_count)
            for call in opener.call_args_list:
                self.assertEqual(QDir.rootPath(), call.args[0].toLocalFile())
            dialog.assert_not_called()

    def test_historical_local_record_does_not_open_current_root(self):
        report = sample_report()
        report["historical"] = True
        self.install_report(report, kind="load-report")
        local = next(node for node in self.window.report["devices"] if node["kind"] == "local")
        self.window.select_node(local["id"])
        self.assertEqual("连接设备", self.window.connection_button.accessibleName())
        with patch("netscope.gui.main.QDesktopServices.openUrl") as opener, \
                patch("netscope.gui.main.ConnectionDialog") as dialog:
            self.assertTrue(self.window.connect_device())
            opener.assert_not_called()
            dialog.assert_called_once()

    def test_access_view_counts_only_explicit_memberships_and_allows_uplinks(self):
        self.install_report()
        window = self.window
        access = window.access_view
        window.tabs.setCurrentWidget(access)
        gateway = next(device for device in window.report["devices"] if device["kind"] == "gateway")
        endpoint = next(device for device in window.report["devices"] if device["kind"] == "local")
        gateway_id, endpoint_id = gateway["id"], endpoint["id"]
        self.assertEqual(1, access.tree.topLevelItemCount())
        self.assertIn("0 个接入点", access.summary.text())
        self.assertEqual("待归属", access._items[endpoint_id].text(1))
        access.tree.setCurrentItem(access._items[gateway_id])
        QTest.mouseClick(access.role_button, Qt.MouseButton.LeftButton)
        self.assertEqual("移除接入点", access.role_button.text())
        with patch("netscope.gui.access_view.QInputDialog") as dialog:
            dialog.DialogCode.Accepted = 1
            dialog.return_value.exec.return_value = 1
            dialog.return_value.textValue.return_value = "AirPort Time Capsule"
            QTest.mouseClick(access.add_button, Qt.MouseButton.LeftButton)
        manual = next(node_id for node_id in access._points if node_id != gateway_id)
        access.parent_combo.setCurrentIndex(access.parent_combo.findData(gateway_id))
        QTest.mouseClick(access.assign_button, Qt.MouseButton.LeftButton)
        self.assertIs(access._items[manual].parent(), access._items[gateway_id])
        self.assertIn("1 个下级接入点", access._items[gateway_id].text(1))
        access.tree.setCurrentItem(access._items[endpoint_id])
        access.parent_combo.setCurrentIndex(access.parent_combo.findData(manual))
        QTest.mouseClick(access.assign_button, Qt.MouseButton.LeftButton)
        self.assertIs(access._items[endpoint_id].parent(), access._items[manual])
        self.assertEqual("手动确认", access._items[endpoint_id].text(1))
        self.assertIn("1 个直连终端", access._items[manual].text(1))
        self.assertIn("1 个已归属终端", access.summary.text())
        self.assertEqual(0, len(window.report.get("manual_access", [])))
        access.tree.setCurrentItem(access._items[gateway_id])
        access.parent_combo.setCurrentIndex(access.parent_combo.findData(manual))
        QTest.mouseClick(access.assign_button, Qt.MouseButton.LeftButton)
        self.assertIn("不能形成循环", access.error.text())
        self.assertIsNone(access._items[gateway_id].parent())
        access.tree.setCurrentItem(access._items[manual])
        QTest.mouseClick(access.role_button, Qt.MouseButton.LeftButton)
        self.assertNotIn(manual, access._items)
        self.assertEqual("待归属", access._items[endpoint_id].text(1))
        self.assertNotEqual(manual, window.selected_id)

    def test_device_details_preserve_local_os_and_save_only_manual_remote_version(self):
        report = sample_report()
        local = next(node for node in report["devices"] if node["kind"] == "local")
        local.update(os_version="macOS 15.7", os_version_source="local-system")
        self.install_report(report)
        self.assertIn("macOS 15.7 · 本机系统", self.window.detail_facts.text())
        self.assertFalse(self.window.os_version_edit.isVisible())
        self.window.select_node("host:192.168.10.42")
        self.assertIn("系统版本  未识别", self.window.detail_facts.text())
        self.assertTrue(self.window.os_version_edit.isVisible())
        self.window.os_version_edit.setText("Example OS 1.2")
        self.window.set_language("en", persist=False)
        self.assertEqual("Example OS 1.2", self.window.os_version_edit.text())
        self.window.apply_annotation()
        self.assertIn("Example OS 1.2 · Manual entry", self.window.detail_facts.text())
        self.window.reset_annotation()
        self.assertIn("System version  Unknown", self.window.detail_facts.text())
        gateway = next(node for node in self.window.report["devices"] if node["kind"] == "gateway")
        self.window.select_node(gateway["id"])
        self.window.os_version_edit.setText("Example firmware 2.0")
        self.window.apply_annotation()
        self.assertIn("Example firmware 2.0 · Manual entry", self.window.detail_facts.text())
        self.window.select_node(local["id"])
        self.assertIn("macOS 15.7 · Local system", self.window.detail_facts.text())

    def test_compact_window_does_not_clip_the_graph_or_its_demo_nodes(self):
        self.install_report(gui_demo_report(), kind="demo")
        self.window.resize(1120, 760)
        self.app.processEvents()
        graph = self.window.graph
        graph.fit_graph()
        self.app.processEvents()
        visible = graph.viewport().visibleRegion().boundingRect()
        self.assertEqual(visible, graph.viewport().rect())
        self.assertEqual(len(graph.nodes), 9)
        for node_id, item in graph.nodes.items():
            with self.subTest(node_id=node_id):
                mapped = graph.mapFromScene(item.sceneBoundingRect()).boundingRect()
                self.assertTrue(visible.adjusted(-1, -1, 1, 1).contains(mapped))


if __name__ == "__main__":
    unittest.main()
