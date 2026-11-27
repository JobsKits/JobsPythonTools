"""GUI worker integration: safe sources, cancellation, history and file imports."""

import copy
import json
from pathlib import Path
import tempfile
import threading
import sys
import unittest
from unittest.mock import patch

from netscope.gui import service
from netscope.passive import CaptureUnavailable


FIRST = {"name": "VPN", "ipv4": "10.10.0.2", "prefixlen": 24,
         "gateway": "10.10.0.1", "mac": "02:00:00:00:00:02", "index": 1,
         "is_up": True, "metric": 1}
SECOND = {"name": "Wi-Fi 中文", "ipv4": "192.168.20.21", "prefixlen": 24,
          "gateway": "192.168.20.1", "mac": "02:00:00:00:00:21", "index": 7,
          "is_up": True, "metric": 30}
SNAPSHOT = {
    "platform": "TestFixtures", "interfaces": [FIRST, SECOND], "warnings": [], "routes": [],
    "neighbors": [{"ip": "192.168.20.66", "mac": "02:00:00:00:00:66",
                   "interface": SECOND["name"], "state": "STALE", "source": "neighbor-cache"}],
}


def empty_capture():
    return {"devices": [], "flows": [], "advertisements": [], "packet_count": 0,
            "warnings": [], "cancelled": False}


def observed_host():
    return {"ip": "192.168.20.22", "status": "responded", "rtt_ms": 0.5, "open_ports": [],
            "evidence": [{"source": "icmp", "detail": "synthetic echo reply",
                          "confidence": "observed", "timestamp": "2026-01-20T00:00:00+00:00"}]}


def arp_reply():
    return {"ip": "192.168.20.22", "mac": "02:00:00:00:00:22", "status": "responded",
            "evidence": [{"source": "arp-reply", "detail": "synthetic requested ARP reply",
                          "confidence": "observed", "timestamp": "2026-01-20T00:00:00+00:00"}]}


def arp_result(**overrides):
    result = {"method": "arp", "status": "completed", "reason": "", "hosts": [], "warnings": [],
              "attempted": 0, "completed": 0, "eligible_count": 0, "skipped_count": 0,
              "cancelled": False, "budget_exhausted": False}
    result.update(overrides)
    return result


