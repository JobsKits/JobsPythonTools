"""Synthetic headers only: these tests never open a network socket."""

import errno
import ipaddress
import json
import struct
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from netscope.passive import CaptureUnavailable, PacketSummaryCollector, _capture_error, _resolve_interface, capture, parse_lldp


INTERFACE = {"name": "Ethernet", "ipv4": "192.168.10.20", "prefixlen": 24, "index": 7}
MAC = bytes.fromhex("020000000002")
GATEWAY_MAC = bytes.fromhex("020000000001")


def frame(kind, payload, mac=MAC, vlan=False):
    if vlan:
        return b"\xff" * 6 + mac + struct.pack("!HHH", 0x8100, 42, kind) + payload
    return b"\xff" * 6 + mac + struct.pack("!H", kind) + payload


def arp(source, target, mac=MAC, operation=1):
    return struct.pack("!HHBBH", 1, 0x0800, 6, 4, operation) + mac + ipaddress.IPv4Address(source).packed + b"\0" * 6 + ipaddress.IPv4Address(target).packed


def ipv4(source, target, protocol=6, payload=b""):
    return struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), 1, 0, 64, protocol, 0, ipaddress.IPv4Address(source).packed, ipaddress.IPv4Address(target).packed) + payload


def ipv6(source, target, protocol=17):
    return struct.pack("!IHBB16s16s", 6 << 28, 0, protocol, 64, ipaddress.IPv6Address(source).packed, ipaddress.IPv6Address(target).packed)


def tlv(kind, value):
    return struct.pack("!H", (kind << 9) | len(value)) + value


def lldp(port=b"Gi1/0/4", ttl=120):
    return tlv(1, b"\x04" + MAC) + tlv(2, b"\x05" + port) + tlv(3, struct.pack("!H", ttl)) + tlv(5, b"Office-Switch") + b"\0\0"


