"""Offline localization contracts, evidence preservation and bundled fonts."""
from __future__ import annotations

import ast
from collections import Counter
import copy
from importlib.resources import files
import json
import os
from pathlib import Path
import re
from string import Formatter
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from netscope.gui import i18n

try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont, QRawFont
    from PySide6.QtTest import QSignalSpy
    from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFileDialog
    from netscope.gui.log_panel import LogPanel
    from netscope.gui.tables import RecordsModel
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False


def fields(text):
    return Counter((field, spec, conversion) for _, field, spec, conversion in Formatter().parse(text)
                   if field is not None)


class CatalogTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("zh_CN")

    def test_all_ten_catalogs_are_complete_and_keep_placeholders_and_filters(self):
        canonical = i18n.catalog("zh_CN")
        self.assertGreater(len(canonical), 300)
        for code in i18n.SUPPORTED_LANGUAGES:
            with self.subTest(code=code):
                translated = i18n.catalog(code)
                self.assertEqual(set(canonical), set(translated))
                for source, value in translated.items():
                    self.assertTrue(value.strip(), (code, source))
                    self.assertEqual(fields(source), fields(value), (code, source))
                    self.assertEqual(source.count("\n"), value.count("\n"), (code, source))
                    self.assertEqual(re.findall(r"\*\.[a-zA-Z0-9]+", source),
                                     re.findall(r"\*\.[a-zA-Z0-9]+", value), (code, source))

    def test_literal_translation_calls_have_catalog_entries(self):
        root = Path(__file__).resolve().parents[1] / "src/netscope/gui"
        known = i18n.catalog("zh_CN")
        missing = []
        for path in root.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr" and node.args:
                    source = node.args[0]
                    if isinstance(source, ast.Constant) and isinstance(source.value, str) and source.value not in known:
                        missing.append((path.name, node.lineno, source.value))
        self.assertEqual([], missing)

    def test_language_aliases_and_self_names_are_stable(self):
        cases = {"zh-Hant-HK": "zh_TW", "zh_Hans_CN.UTF-8": "zh_CN", "zh-Hans-HK": "zh_CN", "fr_CA": "fr",
                 "ja-JP": "ja", "bo_CN": "bo", "ru_RU": "ru", "unknown": "system",
                 None: "system", "auto": "system"}
        for value, expected in cases.items():
            self.assertEqual(expected, i18n.normalize_language(value))
        original = dict((code, name) for name, code in i18n.LANGUAGES)
        for code in i18n.SUPPORTED_LANGUAGES:
            i18n.set_language(code)
            options = i18n.language_options()
            self.assertEqual((i18n.tr("跟随系统"), "system"), options[0])
            self.assertEqual(original, dict((code, name) for name, code in options[1:]))

    def test_follow_system_prefers_macos_display_languages_over_process_locale(self):
        with patch.object(i18n.sys, "platform", "darwin"), \
             patch.object(i18n, "_macos_preferred_languages", return_value=["it-IT", "zh-Hans-CN", "en-CN"]), \
             patch.object(i18n.locale, "getlocale", return_value=("en_US", "UTF-8")):
            self.assertEqual("zh_CN", i18n.set_language("system"))
            self.assertEqual("de", i18n.set_language("de"))
            self.assertEqual("zh_CN", i18n.set_language("system"))

    def test_runtime_templates_and_raw_diagnostics(self):
        raw = "PermissionError: [Errno 13] /tmp/用户/未知设备.pcap; raw <b>bytes</b>"
        for code in i18n.SUPPORTED_LANGUAGES:
            i18n.set_language(code)
            self.assertEqual(raw, i18n.translate_text(raw))
            self.assertEqual(i18n.tr("日志保存失败：") + raw,
                             i18n.translate_text("日志保存失败：" + raw))
            for suffix in ("/tmp/a  b.log", "/tmp/未知设备…", "disk  full"):
                self.assertEqual(i18n.tr("日志已保存：") + suffix,
                                 i18n.translate_text("日志已保存：" + suffix))
            text = "已更新 192.0.2.1 的显示名称和设备图标。"
            self.assertEqual(i18n.tr("已更新 {device} 的显示名称和设备图标。", device="192.0.2.1"),
                             i18n.translate_text(text))

    def test_observed_and_manual_device_names_are_never_translated(self):
        observed = {"hostname": "默认网关", "display_name": "默认网关", "kind": "device"}
        manual = {"display_name": "未知设备", "name_source": "manual", "demo_type": "phone"}
        neighbor = {"label": "家庭路由器", "kind": "neighbor"}
        source = copy.deepcopy([observed, manual, neighbor])
        for code in i18n.SUPPORTED_LANGUAGES:
            i18n.set_language(code)
            self.assertEqual("默认网关", i18n.localized_device_name(observed))
            self.assertEqual("未知设备", i18n.localized_device_name(manual, "demo"))
            self.assertEqual("家庭路由器", i18n.localized_device_name(neighbor))
            self.assertEqual(i18n.tr("默认网关"), i18n.localized_device_name({"display_name": "默认网关", "name_source": "generated"}))
            self.assertEqual("手机", i18n.localized_device_name({"label": "手机", "kind": "device"}))
            self.assertEqual("手机", i18n.localized_device_name({"display_name": "手机", "type_source": "manual", "display_type": "phone"}))
        self.assertEqual(source, [observed, manual, neighbor])


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is optional for CLI-only installations")
class LocaleWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        i18n.set_language("zh_CN")
        i18n.apply_language_font(self.app)

    def test_tibetan_font_is_bundled_and_contains_all_used_tibetan_glyphs(self):
        data = files("netscope").joinpath("assets/fonts/NotoSerifTibetan-Regular.ttf").read_bytes()
        self.assertGreater(len(data), 100000)
        i18n.set_language("bo")
        i18n.apply_language_font(self.app)
        font = QRawFont.fromFont(QFont("Noto Serif Tibetan", 12))
        self.assertTrue(font.isValid())
        characters = {char for value in i18n.catalog("bo").values() for char in value
                      if 0x0F00 <= ord(char) <= 0x0FFF}
        self.assertGreater(len(characters), 30)
        self.assertTrue(all(font.supportsCharacter(ord(char)) for char in characters))

    def test_locale_numbers_dates_and_numeric_sort_keys(self):
        model = RecordsModel("flows")
        model.set_records([{"source": "192.0.2.1", "target": "192.0.2.2", "protocol": "TCP",
                            "packets": 12345, "bytes": 20000}])
        i18n.set_language("de")
        self.assertEqual("12.345", model.data(model.index(0, 3)))
        self.assertEqual(12345, model.data(model.index(0, 3), Qt.ItemDataRole.UserRole))
        self.assertEqual("1,5", i18n.format_number(1.5, 1))
        date = "2026-11-20T12:00:00+00:00"
        de = i18n.format_timestamp(date)
        i18n.set_language("en")
        self.assertNotEqual(de, i18n.format_timestamp(date))
        self.assertEqual("raw invalid timestamp", i18n.format_timestamp("raw invalid timestamp"))

    def test_device_table_lists_system_versions_with_provenance(self):
        model = RecordsModel()
        model.set_records([
            {"ip": "192.0.2.1", "os_version": "macOS 27.2.1", "os_version_source": "local-system"},
            {"ip": "192.0.2.2", "os_version": "Windows 11", "os_version_source": "manual"},
            {"ip": "192.0.2.3", "hostname": "looks-like-windows"},
        ])
        i18n.set_language("zh_CN")
        column = model.columnCount() - 1
        self.assertEqual("系统版本", model.headerData(column, Qt.Orientation.Horizontal))
        self.assertEqual("macOS 27.2.1 · 本机系统", model.data(model.index(0, column)))
        self.assertEqual("Windows 11 · 手动标注", model.data(model.index(1, column)))
        self.assertEqual("未识别", model.data(model.index(2, column)))

    def test_model_retranslation_preserves_records_and_emits_no_reset(self):
        model = RecordsModel()
        records = [{"ip": "192.0.2.9", "display_name": "本机电脑", "status": "local"}]
        model.set_records(records)
        reset, changed = QSignalSpy(model.modelReset), QSignalSpy(model.dataChanged)
        i18n.set_language("ja")
        model.retranslate()
        self.assertIs(records, model.records)
        self.assertEqual(0, reset.count())
        self.assertEqual(1, changed.count())
        self.assertEqual(i18n.tr("IP 地址"), model.headerData(0, Qt.Orientation.Horizontal))

    def test_log_retranslation_keeps_raw_records_and_raw_saved_file(self):
        panel = LogPanel()
        panel.append("SUCCESS", "任务完成。")
        panel.append("ERROR", "RuntimeError: driver timeout /tmp/用户/capture.pcap")
        original = list(panel.records)
        for code in ("en", "bo", "fr", "zh_CN"):
            i18n.set_language(code)
            panel.retranslate()
            self.assertIn(i18n.tr("任务完成。"), panel.view.toPlainText())
            self.assertIn(original[1][2], panel.view.toPlainText())
            self.assertEqual(original, list(panel.records))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "log.txt"
            i18n.set_language("en")
            panel.retranslate()
            panel.save_to(path)
            self.assertIn("任务完成。", path.read_text(encoding="utf-8"))
            self.assertIn(original[1][2], path.read_text(encoding="utf-8"))
        panel.deleteLater()

    def test_qt_dialog_stock_labels_translate_without_upstream_tibetan_qm(self):
        i18n.set_language("bo")
        i18n.apply_language_font(self.app)
        self.assertEqual(i18n.tr("取消"), QApplication.translate("QPlatformTheme", "Cancel"))
        self.assertEqual(i18n.tr("文件名"), QApplication.translate("QFileDialog", "File name:"))


if __name__ == "__main__":
    unittest.main()