class GuiServiceTests(unittest.TestCase):
    def start_patch(self, *arguments, **keywords):
        patcher = patch(*arguments, **keywords)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.output = self.directory / "中文 reports"
        self.events = []
        self.stop = threading.Event()
        self.inspect = self.start_patch("netscope.system.inspect_system", return_value=copy.deepcopy(SNAPSHOT))
        self.probe = self.start_patch("netscope.system.probe_hosts", return_value={
            "hosts": [], "attempted": 0, "completed": 0, "warnings": [], "cancelled": False})
        self.arp = self.start_patch("netscope.lan.probe_arp", return_value=arp_result())
        self.neighbors = self.start_patch("netscope.system.read_neighbors", return_value=([], []))
        self.capture = self.start_patch("netscope.passive.capture", return_value=empty_capture())
        self.discovery = self.start_patch("netscope.discovery.discover_identities", return_value={
            "devices": [], "warnings": [], "cancelled": False, "truncated": False})
        self.socket = self.start_patch("socket.socket", side_effect=AssertionError("tests must not use network"))

    def run_job(self, kind, **kwargs):
        return service.run_job({"kind": kind, "interface": SECOND, "output_dir": self.output, **kwargs},
                               self.events.append, self.stop)

    def assert_no_traffic(self):
        self.arp.assert_not_called()
        self.probe.assert_not_called()
        self.capture.assert_not_called()
        self.discovery.assert_not_called()
        self.socket.assert_not_called()

    def test_demo_is_rich_but_cannot_read_system_or_send_traffic(self):
        result = self.run_job("demo")
        self.inspect.assert_not_called()
        self.neighbors.assert_not_called()
        self.assert_no_traffic()
        report = result["report"]
        self.assertEqual("demo", report["mode"])
        self.assertTrue(any("虚构" in warning for warning in report["warnings"]))
        self.assertTrue({"laptop", "desktop", "phone", "tablet", "nas", "printer", "router"}
                        <= {device["display_type"] for device in report["devices"]})
        self.assertTrue(all(device["type_source"] == "demo" for device in report["devices"]))
        for path in result["paths"].values():
            self.assertTrue(Path(path).is_file())
        self.assertTrue((Path(result["output_dir"]) / "netscope.log").is_file())
        service.validate_report(report)

    def test_interfaces_and_doctor_only_read_configuration(self):
        for kind in ("interfaces", "doctor"):
            with self.subTest(kind=kind):
                result = self.run_job(kind)
                self.assertEqual(SNAPSHOT, result["snapshot"])
                self.assertNotIn("report", result)
                if kind == "doctor":
                    self.assertIn("未实测", result["diagnostics"]["capture_ready"])
                    self.assertEqual(sys.executable, result["diagnostics"]["python_executable"])
                    self.assertEqual([sys.executable, "-m", "pip", "install", "scapy>=2.6,<3"],
                                     result["diagnostics"]["scapy_install_command"])
                    self.assertFalse(result["diagnostics"]["frozen"])
        self.assert_no_traffic()
        self.neighbors.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_observe_preserves_cached_status_without_active_probing(self):
        report = self.run_job("observe")["report"]
        self.assert_no_traffic()
        self.neighbors.assert_not_called()
        cached = next(device for device in report["devices"] if device["ip"] == "192.168.20.66")
        self.assertEqual("cached", cached["status"])
        self.assertEqual("unknown", cached["display_type"])
        self.assertEqual(0, report["summary"]["fresh_remote_devices"])
        self.assertFalse(report["scope"]["active"])

    def test_source_interface_and_explicit_options_reach_probe_and_report(self):
        def respond(addresses, interface, **options):
            options["progress"](1, 1)
            return {"hosts": [observed_host()], "attempted": 1, "completed": 1,
                    "warnings": [], "cancelled": False}
        self.probe.side_effect = respond
        result = self.run_job("scan", cidr="192.168.20.20/30", timeout=0.4, workers=3, ports=[443, 80, 443])
        args, options = self.probe.call_args
        self.assertEqual(["192.168.20.22"], args[0])
        self.assertEqual(SECOND, args[1])
        self.assertEqual([80, 443], options["ports"])
        self.assertEqual(0.4, options["timeout"])
        self.assertEqual(3, options["workers"])
        self.assertIs(self.stop, options["stop_event"])
        self.neighbors.assert_called_once_with(SECOND)
        self.assertEqual(SECOND["ipv4"], result["report"]["scope"]["source_ip"])
        self.assertEqual(1, result["report"]["scope"]["probed_hosts"])
        self.assertTrue(any(event.get("phase") == "scan" and event["done"] == 1 for event in self.events))
        self.capture.assert_not_called()
        self.socket.assert_not_called()

    def test_arp_reply_is_found_even_without_ping_or_service_responses(self):
        self.arp.return_value = arp_result(hosts=[arp_reply()], completed=1, attempted=1, eligible_count=1)
        result = self.run_job("scan", cidr="192.168.20.20/30")
        self.assertEqual(["192.168.20.22"], self.arp.call_args.args[0])
        self.assertEqual(SECOND, self.arp.call_args.args[1])
        self.assertIs(self.stop, self.arp.call_args.kwargs["stop_event"])
        report = result["report"]
        host = next(item for item in report["devices"] if item["ip"] == "192.168.20.22")
        self.assertEqual("responded", host["status"])
        self.assertEqual("02:00:00:00:00:22", host["mac"])
        self.assertEqual("unknown", host["display_type"])
        self.assertEqual({"arp-reply"}, {e["source"] for e in host["evidence"]})
        self.assertEqual(1, report["summary"]["arp_discovery"]["responses"])
        self.assertIn(host["ip"], self.discovery.call_args.kwargs["known_addresses"])
        previews = [event["report"] for event in self.events if event.get("phase") == "arp" and event["type"] == "preview"]
        self.assertTrue(any(host["ip"] in {d["ip"] for d in p["devices"]} for p in previews))
        saved = json.loads(Path(result["paths"]["json"]).read_text(encoding="utf-8"))
        self.assertEqual(report["summary"]["arp_discovery"], saved["summary"]["arp_discovery"])
        service.validate_report(saved)

    def test_arp_and_ip_progress_keep_both_sources_for_the_same_device(self):
        self.arp.return_value = arp_result(hosts=[arp_reply()], completed=1, attempted=1, eligible_count=1)
        def respond(addresses, interface, **options):
            partial = {"hosts": [observed_host()], "completed": 1, "warnings": []}
            with patch("netscope.gui.service.time.monotonic", return_value=1000000000000):
                options["update"](partial)
            return partial
        self.probe.side_effect = respond
        result = self.run_job("scan", cidr="192.168.20.20/30")
        for report in [result["report"], *[event["report"] for event in self.events
                if event["type"] == "preview" and event.get("phase") == "scan"]]:
            hosts = [d for d in report["devices"] if d["ip"] == "192.168.20.22"]
            self.assertEqual(1, len(hosts))
            self.assertEqual({"arp-reply", "icmp"}, {e["source"] for e in hosts[0]["evidence"]})
            self.assertEqual("02:00:00:00:00:22", hosts[0]["mac"])
        self.assertEqual(1, result["report"]["scope"]["probed_hosts"])

    def test_skipped_arp_is_reported_and_does_not_invent_missing_devices(self):
        access = {"status": "permission_required", "platform": "Darwin", "can_repair": True,
                  "detail": "synthetic permission denied"}
        self.arp.return_value = arp_result(status="skipped", reason="synthetic permission denied", capture_access=access)
        result = self.run_job("scan", cidr="192.168.20.20/30")
        report = result["report"]
        self.assertNotIn("192.168.20.22", {d["ip"] for d in report["devices"]})
        self.assertEqual({SECOND["ipv4"], SECOND["gateway"]}, {d["ip"] for d in report["devices"]})
        self.assertEqual("skipped", report["summary"]["arp_discovery"]["status"])
        self.assertEqual(0, report["summary"]["arp_discovery"]["responses"])
        self.assertTrue(report["scope"]["partial"])
        self.assertTrue(any("ARP 未执行" in message for message in report["warnings"]))
        self.assertTrue(any(e["type"] == "capture_access" and e["access"] == access for e in self.events))
        self.probe.assert_called_once()
        self.discovery.assert_called_once()
        self.socket.assert_not_called()

    def test_empty_neighbor_reread_keeps_initial_cache_evidence(self):
        cache = {"ip": "192.168.20.22", "mac": "02:00:00:00:00:22",
                 "interface": SECOND["name"], "state": "Cached", "source": "arp -an"}
        self.inspect.return_value["neighbors"] = [cache]
        self.arp.return_value = arp_result(status="skipped", reason="permission_required")
        self.neighbors.return_value = ([], ["fixture cache read unavailable"])
        report = self.run_job("scan", cidr="192.168.20.20/30")["report"]
        device = next(record for record in report["devices"] if record["ip"] == cache["ip"])
        self.assertEqual("cached", device["status"])
        self.assertEqual(cache["mac"], device["mac"])
        self.assertEqual(0, report["summary"]["fresh_remote_devices"])
        self.assertIn("fixture cache read unavailable", report["warnings"])

    def test_cancellation_during_arp_preserves_responses_without_starting_later_probes(self):
        def interrupted(addresses, interface, **options):
            result = arp_result(hosts=[arp_reply()], attempted=1, completed=1, eligible_count=1,
                                status="cancelled", cancelled=True)
            options["update"](result)
            self.stop.set()
            return result
        self.arp.side_effect = interrupted
        result = self.run_job("scan", cidr="192.168.20.20/30")
        self.assertTrue(result["cancelled"])
        self.assertTrue(result["report"]["scope"]["partial"])
        self.assertTrue(any(d["ip"] == "192.168.20.22" for d in result["report"]["devices"]))
        self.probe.assert_not_called()
        self.discovery.assert_not_called()
        self.capture.assert_not_called()
        self.assertTrue(Path(result["paths"]["json"]).is_file())

    def test_no_probe_responses_does_not_add_requested_targets_or_demo_devices(self):
        self.arp.return_value = arp_result(attempted=1, completed=1, eligible_count=1)
        self.probe.return_value = {"hosts": [], "attempted": 1, "completed": 1, "warnings": []}
        report = self.run_job("scan", cidr="192.168.20.20/30")["report"]
        self.assertEqual({SECOND["ipv4"], SECOND["gateway"]}, {d["ip"] for d in report["devices"]})
        self.assertEqual(0, report["summary"]["fresh_remote_devices"])
        self.assertEqual(0, report["summary"]["arp_discovery"]["responses"])
        self.assertTrue(all(d["type_source"] != "demo" for d in report["devices"]))

    def test_local_only_scope_does_not_claim_missing_arp_coverage(self):
        self.arp.return_value = arp_result(status="skipped", reason="no_on_link_targets")
        report = self.run_job("scan", cidr=SECOND["ipv4"] + "/32")["report"]
        self.assertEqual([], self.arp.call_args.args[0])
        self.assertEqual(0, report["summary"]["arp_discovery"]["eligible_count"])
        self.assertFalse(any("ARP 未执行或未完整执行" in message for message in report["warnings"]))

    def test_passive_sniff_never_sends_arp_icmp_or_service_queries(self):
        self.capture.return_value = {**empty_capture(), "devices": [{**arp_reply(), "status": "observed"}],
                                     "packet_count": 1}
        result = self.run_job("sniff")
        self.capture.assert_called_once()
        self.arp.assert_not_called()
        self.probe.assert_not_called()
        self.discovery.assert_not_called()
        self.assertNotIn("arp_discovery", result["report"]["summary"])
        self.assertEqual(1, result["report"]["summary"]["packet_count"])

    def test_real_configuration_preview_precedes_discovery_and_probe(self):
        def discover(interface, scope, **kwargs):
            previews = [event for event in self.events if event["type"] == "preview"]
            self.assertTrue(previews)
            first = previews[0]["report"]
            self.assertEqual("scan", first["mode"])
            devices = {device["ip"]: device for device in first["devices"]}
            self.assertEqual("local", devices[SECOND["ipv4"]]["kind"])
            self.assertEqual("configured", devices[SECOND["gateway"]]["status"])
            self.assertEqual("router", devices[SECOND["gateway"]]["display_type"])
            self.assertTrue(first["summary"]["in_progress"])
            self.assertTrue(first["scope"]["partial"])
            self.assertFalse(any(ip.startswith("192.168.10.") for ip in devices))
            self.probe.assert_not_called()
            return {"devices": [], "warnings": []}
        self.discovery.side_effect = discover
        result = self.run_job("scan")
        self.assertFalse(result["report"]["summary"].get("in_progress", False))
        self.assertFalse(result["report"]["scope"]["partial"])

    def test_live_preview_exists_before_sniff_permission_failure(self):
        self.capture.side_effect = CaptureUnavailable("synthetic BPF denied")
        with self.assertRaises(CaptureUnavailable):
            self.run_job("sniff")
        previews = [event["report"] for event in self.events if event["type"] == "preview"]
        self.assertEqual(1, len(previews))
        self.assertEqual(SECOND["ipv4"], previews[0]["scope"]["source_ip"])
        self.discovery.assert_not_called()

    def test_service_advertisement_is_merged_with_cache_and_probe_evidence(self):
        device = {"ip": "192.168.20.22", "status": "observed", "hostname": "printer.local",
                  "advertised_name": "Office printer", "services": [{"source": "mdns",
                  "service_type": "_ipp._tcp.local.", "properties": {"ty": "Acme LaserJet"}}],
                  "evidence": [{"source": "mdns-dns-sd", "confidence": "observed", "detail": "synthetic service"}]}
        self.discovery.return_value = {"devices": [device], "warnings": []}
        self.probe.return_value = {"hosts": [observed_host()], "completed": 1, "warnings": []}
        result = self.run_job("scan")
        host = next(record for record in result["report"]["devices"] if record["ip"] == device["ip"])
        self.assertEqual("printer", host["display_type"])
        self.assertEqual("inferred", host["type_source"])
        self.assertEqual("Office printer", host["display_name"])
        self.assertEqual({"mdns-dns-sd", "icmp"}, {item["source"] for item in host["evidence"]})
        self.assertEqual("responded", host["status"])
        service.validate_report(result["report"])

    def test_progressive_scan_previews_include_new_responses_and_are_independent(self):
        def respond(addresses, interface, **options):
            partial = {"hosts": [observed_host()], "completed": 1, "warnings": []}
            with patch("netscope.gui.service.time.monotonic", return_value=1000000000000):
                options["update"](partial)
            partial["hosts"].clear()
            return {"hosts": [observed_host()], "completed": 1, "warnings": []}
        self.probe.side_effect = respond
        self.run_job("scan")
        previews = [event for event in self.events if event["type"] == "preview" and event["phase"] == "scan"]
        self.assertEqual(1, len(previews))
        self.assertTrue(any(device["ip"] == "192.168.20.22" for device in previews[0]["report"]["devices"]))

    def test_stale_selection_fails_without_falling_back_to_default_route(self):
        for selected in ({**SECOND, "ipv4": "192.168.20.99"}, {**SECOND, "name": "Removed Wi-Fi"}):
            with self.subTest(selected=selected), self.assertRaisesRegex(ValueError, "刷新"):
                self.run_job("scan", interface=selected)
        self.assert_no_traffic()
        self.assertFalse(self.output.exists())

    def test_invalid_options_are_rejected_before_inspecting_or_sending(self):
        for options in ({"workers": 0}, {"workers": 65}, {"timeout": float("nan")},
                        {"timeout": float("inf")}, {"ports": [0]}, {"ports": [True]},
                        {"max_hosts": 4097}, {"packet_limit": 1000001}, {"seconds": 0}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.run_job("scan", **options)
        self.inspect.assert_not_called()
        self.assert_no_traffic()

    def test_remote_unaligned_and_oversized_scopes_never_reach_probe(self):
        for options in ({"cidr": "198.51.100.0/24"}, {"cidr": "192.168.20.1/24"},
                        {"cidr": "192.168.20.0/24", "max_hosts": 10}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.run_job("scan", **options)
        self.assert_no_traffic()

    def test_stopping_scan_preserves_partial_evidence_and_exports_it(self):
        def interrupted(*args, **kwargs):
            self.stop.set()
            return {"hosts": [observed_host()], "attempted": 10, "completed": 1, "cancelled": True}
        self.probe.side_effect = interrupted
        result = self.run_job("scan")
        self.assertTrue(result["cancelled"])
        self.assertTrue(result["report"]["scope"]["partial"])
        self.assertEqual(1, result["report"]["scope"]["probed_hosts"])
        self.assertTrue(any(device["ip"] == "192.168.20.22" for device in result["report"]["devices"]))
        saved = json.loads(Path(result["paths"]["json"]).read_text(encoding="utf-8"))
        self.assertTrue(saved["summary"]["cancelled"])

    def test_pre_cancelled_job_makes_no_system_or_file_changes(self):
        self.stop.set()
        self.assertEqual({"kind": "scan", "cancelled": True}, self.run_job("scan"))
        self.inspect.assert_not_called()
        self.assert_no_traffic()
        self.assertFalse(self.output.exists())

    def test_capture_failure_logs_driver_guidance_and_never_runs_scan(self):
        self.capture.side_effect = CaptureUnavailable("Npcap unavailable")
        with self.assertRaises(CaptureUnavailable):
            self.run_job("sniff")
        self.probe.assert_not_called()
        self.socket.assert_not_called()
        self.assertTrue(any(event.get("level") == "ERROR" for event in self.events))
        self.assertTrue(any("Npcap" in event.get("message", "") for event in self.events))
        self.assertFalse(self.output.exists())

    def test_import_uses_supplied_historical_context_without_reading_live_system(self):
        source = self.directory / "old.pcap"
        source.write_bytes(b"mock capture fixture")
        observed = observed_host()
        observed["status"] = "observed"
        self.capture.return_value = {**empty_capture(), "devices": [observed], "packet_count": 12,
                                     "source": str(source), "duration_s": 0.1}
        result = self.run_job("import-pcap", pcap_path=source, local_ip=SECOND["ipv4"],
                              cidr="192.168.20.0/24", gateway=SECOND["gateway"])
        report = result["report"]
        self.inspect.assert_not_called()
        self.probe.assert_not_called()
        self.neighbors.assert_not_called()
        self.socket.assert_not_called()
        self.assertEqual("pcap", report["mode"])
        self.assertTrue(report["historical"])
        self.assertEqual(source, self.capture.call_args.kwargs["pcap_path"])
        self.assertEqual(SECOND["ipv4"], self.capture.call_args.args[0]["ipv4"])
        seen = next(device for device in report["devices"] if device["ip"] == observed["ip"])
        self.assertEqual(observed["evidence"][0]["timestamp"], seen["last_seen"])
        context = [item for device in report["devices"] for item in device["evidence"]
                   if item["source"] == "user-provided-context"]
        self.assertEqual(2, len(context))
        self.assertTrue(all(item["timestamp"] is None for item in context))
        service.validate_report(report)

    def test_invalid_capture_context_never_reads_packets(self):
        source = self.directory / "old.pcap"
        source.write_bytes(b"mock")
        for address in ("192.168.20.0", "192.168.20.255", "10.0.0.5", "not-an-ip", True):
            with self.subTest(address=address), self.assertRaises(ValueError):
                self.run_job("import-pcap", pcap_path=source, local_ip=address, cidr="192.168.20.0/24")
        self.inspect.assert_not_called()
        self.assert_no_traffic()

    def test_output_collision_uses_new_child_and_preserves_saved_report(self):
        first = self.run_job("demo")
        original = Path(first["paths"]["json"]).read_bytes()
        second = self.run_job("demo")
        self.assertEqual(self.output, Path(second["output_dir"]).parent)
        self.assertNotEqual(first["output_dir"], second["output_dir"])
        self.assertEqual(original, Path(first["paths"]["json"]).read_bytes())

    def test_load_saved_report_keeps_evidence_and_marks_historical(self):
        original = self.run_job("demo")["report"]
        source = self.output / "network.json"
        loaded = self.run_job("load-report", report_path=source)
        self.assertTrue(loaded["report"]["historical"])
        self.assertEqual(original["mode"], loaded["report"]["mode"])
        self.assertEqual(original["generated_at"], loaded["report"]["generated_at"])
        self.assertEqual(original["devices"][0]["evidence"], loaded["report"]["devices"][0]["evidence"])
        self.assertEqual({"json": str(source)}, loaded["paths"])
        self.inspect.assert_not_called()
        self.assert_no_traffic()

    def test_export_keeps_current_report_unchanged_and_preserves_historical_marker(self):
        report = service.gui_demo_report()
        report["historical"] = True
        before = copy.deepcopy(report)
        result = self.run_job("export", report=report)
        self.assertEqual(before, report)
        self.assertTrue(result["report"]["historical"])
        self.inspect.assert_not_called()
        self.assert_no_traffic()

    def test_display_callback_exception_does_not_destroy_collected_report(self):
        def broken_callback(event):
            raise RuntimeError("consumer gone")
        result = service.run_job({"kind": "demo", "output_dir": self.output}, broken_callback, self.stop)
        self.assertTrue(Path(result["paths"]["json"]).is_file())


class ReportImportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "network.json"
        self.report = service.gui_demo_report()

    def test_malformed_identity_fields_are_rejected_before_annotation(self):
        base = {"source": "mdns", "service_type": "_ipp._tcp.local.", "properties": {}}
        cases = ({"services": None}, {"services": {}}, {"services": "text"}, {"advertised_name": 42},
                 {"services": [None]}, {"services": [{**base, "source": ["mdns"]}]},
                 {"services": [{**base, "properties": None}]}, {"services": [{**base, "port": True}]})
        for fields in cases:
            report = copy.deepcopy(self.report)
            report["devices"][0].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                service.validate_report(report)

    def test_optional_arp_summary_survives_import_and_rejects_malformed_fields(self):
        summary = {"method": "arp", "status": "completed", "reason": "", "eligible_count": 254,
                   "skipped_count": 0, "attempted": 254, "completed": 254, "responses": 4,
                   "budget_exhausted": False}
        self.report["summary"]["arp_discovery"] = summary
        self.assertEqual(summary, service.validate_report(self.report)["summary"]["arp_discovery"])
        for value in ([], {**summary, "status": []}, {**summary, "responses": True},
                      {**summary, "attempted": -1}, {**summary, "completed": 4097},
                      {**summary, "budget_exhausted": "false"}, {**summary, "reason": "x" * 1001}):
            self.report["summary"]["arp_discovery"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                service.validate_report(self.report)

    def test_identity_field_limits_are_enforced_without_rejecting_valid_metadata(self):
        base = {"source": "mdns", "service_type": "_ipp._tcp.local.", "properties": {"ty": "Acme printer"}, "port": 631}
        report = copy.deepcopy(self.report)
        report["devices"][0].update(services=[base], advertised_name="Office printer")
        service.validate_report(report)
        cases = ({"services": [base] * 33}, {"advertised_name": "x" * 241},
                 {"services": [{**base, "service_type": "x" * 241}]},
                 {"services": [{**base, "properties": {"model": "x" * 241}}]},
                 {"services": [{**base, "properties": {str(i): "x" for i in range(17)}}]})
        for fields in cases:
            malformed = copy.deepcopy(report)
            malformed["devices"][0].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                service.validate_report(malformed)

    def test_optional_os_version_validates_text_and_provenance(self):
        report = copy.deepcopy(self.report)
        local = next(record for record in report["devices"] if record["kind"] == "local")
        remote = next(record for record in report["devices"] if record["kind"] == "device")
        local.update(os_version="macOS 27.2.1", os_version_source="local-system")
        remote.update(os_version="Windows 11", os_version_source="manual")
        self.assertEqual(service.validate_report(report), report)
        for values in (
            {"os_version": ["Windows 11"]}, {"os_version": ""},
            {"os_version": "Windows\n11"}, {"os_version": "X" * 121},
            {"os_version_source": "guessed"}, {"os_version_source": "local-system"},
            {"os_version_source": None},
        ):
            malformed = copy.deepcopy(report)
            edited = next(record for record in malformed["devices"] if record["id"] == remote["id"])
            edited.update(values)
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, "os_version"):
                service.validate_report(malformed)

    def test_rejects_duplicate_json_keys_nonfinite_numbers_and_oversized_file(self):
        for content in ('{"schema_version":"1.0","schema_version":"bad"}', '{"x": NaN}'):
            with self.subTest(content=content):
                self.path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    service.load_report(self.path)
        with self.path.open("wb") as stream:
            stream.truncate(service.MAX_REPORT_BYTES + 1)
        with self.assertRaisesRegex(ValueError, "20 MiB"):
            service.load_report(self.path)

    def test_invalid_graph_endpoints_kinds_and_duplicate_nodes_are_rejected(self):
        for mutation in (
            lambda report: report["edges"][0].update(target="does-not-exist"),
            lambda report: report["edges"][0].update(kind="physical-wire"),
            lambda report: report["edges"][0].update(source={"malformed": True}),
            lambda report: report["nodes"].append(copy.deepcopy(report["nodes"][0])),
            lambda report: report["nodes"][0].update(kind=["segment"]),
            lambda report: report["devices"][0].update(open_ports=[False]),
            lambda report: report["summary"].update(packet_count={"bad": 3}),
            lambda report: report["scope"].update(source_ip=12345),
            lambda report: report.update(historical="false"),
        ):
            report = copy.deepcopy(self.report)
            mutation(report)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                service.validate_report(report)

    def test_oversized_arrays_deep_trees_and_foreign_schema_are_rejected(self):
        for mutation in (
            lambda report: report.update(schema_version="999"),
            lambda report: report.update(flows=[{}] * 8193),
            lambda report: report["devices"][0].update(evidence=[{}] * 65),
            lambda report: report.update(extra="x" * 16385),
            lambda report: report["flows"][0].update(bytes=float("inf")),
        ):
            report = copy.deepcopy(self.report)
            mutation(report)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                service.validate_report(report)
        nested = self.report
        for unused in range(20):
            nested["extra"] = {}
            nested = nested["extra"]
        with self.assertRaisesRegex(ValueError, "过深"):
            service.validate_report(self.report)

    def test_untrusted_counts_are_recomputed_without_mutating_the_input(self):
        self.report["summary"].update(device_count=99999, fresh_remote_devices=99999)
        result = service.validate_report(self.report)
        self.assertEqual(7, result["summary"]["device_count"])
        self.assertEqual(5, result["summary"]["fresh_remote_devices"])
        self.assertEqual(99999, self.report["summary"]["device_count"])


if __name__ == "__main__":
    unittest.main()
