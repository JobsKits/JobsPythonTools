"""GUI report annotations export without losing raw evidence or offline behavior."""

import copy
import csv
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree

from netscope import report as renderer
from netscope.gui.preferences import annotate_report, annotation_key
from netscope.gui.service import gui_demo_report


class AnnotatedReportTests(unittest.TestCase):
    def setUp(self):
        self.report = gui_demo_report()
        self.device = next(device for device in self.report["devices"] if device["ip"] == "192.168.10.42")
        self.key = annotation_key(self.device, self.report["scope"])
        self.report = annotate_report(self.report, {self.key: {"display_name": "客厅 iPad", "device_type": "tablet"}})

    def csv_rows(self, report=None):
        return list(csv.DictReader(io.StringIO(renderer.render_csv(report or self.report).lstrip("\ufeff"))))

    def test_csv_preserves_hostname_evidence_and_adds_user_annotations(self):
        before = copy.deepcopy(self.report)
        row = next(row for row in self.csv_rows() if row["IP 地址"] == "192.168.10.42")
        self.assertEqual(self.device["hostname"], row["主机名"])
        self.assertIn(self.device["evidence"][0]["detail"], row["发现依据"])
        self.assertEqual("客厅 iPad", row["显示名称"])
        self.assertEqual("tablet", row["设备类型"])
        self.assertEqual("manual", row["类型来源"])
        self.assertIn("用户", row["类型说明"])
        self.assertEqual(self.report["generated_at"], row["报告生成时间"])
        self.assertIn("演示数据", row["数据性质"])
        self.assertEqual(before, self.report)

    def test_csv_neutralizes_formulas_in_added_display_fields(self):
        for value in ("=HYPERLINK(\"file:///tmp/x\")", "  @SUM(1)", "\t+1"):
            with self.subTest(value=value):
                report = copy.deepcopy(self.report)
                report["devices"][0].update(display_name=value, type_reason=value)
                row = self.csv_rows(report)[0]
                self.assertEqual("'" + value, row["显示名称"])
                self.assertEqual("'" + value, row["类型说明"])

    def test_saved_report_and_capture_csv_keep_historical_meaning_and_original_date(self):
        for mode in ("scan", "pcap", "demo"):
            with self.subTest(mode=mode):
                report = copy.deepcopy(self.report)
                report.update(mode=mode, historical=True, generated_at="2020-01-01T00:00:00+00:00")
                row = self.csv_rows(report)[0]
                self.assertIn("历史", row["数据性质"])
                self.assertEqual("2020-01-01T00:00:00+00:00", row["报告生成时间"])
                html = renderer.render_html(report)
                self.assertIn('id="history-banner"', html)
                self.assertIn("当时响应", html)
                self.assertIn("报告内已有证据", html)

    def test_annotated_html_roundtrip_keeps_untrusted_strings_as_data(self):
        attack = '</script><img src=x onerror=alert(1)> __NETSCOPE_ICON_DEFS__ __NETSCOPE_PRESENTATION__'
        self.report["devices"][0].update(display_name=attack, type_reason=attack)
        before = copy.deepcopy(self.report)
        html = renderer.render_html(self.report)
        payload = re.search(r'<script type="application/json" id="report-data">(.*?)</script>', html, re.S).group(1)
        self.assertEqual(before, json.loads(payload))
        self.assertNotIn(attack, html)
        self.assertNotIn("innerHTML", html)
        self.assertEqual(before, self.report)

    def test_bundled_icons_are_self_contained_and_present_in_exported_svg_source(self):
        html = renderer.render_html(self.report)
        text = re.search(r'<defs id="device-icon-defs">(.*?)</defs>', html, re.S).group(1)
        root = ElementTree.fromstring("<defs>" + text + "</defs>")
        ids = {element.get("id") for element in root.findall("symbol")}
        self.assertTrue({"jobs-icon-laptop", "jobs-icon-desktop", "jobs-icon-phone", "jobs-icon-tablet",
                         "jobs-icon-nas", "jobs-icon-printer", "jobs-icon-unknown", "jobs-icon-segment"} <= ids)
        self.assertNotIn("http://", text)
        self.assertNotIn("https://", text)
        self.assertIn("graph.cloneNode(true)", html)
        self.assertIn('href:"#jobs-icon-"+display.type', html)

    def test_unclassified_remote_and_lldp_neighbor_never_default_to_computer_or_switch(self):
        for kind in ("device", "neighbor"):
            with self.subTest(kind=kind):
                display = renderer._presentation({"kind": kind, "hostname": "iPhone", "open_ports": [445]})
                self.assertEqual("unknown", display["type"])
                self.assertEqual("unknown", display["source"])
        segment = renderer._presentation({"kind": "segment", "display_type": "switch"})
        self.assertEqual("segment", segment["type"])

    def test_inferred_and_demo_sources_remain_qualified(self):
        devices = [
            {"kind": "device", "hostname": "printer-1", "display_type": "printer", "type_source": "inferred",
             "type_reason": "根据名称推测，未验证硬件类型。"},
            {"kind": "device", "display_type": "phone", "type_source": "demo", "type_reason": "演示预设。"},
        ]
        report = {"devices": devices}
        rows = self.csv_rows(report)
        self.assertEqual("inferred", rows[0]["类型来源"])
        self.assertIn("未验证", rows[0]["类型说明"])
        self.assertEqual("demo", rows[1]["类型来源"])

    def test_html_csv_download_uses_same_header_contract_as_python_csv(self):
        html = renderer.render_html(self.report)
        payload = re.search(r'<script type="application/json" id="presentation-data">(.*?)</script>', html, re.S).group(1)
        self.assertEqual(list(renderer.CSV_HEADERS), json.loads(payload)["csv_headers"])
        self.assertIn("display.name,display.type,display.source,display.reason,report.generated_at,reportNature()", html)

    @unittest.skipUnless(shutil.which("node"), "Node is optional; Python report tests do not require it")
    def test_actual_html_download_handler_matches_python_csv_with_annotations_and_history(self):
        for mode in ("scan", "demo", "pcap"):
            with self.subTest(mode=mode):
                report = copy.deepcopy(self.report)
                report.update(mode=mode, historical=True)
                report["devices"][0]["display_name"] = '\t=HYPERLINK("x")'
                report["devices"][0]["type_reason"] = '说明, "引号"\n第二行'
                html = renderer.render_html(report)
                config = re.search(r'<script type="application/json" id="presentation-data">(.*?)</script>', html, re.S).group(1)
                script = re.search(r'<script>\s*(.*?)</script>', html, re.S).group(1)
                functions = [next(line for line in script.splitlines() if line.strip().startswith(prefix))
                             for prefix in ("function presentation(d)", "function reportNature()", "function csvCell(value)")]
                handler = next(line for line in script.splitlines() if line.strip().startswith('$("download-csv").addEventListener'))
                harness = "const report=" + json.dumps(report, ensure_ascii=False) + ";\n"
                harness += "const presentationConfig=" + config + ";\n"
                harness += '''
const devices=report.devices,list=value=>Array.isArray(value)?value:[];
const typeLabels=presentationConfig.types,typeSources=presentationConfig.sources;
const knownTypes=new Set(Object.keys(typeLabels)),knownSources=new Set(Object.keys(typeSources));
const $=id=>({addEventListener:(event,callback)=>callback()});
function download(content,type,filename){process.stdout.write(JSON.stringify({content,type,filename}));}
'''
                harness += "\n".join(functions) + "\n" + handler
                result = subprocess.run([shutil.which("node")], input=harness, text=True,
                                        capture_output=True, timeout=15)
                self.assertEqual(0, result.returncode, result.stderr)
                downloaded = json.loads(result.stdout)
                self.assertEqual("devices.csv", downloaded["filename"])
                expected = list(csv.reader(io.StringIO(renderer.render_csv(report).lstrip("\ufeff"))))
                actual = list(csv.reader(io.StringIO(downloaded["content"].lstrip("\ufeff"))))
                self.assertEqual(expected, actual)

    def test_renderer_can_run_when_qt_imports_are_blocked(self):
        source = str(Path(renderer.__file__).resolve().parents[1])
        script = '''
import sys
class NoQt:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(("PySide6", "PyQt")):
            raise ImportError("Qt intentionally unavailable")
sys.meta_path.insert(0, NoQt())
from netscope.report import render_html, render_csv
assert "jobs-icon-phone" in render_html({})
assert "显示名称" in render_csv({})
assert not any(name.startswith(("PySide6", "PyQt")) for name in sys.modules)
'''
        with tempfile.TemporaryDirectory() as working:
            environment = {**os.environ, "PYTHONPATH": source}
            result = subprocess.run([sys.executable, "-c", script], cwd=working, env=environment,
                                    text=True, capture_output=True, timeout=15)
        self.assertEqual(0, result.returncode, result.stderr)


if __name__ == "__main__":
    unittest.main()
