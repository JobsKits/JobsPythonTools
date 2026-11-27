"""CLI integration and consent boundaries; all network operations are mocked."""

from __future__ import annotations

import copy
import io
import json
import signal
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from netscope import cli, console
from netscope.passive import CaptureUnavailable


FIRST = {"name": "VPN", "ipv4": "10.10.0.2", "prefixlen": 24,
         "gateway": "10.10.0.1", "mac": "02:00:00:00:00:02", "index": 1,
         "is_up": True, "metric": 1}
SECOND = {"name": "Wi-Fi 中文", "ipv4": "192.168.20.21", "prefixlen": 24,
          "gateway": "192.168.20.1", "mac": "02:00:00:00:00:21", "index": 7,
          "is_up": True, "metric": 30}
SNAPSHOT = {
    "platform": "TestFixtures", "interfaces": [FIRST, SECOND], "warnings": [],
    "routes": [{"destination": "0.0.0.0/0", "gateway": FIRST["gateway"],
                "interface": FIRST["name"], "metric": 1}],
    "neighbors": [{"ip": "192.168.20.66", "mac": "02:00:00:00:00:66",
                   "interface": SECOND["name"], "state": "STALE", "source": "neighbor-cache"}],
}


def empty_capture():
    return {"devices": [], "flows": [], "advertisements": [], "packet_count": 0,
            "warnings": [], "cancelled": False}


def observed_host(ip="192.168.20.22"):
    return {"ip": ip, "status": "responded", "rtt_ms": 0.5, "open_ports": [],
            "evidence": [{"source": "icmp", "detail": "synthetic echo reply",
                          "confidence": "observed", "timestamp": "2026-11-20T00:00:00+00:00"}]}