class MetadataTests(unittest.TestCase):
    def test_arp_request_only_proves_sender_observation(self):
        collector = PacketSummaryCollector(INTERFACE)
        collector.feed_ethernet(frame(0x0806, arp("192.168.10.2", "192.168.10.199")), timestamp=1)
        result = collector.result()
        self.assertEqual(["192.168.10.2"], [device["ip"] for device in result["devices"]])
        self.assertEqual("02:00:00:00:00:02", result["devices"][0]["mac"])
        self.assertEqual("arp", result["devices"][0]["evidence"][0]["source"])

    def test_arp_probe_zero_source_is_not_device(self):
        collector = PacketSummaryCollector(INTERFACE)
        collector.feed_ethernet(frame(0x0806, arp("0.0.0.0", "192.168.10.9")))
        self.assertEqual([], collector.result()["devices"])

    def test_remote_source_never_inherits_gateway_mac(self):
        collector = PacketSummaryCollector(INTERFACE)
        collector.feed_ethernet(frame(0x0800, ipv4("203.0.113.2", "192.168.10.20"), mac=GATEWAY_MAC))
        result = collector.result()
        self.assertEqual([], result["devices"])
        self.assertEqual("203.0.113.2", result["flows"][0]["source"])
        self.assertNotIn("mac", result["flows"][0])

    def test_target_does_not_become_online_device(self):
        collector = PacketSummaryCollector(INTERFACE)
        collector.feed_ethernet(frame(0x0800, ipv4("192.168.10.2", "192.168.10.88")))
        self.assertEqual(["192.168.10.2"], [device["ip"] for device in collector.result()["devices"]])

    def test_metadata_omits_payload_and_ports(self):
        collector = PacketSummaryCollector(INTERFACE)
        secret = b"private-cookie=never-export-this"
        collector.feed_ethernet(frame(0x0800, ipv4("192.168.10.2", "192.168.10.3", payload=secret)))
        encoded = json.dumps(collector.result())
        self.assertNotIn("private-cookie", encoded)
        self.assertNotIn("never-export", encoded)

    def test_lldp_vlan_and_shutdown_ttl(self):
        collector = PacketSummaryCollector(INTERFACE)
        collector.feed_ethernet(frame(0x88CC, lldp(ttl=0), vlan=True))
        result = collector.result()
        self.assertEqual(1, len(result["advertisements"]))
        self.assertEqual(0, result["advertisements"][0]["ttl"])
        self.assertEqual("Office-Switch", result["advertisements"][0]["system_name"])
        self.assertEqual("Gi1/0/4", result["advertisements"][0]["port_id"])
        self.assertEqual([], result["devices"])

    def test_lldp_truncation_order_duplicates_and_end_required(self):
        valid = lldp()
        self.assertIsNotNone(parse_lldp(valid))
        for end in range(len(valid)):
            self.assertIsNone(parse_lldp(valid[:end]), f"truncated at {end}")
        self.assertIsNone(parse_lldp(tlv(2, b"\x05port") + valid))
        self.assertIsNone(parse_lldp(valid[:-2] + tlv(3, b"\0\x78") + b"\0\0"))
        self.assertIsNone(parse_lldp(valid[:-2] + b"\0\x01x"))

    def test_ipv6_flow_has_no_ipv4_mac_assignment(self):
        collector = PacketSummaryCollector(INTERFACE)
        collector.feed_ethernet(frame(0x86DD, ipv6("2001:db8::3", "2001:db8::4")))
        result = collector.result()
        self.assertEqual([], result["devices"])
        self.assertEqual("UDP/IPv6", result["flows"][0]["protocol"])

    def test_collection_bounds_and_existing_flow_updates(self):
        collector = PacketSummaryCollector(INTERFACE, max_devices=2, max_flows=2, max_advertisements=1)
        for host in range(2, 9):
            collector.feed_ethernet(frame(0x0800, ipv4(f"192.168.10.{host}", "192.168.10.20")))
            collector.feed_ethernet(frame(0x88CC, lldp(port=str(host).encode())))
        collector.feed_ethernet(frame(0x0800, ipv4("192.168.10.2", "192.168.10.20")))
        result = collector.result()
        self.assertEqual(2, len(result["devices"]))
        self.assertEqual(2, len(result["flows"]))
        self.assertEqual(1, len(result["advertisements"]))
        self.assertEqual(2, result["flows"][0]["packets"])
        self.assertEqual(3, len(result["warnings"]))
        self.assertGreater(result["dropped_observations"]["devices"], 0)

    def test_conflicting_macs_do_not_select_arbitrary_identity(self):
        collector = PacketSummaryCollector(INTERFACE)
        for value in (2, 3, 4, 5, 6, 7):
            mac = bytes([2, 0, 0, 0, 0, value])
            collector.feed_ethernet(frame(0x0806, arp("192.168.10.2", "192.168.10.20", mac), mac=mac))
        result = collector.result()
        self.assertIsNone(result["devices"][0]["mac"])
        self.assertEqual(4, len(result["devices"][0]["mac_conflicts"]))
        self.assertEqual(1, len(result["devices"][0]["evidence"]))
        self.assertEqual(1, len(result["warnings"]))

    def test_malformed_headers_are_ignored(self):
        collector = PacketSummaryCollector(INTERFACE)
        collector.feed_ethernet(b"\0")
        collector.feed_ethernet(frame(0x0800, b"\x45"))
        collector.feed_ethernet(frame(0x8100, b"\0"))
        collector.feed_ethernet(frame(0x0806, b"\0" * 28))
        self.assertEqual(4, collector.packet_count)
        self.assertEqual([], collector.result()["devices"])

    def test_non_ethernet_ip_device_has_no_mac(self):
        collector = PacketSummaryCollector(INTERFACE)
        collector.feed_ip(ipv4("192.168.10.2", "192.168.10.20"))
        self.assertIsNone(collector.result()["devices"][0]["mac"])


