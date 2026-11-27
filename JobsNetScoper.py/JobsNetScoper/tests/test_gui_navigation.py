"""Real/demo navigation and incremental capture recovery, without network I/O."""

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
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
    from netscope.gui.main import CaptureRepairDialog, MainWindow
    from netscope.gui.preferences import Preferences, annotate_report
    from netscope.gui.service import gui_demo_report
    from netscope.capture_permissions import CaptureAccess, CaptureRepairResult
    from netscope.passive import CapturePermissionRequired
    from netscope.topology import build_report, make_scope
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False


def real_fixture(in_progress=False):
    interface = {"name": "en0", "ipv4": "192.168.1.15", "prefixlen": 24,
                 "mac": "02:11:22:33:44:55", "gateway": "192.168.1.1", "is_up": True}
    snapshot = {"hostname": "Fixture Mac", "platform": "Darwin", "interfaces": [interface],
                "neighbors": [], "routes": [], "warnings": [], "local_device_type": "laptop"}
    scope, _targets, _warnings = make_scope(interface, None, 254, active=True)
    report = build_report(snapshot, interface, scope, mode="scan")
    report.setdefault("summary", {})["in_progress"] = in_progress
    return snapshot, report


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is optional for CLI-only installations")
class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        preferences = Preferences(Path(self.temporary.name) / "config.json")
        preferences.set("language", "zh_CN")
        self.window = MainWindow(preferences, auto_refresh=False)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        if self.window.job:
            self.window.job.cancel()
            self.window.job.wait(2000)
            self.app.processEvents()
        self.window.busy = False
        self.window.close()
        self.window.theme.deleteLater()
        self.window.deleteLater()
        self.app.processEvents()
        self.temporary.cleanup()

    def finish_job(self):
        deadline = time.monotonic() + 4
        while self.window.busy and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertFalse(self.window.busy)

    def install_real(self):
        snapshot, report = real_fixture()
        self.window._job_kind = "scan"
        paths = {"html": str(Path(self.temporary.name) / "real.html")}
        self.window._job_result({"kind": "scan", "snapshot": snapshot, "report": report, "paths": paths})
        self.app.processEvents()
        return copy.deepcopy(self.window.report), paths

    def test_demo_button_returns_exact_real_report_and_view_without_rescan(self):
        real, paths = self.install_real()
        window = self.window
        node_id = "host:192.168.1.15"
        window.graph.select_node(node_id)
        window.graph.nodes[node_id].setPos(QPointF(415, 280))
        window.graph._zoom(1.2)
        transform = window.graph.transform()
        window.search_edit.setText("192.168.1")
        window.tabs.setCurrentIndex(1)
        demo = {"kind": "demo", "report": gui_demo_report(), "paths": {"html": "/demo.html"}}
        with patch("netscope.gui.worker.run_job", return_value=demo) as backend:
            QTest.mouseClick(window.demo_button, Qt.MouseButton.LeftButton)
            self.finish_job()
            self.assertEqual("demo", window.report["mode"])
            self.assertEqual("返回真实网络", window.demo_button.accessibleName())
            window.graph.relayout()
            window.search_edit.setText("phone")
            QTest.mouseClick(window.demo_button, Qt.MouseButton.LeftButton)
            self.app.processEvents()
            self.assertEqual(1, backend.call_count, "Returning to real data must not start a job")
        self.assertEqual(real, window.report)
        self.assertEqual(paths, window.paths)
        self.assertEqual(node_id, window.selected_id)
        self.assertEqual(QPointF(415, 280), window.graph.nodes[node_id].pos())
        self.assertEqual(transform, window.graph.transform())
        self.assertEqual("192.168.1", window.search_edit.text())
        self.assertEqual(1, window.tabs.currentIndex())
        self.assertEqual("演示拓扑", window.demo_button.text())
        window.tabs.setCurrentIndex(0)
        self.app.processEvents()
        self.assertEqual(transform, window.graph.transform())
        self.assertTrue(window.graph._zoom_has_padding)

    def test_first_demo_can_exit_to_real_empty_workspace(self):
        self.window._job_kind = "demo"
        self.window._job_result({"kind": "demo", "report": gui_demo_report()})
        self.window._update_actions()
        QTest.mouseClick(self.window.demo_button, Qt.MouseButton.LeftButton)
        self.assertIsNone(self.window.report)
        self.assertFalse(self.window.graph.nodes)
        self.assertEqual("等待发现", self.window.mode_badge.text())
        self.assertFalse(self.window.export_button.isEnabled())
        self.window.set_language("en", persist=False)
        self.assertEqual("", self.window.evidence_box.toPlainText())

    def test_scan_preview_replaces_demo_and_retains_partial_results_on_error(self):
        self.window._job_kind = "demo"
        self.window._job_result({"kind": "demo", "report": gui_demo_report(), "paths": {"html": "/demo.html"}})
        snapshot, report = real_fixture(in_progress=True)
        self.window.busy = True
        self.window._job_kind = "scan"
        self.window._job_event({"type": "preview", "snapshot": snapshot, "report": report})
        self.assertEqual({"192.168.1.1", "192.168.1.15"}, {d["ip"] for d in self.window.report["devices"]})
        self.assertEqual("正在扫描", self.window.mode_badge.text())
        self.assertFalse(self.window.paths)
        self.assertFalse(self.window.export_button.isEnabled())
        self.window.graph.nodes["host:192.168.1.15"].setPos(QPointF(415, 280))
        self.window._job_event({"type": "preview", "snapshot": snapshot, "report": report})
        self.assertEqual(QPointF(415, 280), self.window.graph.nodes["host:192.168.1.15"].pos())
        self.window._job_error("fixture failed", "fixture traceback")
        self.window._job_finished()
        self.assertEqual("scan", self.window.report["mode"])
        self.assertTrue(self.window.report["scope"]["partial"])
        self.assertFalse(self.window.report["summary"]["in_progress"])
        self.assertTrue(self.window.export_button.isEnabled())
        self.assertIn("fixture failed", self.window.banner.text())

    def test_permissions_are_actionable_without_automatic_authorization(self):
        real, paths = self.install_real()
        access = CaptureAccess("macos", "permission_required", "fixture denied", True, "/dev/bpf0")
        exception = CapturePermissionRequired(access, "fixture denied")

        def denied_job(_request, emit, _stop):
            snapshot, preview = real_fixture(in_progress=True)
            preview["mode"] = "sniff"
            emit({"type": "preview", "report": preview, "snapshot": snapshot})
            raise exception

        def fail_sniff():
            self.window.start_job({"kind": "sniff"})
            self.finish_job()
            dialog = next(child for child in self.window.findChildren(CaptureRepairDialog) if child.isVisible())
            cancel, confirm = dialog.findChildren(QPushButton)
            self.assertEqual(("取消", "修复抓包权限"), (cancel.text(), confirm.text()))
            self.assertLess(cancel.geometry().right(), confirm.geometry().left())
            self.assertTrue(cancel.isDefault())
            self.assertEqual(real, self.window.report)
            self.assertEqual(paths, self.window.paths)
            return cancel, confirm

        self.assertFalse(self.window.findChildren(CaptureRepairDialog))
        with patch("netscope.gui.worker.run_job", side_effect=denied_job), \
             patch("netscope.capture_permissions.repair_macos_bpf_access") as repair:
            cancel, _ = fail_sniff()
            repair.assert_not_called()
            QTest.mouseClick(cancel, Qt.MouseButton.LeftButton)
            repair.assert_not_called()
        ready = CaptureAccess("macos", "ready", "fixture ready")
        with patch("netscope.gui.worker.run_job", side_effect=denied_job), \
             patch("netscope.capture_permissions.repair_macos_bpf_access", return_value=CaptureRepairResult("repaired", "fixture repaired", ready)) as repair:
            _, confirm = fail_sniff()
            QTest.mouseClick(confirm, Qt.MouseButton.LeftButton)
            self.finish_job()
            repair.assert_called_once_with()
        self.assertFalse(any(dialog.isVisible() for dialog in self.window.findChildren(CaptureRepairDialog)))
        self.assertTrue(self.window._last_success)

    def test_diagnostics_and_scan_denial_do_not_open_the_repair_dialog(self):
        access = CaptureAccess("macos", "permission_required", "fixture denied", True, "/dev/bpf0")
        with patch("netscope.gui.worker.run_job", return_value={"kind": "doctor", "diagnostics": {"capture_access": access.as_dict()}}):
            self.window.start_job({"kind": "doctor"})
            self.finish_job()
        with patch("netscope.gui.worker.run_job", side_effect=CapturePermissionRequired(access)):
            self.window.start_job({"kind": "scan"})
            self.finish_job()
        self.assertFalse(self.window.findChildren(CaptureRepairDialog))


if __name__ == "__main__":
    unittest.main()
