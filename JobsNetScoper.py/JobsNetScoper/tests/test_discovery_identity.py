"""Synthetic protocol evidence; tests never inspect or scan the runner's LAN."""

import copy
import ipaddress
import struct
import threading
import unittest
from unittest.mock import Mock, patch

from netscope import discovery, topology
from netscope.gui.preferences import annotate_report, annotation_key
from netscope.identification import classify_device


NIC = {"name": "en0", "ipv4": "192.168.1.15", "prefixlen": 24,
       "gateway": "192.168.1.1", "mac": "00:11:22:33:44:55", "is_up": True}
NETWORK = ipaddress.IPv4Network("192.168.1.0/24")
STAMP = "2026-11-20T00:00:00+00:00"


def rr(name, kind, value, ttl=120):
    if kind == 1:
        value = ipaddress.IPv4Address(value).packed
    elif kind == 12:
        value = discovery._encode_name(value)
    elif kind == 33:
        value = struct.pack("!HHH", 0, 0, value[0]) + discovery._encode_name(value[1])
    elif kind == 16:
        value = b"".join(bytes([len(text)]) + text for text in value)
    return discovery._encode_name(name) + struct.pack("!HHIH", kind, 0x8001, ttl, len(value)) + value


def response(*records):
    return struct.pack("!HHHHHH", 0, 0x8400, 0, len(records), 0, 0) + b"".join(records)


def printer_packet(ip="192.168.1.50", instance="Office.Printer"):
    name = (instance, "_ipp", "_tcp", "local")
    return response(
        rr("_ipp._tcp.local.", 12, name),
        rr(name, 33, (631, "printer.local.")),
        rr(name, 16, [b"ty=Acme LaserJet", b"usb_MFG=Acme", b"password=discard-me"]),
        rr("printer.local.", 1, ip),
    )


class DnsIdentityTests(unittest.TestCase):
    def setUp(self):
        self.socket = patch("socket.socket", side_effect=AssertionError("network forbidden"))
        self.socket.start()
        self.addCleanup(self.socket.stop)

    def test_correlated_ptr_srv_txt_a_chain_has_real_target_and_model(self):
        records = discovery.MdnsRecords(NETWORK)
        followups = records.feed(printer_packet(), "192.168.1.1")
        hosts = records.observations()
        self.assertEqual(1, len(hosts))
        device = hosts[0]
        self.assertEqual("192.168.1.50", device["ip"])
        self.assertNotEqual("192.168.1.1", device["ip"])
        self.assertEqual("printer.local", device["hostname"])
        self.assertEqual("Office.Printer", device["advertised_name"])
        self.assertEqual({"ty": "Acme LaserJet", "usb_mfg": "Acme"}, device["services"][0]["properties"])
        self.assertIn((("Office.Printer", "_ipp", "_tcp", "local"), 33), followups)
        self.assertTrue(any("发布者 192.168.1.1" in item["detail"] for item in device["evidence"]))
        self.assertEqual("printer", classify_device(device)[0])

    def test_split_dns_responses_correlate_without_assuming_sender_identity(self):
        records = discovery.MdnsRecords(NETWORK)
        instance = "Screen._googlecast._tcp.local."
        records.feed(response(rr(instance, 33, (8009, "screen.local.")),
                              rr(instance, 16, [b"md=Chromecast", b"fn=Living room"])), "192.168.1.1")
        self.assertEqual([], records.observations())
        records.feed(response(rr("screen.local.", 1, "192.168.1.22")), "192.168.1.1")
        device = records.observations()[0]
        self.assertEqual("Living room", device["advertised_name"])
        self.assertEqual("tv", classify_device(device)[0])

    def test_goodbye_removes_record_and_out_of_scope_addresses_are_ignored(self):
        records = discovery.MdnsRecords(NETWORK)
        records.feed(printer_packet(), "192.168.1.50")
        records.feed(response(rr("printer.local.", 1, "192.168.1.50", ttl=0)), "192.168.1.50")
        self.assertEqual([], records.observations())
        records.feed(printer_packet("203.0.113.8"), "192.168.1.50")
        self.assertEqual([], records.observations())

    def test_dns_parser_rejects_compression_cycles_truncation_and_extreme_counts(self):
        cycle = struct.pack("!HHHHHH", 0, 0x8400, 0, 1, 0, 0) + b"\xc0\x0c" + bytes(10)
        for packet in (cycle, printer_packet()[:-1], bytes(10), bytes(16385),
                       struct.pack("!HHHHHH", 0, 0x8400, 0, 999, 0, 0)):
            with self.subTest(packet=packet[:16]):
                self.assertEqual([], discovery.parse_dns_response(packet))

    def test_dns_compression_and_literal_period_in_instance_are_preserved(self):
        question = discovery._encode_name("p.local.") + struct.pack("!HH", 1, 1)
        packet = struct.pack("!HHHHHH", 0, 0x8400, 1, 1, 0, 0) + question
        packet += b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 10, 4) + bytes([192, 168, 1, 50])
        parsed = discovery.parse_dns_response(packet)
        self.assertEqual(("p", "local"), parsed[0]["name"])
        name = ("Study.Printer", "_ipp", "_tcp", "local")
        encoded = discovery.dns_question(name, 33)
        decoded, offset = discovery._dns_name(encoded, 12)
        self.assertEqual(name, decoded)
        self.assertEqual((33, 1), struct.unpack("!HH", encoded[offset:]))

    def test_reverse_mdns_name_is_a_real_name_clue(self):
        records = discovery.MdnsRecords(NETWORK)
        records.feed(response(rr("42.1.168.192.in-addr.arpa.", 12, "Ann-iPhone.local.")), "192.168.1.42")
        device = records.observations()[0]
        self.assertEqual("192.168.1.42", device["ip"])
        self.assertEqual("phone", classify_device(device)[0])