class CliIntegrationTests(unittest.TestCase):
    def start_patch(self, *arguments, **keywords):
        # TestCase.enterContext starts in Python 3.11; keep tests runnable on the
        # same Python 3.10 baseline as the application.
        patcher = patch(*arguments, **keywords)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.output = self.directory / "中文 reports"
        self.inspect = self.start_patch("netscope.system.inspect_system", return_value=copy.deepcopy(SNAPSHOT))
        self.probe = self.start_patch("netscope.system.probe_hosts", return_value={
            "hosts": [], "attempted": 0, "completed": 0, "warnings": [], "cancelled": False})
        self.neighbors = self.start_patch("netscope.system.read_neighbors", return_value=([], []))
        self.capture = self.start_patch("netscope.passive.capture", return_value=empty_capture())
        self.browser = self.start_patch("netscope.cli.webbrowser.open", return_value=True)
        # Any accidental direct socket creation fails immediately.  The intended
        # system probe/capture functions above are replaced before running main.
        self.socket = self.start_patch("socket.socket", side_effect=AssertionError("tests must not use network"))

    def run_cli(self, arguments):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = cli.main(arguments)
        return code, stdout.getvalue(), stderr.getvalue()

    def command(self, name, *arguments):
        return [name, "--output", str(self.output), *arguments]

    def report(self):
        return json.loads((self.output / "network.json").read_text(encoding="utf-8"))

    def assert_no_traffic(self):
        self.probe.assert_not_called()
        self.capture.assert_not_called()
        self.socket.assert_not_called()

    def test_invalid_flags_fail_before_environment_or_network_work(self):
        for arguments in (["scan", "--workers", "0"], ["scan", "--workers", "65"],
                          ["scan", "--timeout", "nan"], ["scan", "--timeout", "inf"],
                          ["scan", "--ports", "0,443"], ["scan", "--ports", "22,bad"],
                          ["scan", "--max-hosts", "5000"], ["sniff", "--seconds", "0"],
                          ["sniff", "--packet-limit", "1000001"]):
            with self.subTest(arguments=arguments):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as failure:
                        cli.main(arguments)
                self.assertEqual(2, failure.exception.code)
        self.inspect.assert_not_called()
        self.assert_no_traffic()

    def test_outside_direct_network_is_rejected_before_probe(self):
        code, _, error = self.run_cli(self.command("scan", "--interface", SECOND["ipv4"],
                                                   "--cidr", "198.51.100.0/24"))
        self.assertEqual(1, code)
        self.assertIn("直连网段", error)
        self.assertFalse((self.output / "topology.html").exists())
        self.assert_no_traffic()

    def test_explicit_oversized_scope_is_rejected_before_probe(self):
        code, _, error = self.run_cli(self.command("scan", "--interface", SECOND["ipv4"],
                                                   "--cidr", "192.168.20.0/24", "--max-hosts", "10"))
        self.assertEqual(1, code)
        self.assertIn("超过", error)
        self.assert_no_traffic()

    def test_missing_interface_does_not_fall_back_to_another_network(self):
        code, _, error = self.run_cli(self.command("scan", "--interface", "does-not-exist"))
        self.assertEqual(1, code)
        self.assertIn("找不到", error)
        self.assert_no_traffic()

    def test_demo_has_no_environment_inspection_or_network_and_is_labelled(self):
        code, output, error = self.run_cli(self.command("demo"))
        self.assertEqual(0, code, error)
        self.inspect.assert_not_called()
        self.neighbors.assert_not_called()
        self.assert_no_traffic()
        report = self.report()
        self.assertEqual("demo", report["mode"])
        self.assertTrue(any("虚构" in warning for warning in report["warnings"]))
        self.assertTrue((self.output / "topology.html").is_file())
        self.assertTrue((self.output / "devices.csv").is_file())
        self.assertTrue((self.output / "netscope.log").is_file())
        self.assertIn("已生成报告", output)
        self.browser.assert_not_called()

    def test_observe_keeps_cache_unconfirmed_and_never_probes(self):
        code, _, error = self.run_cli(self.command("observe", "--interface", SECOND["ipv4"]))
        self.assertEqual(0, code, error)
        self.assert_no_traffic()
        self.neighbors.assert_not_called()
        report = self.report()
        cached = next(device for device in report["devices"] if device["ip"] == "192.168.20.66")
        self.assertEqual("cached", cached["status"])
        self.assertEqual(0, report["summary"]["fresh_remote_devices"])
        self.assertFalse(report["scope"]["active"])

    def test_selected_source_and_limits_reach_probe_and_report(self):
        self.probe.return_value = {"hosts": [observed_host()], "attempted": 1, "completed": 1,
                                   "warnings": [], "cancelled": False}
        code, _, error = self.run_cli(self.command("scan", "--interface", SECOND["ipv4"],
            "--cidr", "192.168.20.20/30", "--timeout", "0.4", "--workers", "3", "--ports", "443,80"))
        self.assertEqual(0, code, error)
        arguments, keywords = self.probe.call_args
        self.assertEqual(["192.168.20.22"], arguments[0])
        self.assertEqual(SECOND, arguments[1])
        self.assertEqual(0.4, keywords["timeout"])
        self.assertEqual(3, keywords["workers"])
        self.assertEqual([80, 443], keywords["ports"])
        self.neighbors.assert_called_once_with(SECOND)
        self.capture.assert_not_called()
        self.socket.assert_not_called()
        report = self.report()
        self.assertEqual(SECOND["ipv4"], report["scope"]["source_ip"])
        self.assertEqual("192.168.20.20/30", report["scope"]["cidr"])
        self.assertEqual(1, report["summary"]["fresh_remote_devices"])

    def test_sniff_unavailable_is_clear_nonzero_and_does_not_fallback_to_scan(self):
        self.capture.side_effect = CaptureUnavailable("测试：Npcap 不可用")
        code, _, error = self.run_cli(self.command("sniff", "--interface", SECOND["ipv4"]))
        self.assertEqual(1, code)
        self.assertIn("Npcap", error)
        self.assertIn("基础扫描", error)
        self.probe.assert_not_called()
        self.socket.assert_not_called()
        self.assertFalse((self.output / "topology.html").exists())

    def test_import_pcap_uses_explicit_historical_context_without_inspection(self):
        source = self.directory / "offline.pcap"
        source.write_bytes(b"fake pcap; parser is mocked")
        self.capture.return_value = {
            **empty_capture(), "source": "pcap", "warnings": ["历史报文，不代表当前在线"],
            "devices": [{"ip": "192.168.20.22", "mac": "02:00:00:00:00:22", "status": "observed",
                         "evidence": [{"source": "arp", "confidence": "observed", "detail": "历史 ARP",
                                       "timestamp": "2021-01-01T00:00:00+00:00"}]}],
        }
        code, _, error = self.run_cli(self.command("import-pcap", str(source), "--local-ip", SECOND["ipv4"],
                                                   "--cidr", "192.168.20.0/24"))
        self.assertEqual(0, code, error)
        self.inspect.assert_not_called()
        self.probe.assert_not_called()
        self.neighbors.assert_not_called()
        self.socket.assert_not_called()
        arguments, keywords = self.capture.call_args
        self.assertEqual(SECOND["ipv4"], arguments[0]["ipv4"])
        self.assertEqual(source.resolve(), keywords["pcap_path"])
        report = self.report()
        self.assertEqual("pcap", report["mode"])
        self.assertTrue(any("历史" in warning for warning in report["warnings"]))
        local = next(device for device in report["devices"] if device["kind"] == "local")
        self.assertEqual("user-provided-context", local["evidence"][0]["source"])

    def test_import_pcap_rejects_network_and_broadcast_local_addresses(self):
        source = self.directory / "offline.pcap"
        source.write_bytes(b"fixture")
        for address in ("192.168.20.0", "192.168.20.255"):
            with self.subTest(address=address):
                output = self.directory / address
                code, _, error = self.run_cli(["import-pcap", str(source), "--local-ip", address,
                                               "--cidr", "192.168.20.0/24", "--output", str(output)])
                self.assertEqual(1, code, "network/broadcast address must be rejected: " + error)
        self.inspect.assert_not_called()
        self.assert_no_traffic()

    def test_existing_report_requires_explicit_overwrite_before_any_work(self):
        self.output.mkdir()
        original = b"old report must survive"
        (self.output / "topology.html").write_bytes(original)
        code, _, error = self.run_cli(self.command("scan", "--interface", SECOND["ipv4"]))
        self.assertEqual(1, code)
        self.assertIn("--overwrite", error)
        self.assertEqual(original, (self.output / "topology.html").read_bytes())
        self.inspect.assert_not_called()
        self.assert_no_traffic()

    def test_explicit_overwrite_replaces_report_but_preserves_unrelated_files(self):
        self.output.mkdir()
        (self.output / "topology.html").write_text("old", encoding="utf-8")
        (self.output / "unrelated.txt").write_text("keep", encoding="utf-8")
        code, _, error = self.run_cli(self.command("demo", "--overwrite"))
        self.assertEqual(0, code, error)
        self.assertTrue((self.output / "topology.html").read_text(encoding="utf-8").startswith("<!doctype html>"))
        self.assertEqual("keep", (self.output / "unrelated.txt").read_text(encoding="utf-8"))
        self.assert_no_traffic()

    def test_file_instead_of_output_directory_fails_without_probe(self):
        self.output.write_text("keep", encoding="utf-8")
        code, _, _ = self.run_cli(self.command("scan", "--interface", SECOND["ipv4"]))
        self.assertEqual(1, code)
        self.assertEqual("keep", self.output.read_text(encoding="utf-8"))
        self.inspect.assert_not_called()
        self.assert_no_traffic()

    def test_first_interrupt_exports_partial_result_and_restores_handler(self):
        previous_handler = signal.getsignal(signal.SIGINT)

        def interrupted_probe(targets, interface, **kwargs):
            handler = signal.getsignal(signal.SIGINT)
            self.assertTrue(callable(handler))
            handler(signal.SIGINT, None)
            self.assertTrue(kwargs["stop_event"].is_set())
            return {"hosts": [observed_host()], "attempted": 1, "completed": 1,
                    "warnings": [], "cancelled": True}

        self.probe.side_effect = interrupted_probe
        code, output, error = self.run_cli(self.command("scan", "--interface", SECOND["ipv4"],
                                                       "--cidr", "192.168.20.20/30"))
        self.assertEqual(130, code, error)
        self.assertIn("保存", output)
        report = self.report()
        self.assertTrue(report["summary"]["cancelled"])
        self.assertTrue(report["scope"]["partial"])
        self.assertTrue(any(device["ip"] == "192.168.20.22" for device in report["devices"]))
        self.assertEqual(previous_handler, signal.getsignal(signal.SIGINT))
        self.capture.assert_not_called()
        self.socket.assert_not_called()

    def test_no_arguments_opens_gui_without_choosing_default_scan(self):
        with patch("sys.stdin.isatty", return_value=False), patch("netscope.cli.launch_gui", return_value=0) as launch:
            code, output, _ = self.run_cli([])
        self.assertEqual(0, code)
        launch.assert_called_once_with([])
        self.assertEqual("", output)
        self.inspect.assert_not_called()
        self.assert_no_traffic()

    def test_explicit_gui_forwards_options_without_network(self):
        with patch("netscope.cli.launch_gui", return_value=0) as launch:
            code, _, _ = self.run_cli(["gui", "--demo", "--theme", "dark"])
        self.assertEqual(0, code)
        launch.assert_called_once_with(["--demo", "--theme", "dark"])
        self.inspect.assert_not_called()
        self.assert_no_traffic()

    def test_wizard_eof_cancels_without_scan_or_install(self):
        with patch("sys.stdin.isatty", return_value=True), \
                patch("builtins.input", side_effect=EOFError), \
                patch("subprocess.run") as run:
            code, _, error = self.run_cli(["wizard"])
        self.assertEqual(1, code)
        self.assertIn("取消", error)
        run.assert_not_called()
        self.inspect.assert_not_called()
        self.assert_no_traffic()


class ConsentBoundaryTests(unittest.TestCase):
    def test_confirmation_accepts_only_actual_empty_interactive_input(self):
        with patch("sys.stdin.isatty", return_value=True), patch("netscope.console._colors", return_value=False):
            for answer, expected in (("", True), (" ", False), ("y", False), ("\t", False)):
                with self.subTest(answer=repr(answer)), patch("builtins.input", return_value=answer):
                    self.assertEqual(expected, console.confirm("准备安装必需依赖", action="安装"))
            with patch("builtins.input", side_effect=EOFError):
                self.assertFalse(console.confirm("准备安装必需依赖", action="安装"))

    def test_noninteractive_confirmation_never_reads_or_accepts_input(self):
        with patch("sys.stdin.isatty", return_value=False), patch("builtins.input") as read:
            self.assertFalse(console.confirm("准备安装必需依赖", action="安装"))
            read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
