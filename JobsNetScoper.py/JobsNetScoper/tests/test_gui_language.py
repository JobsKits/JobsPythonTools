"""Language changes remain presentation-only, including during a live GUI job."""

from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from netscope.gui.entry import add_arguments
from netscope.gui.i18n import current_language, language_options, localized_device_name, set_language, tr
from netscope.gui.preferences import Preferences, annotate_report, session_annotation_key

try:
    from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
    from PySide6.QtGui import QFontMetrics, QTextCursor
    from PySide6.QtTest import QSignalSpy, QTest
    from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFrame, QScrollArea, QStyle, QStyleOptionButton
    from netscope.gui.main import CaptureContextDialog, MainWindow
    from netscope.gui.service import gui_demo_report
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False


LANGUAGE_CODES = ("system", "zh_CN", "zh_TW", "bo", "en", "ja", "fr", "es", "de", "ru", "ko")


class LanguagePreferencesTests(unittest.TestCase):
    """Settings migration and argument parsing work without creating Qt widgets."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="JobsNetScoper-language-settings-")
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "config.json"

    def test_new_settings_follow_system_and_existing_chinese_choice_survives(self):
        self.assertEqual("system", Preferences(self.path).get("language"))
        self.path.write_text(json.dumps({"language": "zh_CN"}), encoding="utf-8")
        self.assertEqual("zh_CN", Preferences(self.path).get("language"))
        self.path.write_text(json.dumps({"language": "unsupported"}), encoding="utf-8")
        self.assertEqual("system", Preferences(self.path).get("language"))

    def test_all_choices_round_trip_and_invalid_choice_does_not_mutate_settings(self):
        settings = Preferences(self.path)
        self.assertEqual(set(LANGUAGE_CODES), {code for _label, code in language_options()})
        for code in LANGUAGE_CODES:
            with self.subTest(code=code):
                settings.set("language", code)
                settings.flush()
                self.assertEqual(code, Preferences(self.path).get("language"))
        for invalid in ("unsupported", "", None, [], 1):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                settings.set("language", invalid)
        self.assertEqual("ko", settings.get("language"))

    def test_gui_cli_accepts_the_same_language_choices(self):
        parser = argparse.ArgumentParser()
        add_arguments(parser)
        for code in LANGUAGE_CODES:
            self.assertEqual(code, parser.parse_args(["--demo", "--language", code]).language)

    def test_legacy_manual_and_generated_names_keep_distinct_provenance(self):
        device = {"id": "host:192.0.2.8", "ip": "192.0.2.8", "kind": "device"}
        legacy = {**device, "display_name": "未知设备", "display_type": "phone", "type_source": "manual"}
        saved = annotate_report({"mode": "observe", "devices": [legacy], "nodes": []})
        self.assertEqual("manual", saved["devices"][0]["name_source"])
        generated = annotate_report({"mode": "observe", "devices": [device], "nodes": []})
        icon_only = annotate_report(generated, {session_annotation_key(device): {"device_type": "phone"}})
        reopened = annotate_report(icon_only)
        self.assertEqual("generated", reopened["devices"][0]["name_source"])
        self.assertEqual("manual", reopened["devices"][0]["type_source"])
        set_language("en")
        try:
            self.assertEqual("未知设备", localized_device_name(saved["devices"][0]))
            self.assertEqual(tr("未知设备"), localized_device_name(reopened["devices"][0]))
        finally:
            set_language("zh_CN")


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is optional for CLI-only installations")
class LanguageWindowTests(unittest.TestCase):
    """Exercise the real widgets and QThread with synthetic, network-free data."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="JobsNetScoper-language-window-")
        self.root = Path(self.temporary.name)
        preferences = Preferences(self.root / "config.json")
        preferences.set("language", "zh_CN")
        preferences.flush()
        self.window = MainWindow(preferences, auto_refresh=False)
        self.window.show()
        self.app.processEvents()
        self.worker_release = None

    def tearDown(self):
        if self.worker_release:
            self.worker_release.set()
        if self.window.job:
            self.window.job.cancel()
            self.window.job.wait(2000)
            self.app.processEvents()
        self.window.close()
        self.window.theme.deleteLater()
        self.window.deleteLater()
        self.app.processEvents()
        self.temporary.cleanup()
        set_language("zh_CN")

    def install_report(self, report=None):
        report = report or gui_demo_report()
        self.window._job_kind = "demo"
        self.window._job_result({"kind": "demo", "report": report,
                                 "paths": {"html": str(self.root / "current.html")}})
        self.app.processEvents()

    def choose(self, code):
        self.window.language_combo.setCurrentIndex(self.window.language_combo.findData(code))
        self.app.processEvents()
        QTest.qWait(10)  # Qt refreshes standard dialog buttons through queued locale events.

    def test_selector_relabels_static_dynamic_and_accessible_text_in_every_language(self):
        self.install_report()
        window = self.window
        original_choices = {window.language_combo.itemData(i): window.language_combo.itemText(i)
                            for i in range(window.language_combo.count())}
        self.assertEqual(set(LANGUAGE_CODES), set(original_choices))
        for code in LANGUAGE_CODES[1:]:
            with self.subTest(code=code):
                self.choose(code)
                self.assertEqual(code, current_language())
                self.assertEqual(code, Preferences(window.preferences.path).get("language"))
                self.assertEqual(" ".join(tr("开始扫描").split()), " ".join(window.scan_button.text().split()))
                self.assertEqual(tr("界面语言"), window.language_combo.accessibleName())
                self.assertEqual(tr("演示数据"), window.mode_badge.text())
                self.assertEqual(tr("已完成"), window.progress_label.text())
                self.assertEqual(tr("文件"), window.menuBar().actions()[0].text())
                self.assertEqual(tr("设备清单  {count}", count=len(window.report["devices"])), window.tabs.tabText(1))
                self.assertEqual(tr("IP 地址"), window.device_model.headerData(0, Qt.Orientation.Horizontal))
                self.assertEqual(tr("输入便于识别的名称"), window.name_edit.placeholderText())
                self.assertEqual(tr("跟随系统"), window.language_combo.itemText(0))
                for choice in LANGUAGE_CODES[1:]:
                    self.assertEqual(original_choices[choice], window.language_combo.itemText(window.language_combo.findData(choice)))

    def test_system_choice_resolves_locale_but_persists_system(self):
        with patch("netscope.gui.i18n.system_language", return_value="ja"):
            self.choose("system")
        self.assertEqual("ja", current_language())
        self.assertEqual("system", self.window.language_combo.currentData())
        self.assertEqual("system", Preferences(self.window.preferences.path).get("language"))
        with patch("netscope.gui.i18n.system_language", return_value="de"):
            QApplication.sendEvent(self.window, QEvent(QEvent.Type.LocaleChange))
            QTest.qWait(10)
        self.assertEqual("de", current_language())
        self.choose("en")
        with patch("netscope.gui.i18n.system_language", return_value="ko"):
            QApplication.sendEvent(self.window, QEvent(QEvent.Type.LocaleChange))
            QTest.qWait(10)
        self.assertEqual("en", current_language())

    def test_switch_keeps_graph_selection_edits_reports_theme_filters_and_log_scrollback(self):
        self.install_report()
        window = self.window
        node_id = "host:192.168.10.42"
        window.graph.select_node(node_id)
        window.theme_combo.setCurrentIndex(window.theme_combo.findData("dark"))
        window.tabs.setCurrentIndex(1)
        window.search_edit.setText("192.168.10.42")
        window.name_edit.setText("Unstored <b>用户名称</b>")
        window.name_edit.setSelection(2, 7)
        window.type_combo.setCurrentIndex(window.type_combo.findData("tv"))
        window.timeout.setValue(1.6)
        window.graph.nodes[node_id].setPos(window.graph.nodes[node_id].pos() + QPointF(43, -17))
        window.graph.zoom_in()
        window.logs.clear()
        for index in range(180):
            window.logs.append("INFO", f"external diagnostic {index:03d}")
        self.app.processEvents()
        log_bar = window.logs.view.verticalScrollBar()
        window.logs.follow.setChecked(False)
        log_bar.setValue(12)
        cursor = QTextCursor(window.logs.view.document())
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        cursor.movePosition(QTextCursor.MoveOperation.NextBlock, QTextCursor.MoveMode.MoveAnchor, 13)
        cursor.select(QTextCursor.SelectionType.LineUnderCursor)
        window.logs.view.setTextCursor(cursor)
        log_bar.setValue(12)
        selected_log = window.logs.view.textCursor().selectedText()
        selected_name = window.name_edit.selectedText()
        before_report = copy.deepcopy(window.report)
        before_raw = copy.deepcopy(window.raw_report)
        report_object, raw_object, graph_object = window.report, window.raw_report, window.graph
        before_nodes = dict(window.graph.nodes)
        before_positions = {key: item.pos() for key, item in before_nodes.items()}
        transform = window.graph.transform()
        records = list(window.logs.records)
        paths = dict(window.paths)
        changes = QSignalSpy(window.report_changed)
        self.choose("en")
        self.assertEqual("dark", window.theme.mode)
        self.assertIs(report_object, window.report)
        self.assertIs(raw_object, window.raw_report)
        self.assertIs(graph_object, window.graph)
        self.assertEqual(before_report, window.report)
        self.assertEqual(before_raw, window.raw_report)
        self.assertEqual(paths, window.paths)
        self.assertEqual(0, changes.count())
        self.assertEqual(node_id, window.selected_id)
        self.assertEqual("Unstored <b>用户名称</b>", window.name_edit.text())
        self.assertEqual(selected_name, window.name_edit.selectedText())
        self.assertEqual("tv", window.type_combo.currentData())
        self.assertEqual(1.6, window.timeout.value())
        self.assertEqual(1, window.tabs.currentIndex())
        self.assertEqual("192.168.10.42", window.search_edit.text())
        self.assertEqual(1, window.device_proxy.rowCount())
        self.assertEqual(transform, window.graph.transform())
        for key, item in before_nodes.items():
            self.assertIs(item, window.graph.nodes[key])
            self.assertEqual(before_positions[key], item.pos())
        self.assertTrue(window.graph.nodes[node_id].isSelected())
        self.assertEqual(records, list(window.logs.records))
        self.assertEqual(12, log_bar.value())
        self.assertFalse(window.logs.follow.isChecked())
        self.assertEqual(selected_log, window.logs.view.textCursor().selectedText())
        self.choose("fr")
        self.assertEqual(1.6, window.timeout.value())
        self.assertIn(",", window.timeout.text())

    def test_language_switch_never_restarts_or_cancels_a_running_worker(self):
        self.install_report()
        entered = threading.Event()
        self.worker_release = threading.Event()

        def fake_job(request, emit, stop):
            entered.set()
            emit({"type": "progress", "phase": "已处理", "done": 12, "total": 100})
            self.worker_release.wait(3)
            return {"kind": request["kind"], "cancelled": stop.is_set()}

        with patch("netscope.gui.worker.run_job", side_effect=fake_job) as service:
            self.assertTrue(self.window.start_job({"kind": "sniff"}))
            self.assertTrue(entered.wait(1))
            self.app.processEvents()
            worker = self.window.job
            self.choose("en")
            self.assertIs(worker, self.window.job)
            self.assertTrue(worker.isRunning())
            self.assertTrue(self.window.busy)
            self.assertFalse(worker.stop_event.is_set())
            self.assertFalse(self.window.scan_button.isEnabled())
            self.assertFalse(self.window.name_edit.isEnabled())
            self.assertTrue(self.window.language_combo.isEnabled())
            self.assertEqual(12, self.window.progress.value())
            self.assertIn(tr("已处理"), self.window.progress_label.text())
            self.window.cancel_job()
            self.choose("de")
            self.assertFalse(self.window.stop_button.isEnabled())
            self.assertTrue(worker.stop_event.is_set())
            self.assertEqual(tr("正在停止并整理已获取结果…"), self.window.progress_label.text())
            self.worker_release.set()
            deadline = time.monotonic() + 3
            while self.window.busy and time.monotonic() < deadline:
                QTest.qWait(10)
            self.assertFalse(self.window.busy)
            self.assertEqual(1, service.call_count)

    def test_dialog_and_historical_context_retranslate_without_changing_input(self):
        report = gui_demo_report()
        report["historical"] = True
        report["mode"] = "pcap"
        self.install_report(report)
        dialog = CaptureContextDialog({"ipv4": "192.0.2.7", "prefixlen": 24}, self.window)
        dialog.local_ip.setText("192.0.2.19")
        self.choose("fr")
        self.assertEqual("192.0.2.19", dialog.local_ip.text())
        self.assertEqual(tr("抓包文件的网络环境"), dialog.windowTitle())
        self.assertEqual(tr("抓包时本机 IPv4"), dialog.local_ip.accessibleName())
        buttons = dialog.findChild(QDialogButtonBox)
        self.assertEqual(tr("开始分析"), buttons.button(QDialogButtonBox.StandardButton.Ok).text())
        self.assertEqual(tr("取消"), buttons.button(QDialogButtonBox.StandardButton.Cancel).text())
        self.assertEqual(tr("历史快照"), self.window.mode_badge.text())
        self.assertIn("202", self.window.banner.text())
        dialog.deleteLater()

    def test_actual_hostnames_manual_names_and_raw_evidence_stay_verbatim(self):
        report = gui_demo_report()
        report["mode"] = "scan"
        node_id = "host:192.168.10.42"
        for item in report["devices"] + report["nodes"]:
            item.pop("demo_type", None)
            if item["id"] == node_id:
                item.pop("display_name", None)
                item.pop("name_source", None)
                item["hostname"] = "默认网关"
                item["evidence"] = [{"source": "raw-source", "confidence": "raw-confidence",
                                     "detail": "配置记录 <b>observed bytes</b>", "timestamp": "2026-01-02T03:04:05Z"}]
        self.install_report(report)
        self.window.select_node(node_id)
        self.choose("en")
        self.assertEqual("默认网关", self.window.detail_title.text())
        self.assertIn("配置记录 <b>observed bytes</b>", self.window.evidence_box.toPlainText())
        self.assertIn("2026-01-02T03:04:05Z", self.window.evidence_box.toPlainText())
        self.window.name_edit.setText("未知设备")
        self.window.apply_annotation()
        self.choose("ja")
        self.assertEqual("未知设备", self.window.detail_title.text())

    def test_compact_long_languages_keep_the_entire_canvas_viewport_visible(self):
        self.install_report()
        self.window.resize(1120, 760)
        for code in LANGUAGE_CODES:
            with self.subTest(code=code):
                self.choose(code)
                graph = self.window.graph
                graph.fit_graph()
                self.app.processEvents()
                self.assertEqual(1120, self.window.width())
                badge = QRect(self.window.mode_badge.mapTo(self.window.header, QPoint()), self.window.mode_badge.size())
                theme = QRect(self.window.theme_combo.mapTo(self.window.header, QPoint()), self.window.theme_combo.size())
                language = QRect(self.window.language_combo.mapTo(self.window.header, QPoint()), self.window.language_combo.size())
                self.assertEqual(badge.center().y(), theme.center().y())
                self.assertEqual(theme.center().y(), language.center().y())
                self.assertLess(badge.right(), theme.left())
                self.assertLess(theme.right(), language.left())
                self.assertTrue(self.window.header.rect().contains(language))
                self.assertTrue(self.window.appearance_label.isVisible())
                self.assertTrue(self.window.language_label.isVisible())
                area = self.window.findChild(QFrame, "controlPanel").findChild(QScrollArea)
                self.assertLessEqual(area.widget().width(), area.viewport().width())
                if code == "bo":
                    self.assertGreaterEqual(self.window.name_edit.height(), QFontMetrics(self.app.font()).height() + 16)
                self.assertEqual(graph.viewport().rect(), graph.viewport().visibleRegion().boundingRect())
                visible = graph.viewport().rect().adjusted(-1, -1, 1, 1)
                for item in graph.nodes.values():
                    self.assertTrue(visible.contains(graph.mapFromScene(item.sceneBoundingRect()).boundingRect()))

    def test_wrapped_actions_have_room_for_every_rendered_text_line(self):
        self.window.resize(1120, 760)
        for code in ("en", "fr"):
            with self.subTest(code=code):
                self.choose(code)
                button = self.window.sniff_button
                self.assertNotIn("\n", button.text())
                option = QStyleOptionButton()
                button.initStyleOption(option)
                contents = button.style().subElementRect(QStyle.SubElement.SE_PushButtonContents, option, button)
                text_bounds = button.fontMetrics().boundingRect(
                    QRect(0, 0, contents.width(), 1000), Qt.AlignmentFlag.AlignCenter, button.text())
                self.assertGreaterEqual(contents.height(), text_bounds.height())


if __name__ == "__main__":
    unittest.main()