class UpnpIdentityTests(unittest.TestCase):
    def test_ssdp_validates_response_and_expired_advertisements(self):
        payload = (b"HTTP/1.1 200 OK\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n"
                   b"USN: uuid:test\r\nLOCATION: http://192.168.1.22:8000/device.xml\r\n"
                   b"SERVER: Example UPnP/1.0\r\nCACHE-CONTROL: max-age=120\r\n\r\n")
        result = discovery.parse_ssdp_response(payload)
        self.assertIn("MediaRenderer", result["st"])
        self.assertIsNone(discovery.parse_ssdp_response(payload.replace(b"max-age=120", b"max-age=0")))
        self.assertIsNone(discovery.parse_ssdp_response(payload.replace(b"200", b"302", 1)))
        self.assertIsNone(discovery.parse_ssdp_response(b"NOTIFY * HTTP/1.1\r\nST: fake\r\nUSN: x\r\n\r\n"))

    def test_description_location_never_resolves_or_follows_other_hosts(self):
        self.assertEqual((8000, "/device.xml?q=1"), discovery._description_target(
            "http://192.168.1.22:8000/device.xml?q=1", "192.168.1.22"))
        bad = ("http://example.com/device.xml", "http://192.168.1.23/x", "http://127.0.0.1/x",
               "https://192.168.1.22/x", "file:///etc/passwd", "http://user:pw@192.168.1.22/x",
               "http://192.168.1.22/x#fragment", "http://192.168.1.22/x\r\nX-Test: 1")
        with patch("socket.socket", side_effect=AssertionError("no network for invalid location")):
            for location in bad:
                with self.subTest(location=location):
                    self.assertIsNone(discovery._description_target(location, "192.168.1.22"))
                    self.assertEqual({}, discovery._fetch_description(location, "192.168.1.22", NIC["ipv4"],
                        1000000000000, threading.Event()))

    def test_root_device_fields_and_entities_are_handled_without_expansion(self):
        xml = b'''<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><device>
        <deviceType>urn:schemas-upnp-org:device:MediaRenderer:1</deviceType>
        <friendlyName>Living Room</friendlyName><manufacturer>Acme</manufacturer>
        <modelName>Smart TV 42</modelName><modelNumber>42</modelNumber>
        <deviceList><device><friendlyName>Nested service</friendlyName></device></deviceList>
        </device></root>'''
        properties = discovery.parse_upnp_description(xml)
        self.assertEqual("Living Room", properties["friendly_name"])
        self.assertEqual("Smart TV 42", properties["model_name"])
        malicious = '<!DOCTYPE root [<!ENTITY x "hello">]><root><device><friendlyName>&x;</friendlyName></device></root>'
        for content in (malicious.encode(), malicious.encode("utf-16"), b"<broken", b"x" * 32769):
            self.assertEqual({}, discovery.parse_upnp_description(content))

    def test_http_fetch_is_source_bound_bounded_and_does_not_follow_redirect(self):
        body = b"<root><device><friendlyName>Office</friendlyName><modelName>LaserJet</modelName></device></root>"
        connection = Mock()
        connection.__enter__ = Mock(return_value=connection)
        connection.__exit__ = Mock(return_value=False)
        connection.recv.side_effect = [b"HTTP/1.0 200 OK\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body]
        with patch("netscope.discovery.socket.socket", return_value=connection), patch("netscope.discovery.time.monotonic", return_value=10):
            properties = discovery._fetch_description("http://192.168.1.22:8000/root.xml", "192.168.1.22",
                                                      NIC["ipv4"], 11, threading.Event())
        self.assertEqual("LaserJet", properties["model_name"])
        connection.bind.assert_called_once_with((NIC["ipv4"], 0))
        connection.connect.assert_called_once_with(("192.168.1.22", 8000))
        connection.recv.side_effect = [b"HTTP/1.0 302 Found\r\nLocation: http://example.com\r\n\r\n"]
        with patch("netscope.discovery.socket.socket", return_value=connection), patch("netscope.discovery.time.monotonic", return_value=10):
            self.assertEqual({}, discovery._fetch_description("http://192.168.1.22/root.xml", "192.168.1.22",
                                                              NIC["ipv4"], 11, threading.Event()))


class ClassificationTests(unittest.TestCase):
    def classified(self, services=None, **fields):
        return classify_device({"services": services or [], **fields})

    def test_manufacturer_ports_and_generic_protocol_do_not_claim_hardware(self):
        for fields in ({"manufacturer": "Apple", "mac": "00:17:f2:00:00:01"},
                       {"hostname": "android-123"}, {"open_ports": [22, 80, 445]},
                       {"services": [{"source": "mdns", "service_type": "_smb._tcp.local.", "properties": {}}]},
                       {"services": [{"source": "ssdp", "service_type": "upnp:rootdevice", "properties": {"manufacturer": "Apple"}}]}):
            self.assertIsNone(self.classified(**fields))

    def test_declared_service_roles_are_qualified_and_models_take_precedence(self):
        printer = {"source": "mdns", "service_type": "_ipp._tcp.local.", "properties": {}}
        computer = {"source": "mdns", "service_type": "_device-info._tcp.local.", "properties": {"model": "MacBookPro18,3"}}
        classified = self.classified([printer])
        self.assertEqual(("printer", "inferred"), classified[:2])
        self.assertIn("代理", classified[2])
        self.assertEqual("laptop", self.classified([printer, computer])[0])
        self.assertEqual("tablet", self.classified(hostname="Galaxy-Tab-S8.local")[0])
        self.assertEqual("phone", self.classified(hostname="Pixel-8.local")[0])

    def test_conflicting_declared_models_stay_unknown(self):
        services = [{"source": "mdns", "service_type": "_device-info._tcp.local.", "properties": {"model": model}}
                    for model in ("iPhone15,2", "iPad14,3")]
        kind, origin, reason = self.classified(services)
        self.assertEqual(("unknown", "unknown"), (kind, origin))
        self.assertIn("冲突", reason)

    def test_local_address_survives_no_replies_and_remote_names_cannot_replace_it(self):
        scope, targets, _ = topology.make_scope(NIC, None)
        self.assertNotIn(NIC["ipv4"], targets)
        report = topology.build_report({"interfaces": [NIC], "hostname": "Jobs-MacBook-Air"}, NIC, scope, mode="scan",
            probes={"hosts": []}, identities={"devices": [{"ip": NIC["ipv4"], "status": "observed",
                "hostname": "spoofed-iPhone.local", "advertised_name": "Wrong phone"}]})
        local = next(device for device in annotate_report(report)["devices"] if device["kind"] == "local")
        self.assertEqual(NIC["ipv4"], local["ip"])
        self.assertEqual("Jobs-MacBook-Air", local["display_name"])
        self.assertEqual("laptop", local["display_type"])
        self.assertEqual("local", local["status"])

    def test_manual_annotation_wins_and_raw_service_evidence_is_preserved(self):
        record = discovery.MdnsRecords(NETWORK)
        record.feed(printer_packet(), "192.168.1.50")
        identity = record.observations()[0]
        identity["mac"] = "00:11:22:33:44:66"
        scope, _, _ = topology.make_scope(NIC, None)
        report = topology.build_report({"interfaces": [NIC]}, NIC, scope, mode="scan", identities={"devices": [identity]})
        device = next(d for d in report["devices"] if d["ip"] == "192.168.1.50")
        before = copy.deepcopy(device)
        annotation = {annotation_key(device, scope): {"display_name": "My device", "device_type": "desktop"}}
        saved = annotate_report(annotate_report(report, annotation))
        annotated = next(d for d in saved["devices"] if d["ip"] == device["ip"])
        self.assertEqual("manual", annotated["type_source"])
        self.assertEqual("desktop", annotated["display_type"])
        self.assertEqual("My device", annotated["display_name"])
        self.assertEqual(before["evidence"], annotated["evidence"])
        self.assertEqual(before["services"], annotated["services"])

    def test_default_route_precedes_link_local_but_explicit_selection_wins(self):
        link = {**NIC, "name": "en7", "ipv4": "169.254.223.162", "prefixlen": 16, "gateway": None}
        snapshot = {"interfaces": [link, NIC], "routes": [
            {"interface": "en0", "destination": "0.0.0.0/0", "gateway": "192.168.1.1", "metric": 10}]}
        self.assertEqual("en0", topology.choose_interface(snapshot)["name"])
        self.assertEqual("en7", topology.choose_interface(snapshot, "en7")["name"])
        _, _, warnings = topology.make_scope(link, None)
        self.assertTrue(any("169.254" in item and "DHCP" in item for item in warnings))


class DiscoveryLoopTests(unittest.TestCase):
    def test_pre_cancelled_discovery_never_opens_network(self):
        event = threading.Event()
        event.set()
        with patch("socket.socket", side_effect=AssertionError("cancelled discovery network")):
            result = discovery.discover_identities(NIC, {"cidr": str(NETWORK)}, stop_event=event)
        self.assertTrue(result["cancelled"])
        self.assertEqual([], result["devices"])

    def test_socket_errors_are_optional_identity_warnings(self):
        with patch("socket.socket", side_effect=OSError("synthetic source unavailable")):
            result = discovery.discover_identities(NIC, {"cidr": str(NETWORK)})
        self.assertEqual([], result["devices"])
        self.assertEqual(2, len(result["warnings"]))

    def test_selected_source_and_unicast_response_are_used_with_fixed_budgets(self):
        class FakeSocket:
            def __init__(self, packets):
                self.packets = packets
                self.sent = []
                self.options = []
                self.bound = None
                self.closed = False
            def bind(self, address): self.bound = address
            def setsockopt(self, *args): self.options.append(args)
            def setblocking(self, value): pass
            def sendto(self, data, target): self.sent.append((data, target))
            def recvfrom(self, limit): return self.packets.pop(0)
            def close(self): self.closed = True
        mdns = FakeSocket([(printer_packet(), ("192.168.1.50", 5353)),
                           (printer_packet("192.168.1.99"), ("203.0.113.5", 5353))])
        ssdp = FakeSocket([])
        clock = [0.0]
        def now():
            clock[0] += 0.1
            return clock[0]
        def ready(sockets, *_):
            return [sock for sock in sockets if sock.packets], [], []
        with patch("netscope.discovery.socket.socket", side_effect=[mdns, ssdp]), \
             patch("netscope.discovery.select.select", side_effect=ready), \
             patch("netscope.discovery.time.monotonic", side_effect=now):
            result = discovery.discover_identities(NIC, {"cidr": str(NETWORK)}, seconds=2.0)
        self.assertEqual(["192.168.1.50"], [device["ip"] for device in result["devices"]])
        self.assertEqual((NIC["ipv4"], 0), mdns.bound)
        self.assertEqual((NIC["ipv4"], 0), ssdp.bound)
        self.assertTrue(mdns.closed and ssdp.closed)
        self.assertLessEqual(len(mdns.sent), discovery._MAX_QUERIES)
        self.assertEqual({discovery._MDNS}, {target for _, target in mdns.sent})
        self.assertEqual({discovery._SSDP}, {target for _, target in ssdp.sent})
        self.assertLessEqual(clock[0], 4.0)


if __name__ == "__main__":
    unittest.main()
