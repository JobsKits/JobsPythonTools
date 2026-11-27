"""Boundary tests for offline rendering of untrusted network metadata."""

import csv
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

from netscope.report import render_csv, render_html, write_reports


def sample_report():
    return {
        "schema_version": "1.0", "tool": {"name": "JobsNetScoper", "version": "2.0.0"},
        "mode": "demo", "generated_at": "2026-11-20T12:00:00+08:00", "duration_s": 1.5,
        "scope": {"interface": "en0", "source_ip": "192.168.10.20", "cidr": "192.168.10.0/24"},
        "devices": [{
            "id": "host:192.168.10.20", "ip": "192.168.10.20", "mac": "02:00:00:00:00:20",
            "hostname": "我的电脑", "kind": "local", "status": "local", "rtt_ms": None,
            "evidence": [{"source": "local-config", "detail": "本机网卡配置", "confidence": "configured"}],
        }],
        "nodes": [{"id": "host:192.168.10.20", "ip": "192.168.10.20", "kind": "local"}],
        "edges": [], "warnings": [],
    }


class ReportTests(unittest.TestCase):
    def test_embedded_json_roundtrip_resists_script_breakout(self):
        report = sample_report()
        attack = "</script><script>alert('x')</script><img src=x onerror=alert(1)> & \u2028\u2029"
        report["devices"][0]["hostname"] = attack
        html = render_html(report)
        match = re.search(r'<script type="application/json" id="report-data">(.*?)</script>', html, re.S)
        self.assertIsNotNone(match)
        payload = match.group(1)
        self.assertNotIn("<", payload)
        self.assertNotIn("&", payload)
        self.assertNotIn("\u2028", payload)
        self.assertEqual(json.loads(payload), report)
        self.assertNotIn(attack, html)
        self.assertNotIn("innerHTML", html)

    def test_csv_bom_and_formula_prefix_neutralization(self):
        report = sample_report()
        for attack in ["=cmd()", "+1+1", "-1+1", "@SUM(1)", "  =1+1", "\t=1+1", "\r=1+1", "\nvalue"]:
            with self.subTest(attack=attack):
                report["devices"][0]["hostname"] = attack
                content = render_csv(report)
                self.assertTrue(content.startswith("\ufeff"))
                rows = list(csv.reader(io.StringIO(content.lstrip("\ufeff"))))
                self.assertEqual(rows[1][2], "'" + attack)
                self.assertEqual(rows[1][0], "192.168.10.20")

    def test_csv_quotes_commas_newlines_and_unicode(self):
        report = sample_report()
        name = '打印机, "财务"\n二楼'
        report["devices"][0]["hostname"] = name
        rows = list(csv.reader(io.StringIO(render_csv(report).lstrip("\ufeff"))))
        self.assertEqual(rows[1][2], name)

    def test_files_written_and_reloadable(self):
        report = sample_report()
        with tempfile.TemporaryDirectory() as temporary:
            paths = write_reports(report, Path(temporary) / "中文 reports")
            self.assertEqual(set(paths), {"html", "json", "csv"})
            self.assertEqual(paths["html"].name, "topology.html")
            self.assertEqual(paths["json"].name, "network.json")
            self.assertEqual(paths["csv"].name, "devices.csv")
            self.assertEqual(json.loads(paths["json"].read_text(encoding="utf-8")), report)
            self.assertTrue(paths["csv"].read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertEqual(paths["html"].read_text(encoding="utf-8"), render_html(report))
            self.assertFalse(list(paths["html"].parent.glob("*.tmp")))

    def test_no_remote_dependencies_or_active_requests(self):
        html = render_html(sample_report())
        self.assertFalse(re.search(r'<(?:script|link|img)[^>]+(?:src|href)\s*=\s*[\'"]https?://', html, re.I))
        for forbidden in ["fetch(", "XMLHttpRequest", "WebSocket", "navigator.sendBeacon", "import("]:
            self.assertNotIn(forbidden, html)
        self.assertIn("connect-src 'none'", html)

    def test_demo_label_theme_following_and_exports_present(self):
        html = render_html(sample_report())
        self.assertIn("演示数据", html)
        self.assertIn('report.mode!=="demo"', html)
        self.assertIn("跟随系统", html)
        self.assertIn('media.addEventListener("change",followSystem)', html)
        self.assertIn('localStorage.setItem("netscope-theme"', html)
        self.assertIn('id="download-svg"', html)
        self.assertIn('id="download-json"', html)
        self.assertIn('id="download-csv"', html)

    def test_minimal_report_supported(self):
        html = render_html({})
        self.assertIn('<!doctype html>', html)
        self.assertEqual(render_csv({}).count("\n"), 1)

    def test_nonfinite_data_rejected_instead_of_invalid_json(self):
        report = sample_report()
        report["duration_s"] = float("nan")
        with self.assertRaises(ValueError):
            render_html(report)


if __name__ == "__main__":
    unittest.main()