class CaptureControlTests(unittest.TestCase):
    def setUp(self):
        # Live permissions have their own fake-device tests. Keep these backend
        # lifecycle tests independent of the test host's real /dev/bpf rights.
        preflight = patch("netscope.passive.check_capture_access", return_value=SimpleNamespace(status="ready"))
        preflight.start()
        self.addCleanup(preflight.stop)

    def test_npcap_guid_is_selected_by_ipv4(self):
        wrong = SimpleNamespace(name="Ethernet", ip="192.168.10.99", ips={}, index=1)
        right = SimpleNamespace(name="\\Device\\NPF_{EXAMPLE}", ip="192.168.10.20", ips={}, index=7)
        scapy = SimpleNamespace(conf=SimpleNamespace(ifaces={1: wrong, 7: right}))
        self.assertIs(right, _resolve_interface(scapy, INTERFACE))

    def test_no_alias_fallback_to_wrong_interface(self):
        wrong = SimpleNamespace(name="Ethernet", ip="192.168.10.99", ips={}, index=7)
        with self.assertRaises(CaptureUnavailable):
            _resolve_interface(SimpleNamespace(conf=SimpleNamespace(ifaces={7: wrong})), INTERFACE)

    def test_missing_scapy_is_friendly_error(self):
        with patch("netscope.passive.importlib.import_module", side_effect=ImportError("missing")):
            with self.assertRaisesRegex(CaptureUnavailable, "Scapy"):
                capture(INTERFACE)

    def test_pre_cancelled_capture_does_not_import_scapy(self):
        event = threading.Event()
        event.set()
        with patch("netscope.passive._load_scapy") as load:
            self.assertTrue(capture(INTERFACE, stop_event=event)["cancelled"])
            load.assert_not_called()

    def test_idle_capture_cancels_without_waiting_for_packet(self):
        instances = []

        class IdleSniffer:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.running = False
                self.stopped = threading.Event()
                instances.append(self)

            def start(self):
                def run():
                    self.running = True
                    self.kwargs["started_callback"]()
                    self.stopped.wait(5)
                    self.running = False
                self.thread = threading.Thread(target=run, daemon=True)
                self.thread.start()

            def stop(self, join=True):
                self.stopped.set()
                if join:
                    self.thread.join()

            def join(self, timeout=None):
                self.thread.join(timeout=timeout)

        right = SimpleNamespace(name="Ethernet", ip="192.168.10.20", ips={}, index=7)
        scapy = SimpleNamespace(conf=SimpleNamespace(ifaces={7: right}), AsyncSniffer=IdleSniffer)
        event = threading.Event()
        timer = threading.Timer(0.05, event.set)
        timer.start()
        started = time.monotonic()
        try:
            with patch("netscope.passive._load_scapy", return_value=scapy):
                result = capture(INTERFACE, seconds=30, stop_event=event)
        finally:
            timer.cancel()
        self.assertLess(time.monotonic() - started, 2)
        self.assertTrue(result["cancelled"])
        self.assertFalse(instances[0].kwargs["store"])
        self.assertFalse(instances[0].kwargs["promisc"])
        self.assertNotIn("timeout", instances[0].kwargs)
        self.assertFalse(instances[0].thread.is_alive())

    def test_api_errors_keep_original_cause_without_permission_advice(self):
        error = ValueError("'timeout' isn't supported with AsyncSniffer. Use join(timeout=1)")
        message = str(_capture_error(error))
        self.assertIn(str(error), message)
        self.assertIn("ValueError", message)
        self.assertNotIn("权限", message)
        self.assertNotIn("Npcap", message)

    def test_permission_errors_receive_platform_specific_permission_advice(self):
        for error in (PermissionError("capture denied"), OSError(errno.EACCES, "denied"), OSError(errno.EPERM, "not permitted")):
            with self.subTest(error=error):
                with patch("netscope.capture_permissions.sys.platform", "linux"):
                    message = str(_capture_error(error))
                self.assertIn(str(error), message)
                self.assertIn("抓包权限", message)
                self.assertIn("CAP_NET_RAW", message)
                self.assertNotIn("Npcap", message)

    def test_unrelated_os_errors_do_not_receive_permission_advice(self):
        error = OSError(errno.ENODEV, "interface disappeared")
        message = str(_capture_error(error))
        self.assertIn(str(error), message)
        self.assertNotIn("权限", message)
        self.assertNotIn("Npcap", message)

    def test_offline_stream_has_no_interface_lookup_and_honors_limit(self):
        class FakePacket:
            time = 1
            wirelen = 60

            def getlayer(self, layer):
                return frame(0x0800, ipv4("192.168.10.2", "192.168.10.20")) if layer == "Ether" else None

        class FakeReader:
            def __init__(self, path):
                self.path = path

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def __iter__(self):
                for _ in range(100):
                    yield FakePacket()

        scapy = SimpleNamespace(PcapReader=FakeReader, Ether="Ether", IP="IP", IPv6="IPv6")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.pcap"
            path.write_bytes(b"placeholder")
            with patch("netscope.passive._load_scapy", return_value=scapy):
                result = capture(INTERFACE, pcap_path=path, packet_limit=3)
        self.assertEqual(3, result["packet_count"])
        self.assertEqual(3, result["flows"][0]["packets"])
        self.assertEqual("pcap", result["source"])
        self.assertTrue(any("历史" in warning for warning in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
