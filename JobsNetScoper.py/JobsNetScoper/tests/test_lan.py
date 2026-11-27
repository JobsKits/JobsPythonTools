"""ARP packet fixtures only: all sending and permission checks are replaced."""

import socket
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from netscope import lan
from netscope.capture_permissions import CaptureAccess

try:
    from scapy.config import conf
    from scapy.interfaces import NetworkInterfaceDict
    # Packet-class import normally refreshes host interfaces/routes. Prevent
    # that unrelated I/O as well as the (replaced) actual ARP send/receive.
    with patch.object(conf, "route", SimpleNamespace(routes=[])), patch.object(
        conf, "route6", SimpleNamespace(routes=[])
    ), patch.object(NetworkInterfaceDict, "reload"), patch(
        "socket.socket.__init__", side_effect=AssertionError("packet fixtures must not open sockets")
    ):
        from scapy.layers.l2 import ARP, Ether
    SCAPY = True
except ImportError:
    SCAPY = False


IFACE = {"name": "fixture0", "index": 7, "ipv4": "192.0.2.20", "prefixlen": 24,
         "mac": "02:00:00:00:00:20", "is_up": True}
TARGET = "192.0.2.77"
PEER_MAC = "02:00:00:00:00:77"


@unittest.skipUnless(SCAPY, "Scapy packet classes required; no socket is opened")
class ArpDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.device = SimpleNamespace(name="fixture0", network_name="fixture-guid", index=7,
                                      ip=IFACE["ipv4"], ips={4: [IFACE["ipv4"]]}, mac=IFACE["mac"])
        self.backend = SimpleNamespace(Ether=Ether, ARP=ARP,
             conf=SimpleNamespace(ifaces={7: self.device}), srp=Mock(return_value=([], [])))
        self.socket_patch = patch.object(socket, "socket", side_effect=AssertionError("test opened a network socket"))
        self.socket_patch.start()
        self.load_patch = patch.object(lan, "_load_scapy", return_value=self.backend)
        self.load_patch.start()
        self.access_patch = patch.object(lan, "check_capture_access",
                         return_value=CaptureAccess("linux", "unknown", "fixture"))
        self.access_patch.start()

    def tearDown(self):
        self.access_patch.stop()
        self.load_patch.stop()
        self.socket_patch.stop()

    def reply(self, request, *, mac=PEER_MAC, source=None, dest=None, iface="fixture0"):
        frame = Ether(src=mac, dst=IFACE["mac"]) / ARP(op=2, psrc=source or request[ARP].pdst,
                 hwsrc=mac, pdst=dest or IFACE["ipv4"], hwdst=IFACE["mac"])
        frame.sniffed_on = iface
        return frame

    def test_real_correlated_arp_reply_is_host_without_icmp(self):
        self.backend.srp.side_effect = lambda packets, **kw: ([(packets[0], self.reply(packets[0]))], [])
        updates = []
        result = lan.probe_arp([TARGET], IFACE, update=updates.append)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["attempted"], 1)
        self.assertEqual(result["completed"], 1)
        self.assertEqual(result["hosts"][0]["ip"], TARGET)
        self.assertEqual(result["hosts"][0]["mac"], PEER_MAC)
        self.assertEqual(result["hosts"][0]["evidence"][0]["source"], "arp-reply")
        self.assertEqual(result["hosts"][0]["status"], "responded")
        self.assertNotIn("device_type", result["hosts"][0])
        call = self.backend.srp.call_args
        self.assertIs(call.kwargs["iface"], self.device)
        self.assertFalse(call.kwargs["promisc"])
        self.assertFalse(call.kwargs["threaded"])
        self.assertTrue(call.kwargs["chainEX"])
        self.assertEqual(call.args[0][0][ARP].psrc, IFACE["ipv4"])
        self.assertEqual(call.args[0][0][Ether].src, IFACE["mac"])
        updates[0]["hosts"][0]["mac"] = "changed"
        self.assertEqual(result["hosts"][0]["mac"], PEER_MAC)

    def test_no_answers_does_not_invent_nodes(self):
        result = lan.probe_arp([TARGET, "192.0.2.78"], IFACE)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["hosts"], [])
        self.assertEqual(result["completed"], 2)

    def test_scapy_single_bound_socket_label_is_not_an_interface_mismatch(self):
        self.backend.srp.side_effect = lambda packets, **kw: ([(packets[0], self.reply(packets[0], iface="socket0"))], [])
        result = lan.probe_arp([TARGET], IFACE)
        self.assertEqual([host["ip"] for host in result["hosts"]], [TARGET])

    def test_preflight_denied_skips_layer_two_without_loading_scapy(self):
        with patch.object(lan, "check_capture_access", return_value=CaptureAccess("macos", "permission_required", "BPF denied", True)), patch.object(lan, "_load_scapy") as load:
            result = lan.probe_arp([TARGET], IFACE)
        load.assert_not_called()
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["reason"], "permission_required")
        self.assertEqual(result["attempted"], 0)
        self.assertTrue(result["capture_access"]["can_repair"])

    def test_actual_permission_error_not_confused_with_generic_driver_error(self):
        self.backend.srp.side_effect = PermissionError("Operation not permitted")
        denied = lan.probe_arp([TARGET], IFACE)
        self.assertEqual(denied["status"], "failed")
        self.assertEqual(denied["reason"], "permission_required")
        self.assertEqual(denied["completed"], 0)
        self.backend.srp.side_effect = RuntimeError("Npcap missing fixture")
        missing = lan.probe_arp([TARGET], IFACE)
        self.assertEqual(missing["reason"], "backend_unavailable")
        self.assertNotIn("capture_access", missing)

    def test_preflight_exception_leaves_other_discovery_usable(self):
        with patch.object(lan, "check_capture_access", side_effect=OSError("fixture failure")):
            result = lan.probe_arp([TARGET], IFACE)
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["reason"], "preflight_unavailable")
        self.assertEqual(result["attempted"], 0)
        self.backend.srp.assert_not_called()

    def test_other_subnet_broadcast_local_and_multicast_never_sent(self):
        result = lan.probe_arp([TARGET, "198.51.100.77", IFACE["ipv4"], "192.0.2.0", "192.0.2.255", "224.0.0.1"], IFACE)
        self.assertEqual(result["eligible_count"], 1)
        self.assertEqual(result["skipped_count"], 5)
        self.assertEqual([p[ARP].pdst for p in self.backend.srp.call_args.args[0]], [TARGET])

    def test_wrong_interface_or_changed_mac_never_sent(self):
        self.device.name = "other0"
        self.device.index = 9
        result = lan.probe_arp([TARGET], IFACE)
        self.assertEqual(result["reason"], "interface_unavailable")
        self.backend.srp.assert_not_called()
        self.device.name = IFACE["name"]
        self.device.index = IFACE["index"]
        self.device.mac = "02:00:00:00:00:99"
        result = lan.probe_arp([TARGET], IFACE)
        self.assertEqual(result["reason"], "interface_unavailable")
        self.backend.srp.assert_not_called()

    def test_macos_placeholder_is_not_an_ethernet_source(self):
        self.device.mac = "02:00:00:00:00:00"
        with patch.object(lan.sys, "platform", "darwin"):
            result = lan.probe_arp([TARGET], dict(IFACE, mac=self.device.mac))
            self.assertEqual(result["reason"], "interface_unavailable")
            self.backend.srp.assert_not_called()
            result = lan.probe_arp([TARGET], IFACE)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(self.backend.srp.call_args.args[0][0][Ether].src, IFACE["mac"])

    def test_wrong_source_destination_interface_or_arp_opcode_is_ignored(self):
        def answers(packets, **kw):
            request = packets[0]
            wrong_op = self.reply(request)
            wrong_op[ARP].op = 1
            wrong_mac = self.reply(request)
            wrong_mac[Ether].src = "02:00:00:00:00:99"
            wrong_type = self.reply(request)
            wrong_type[ARP].ptype = 0x86dd
            packets = [self.reply(request, source="192.0.2.88"),
                       self.reply(request, dest="192.0.2.99"),
                       self.reply(request, iface="other0"), wrong_op, wrong_mac, wrong_type]
            return [(request, item) for item in packets], []
        self.backend.srp.side_effect = answers
        result = lan.probe_arp([TARGET], IFACE)
        self.assertEqual(result["hosts"], [])

    def test_reply_for_a_packet_not_in_this_batch_is_ignored(self):
        def answers(packets, **kw):
            other = Ether(src=IFACE["mac"], dst="ff:ff:ff:ff:ff:ff") / ARP(op=1, psrc=IFACE["ipv4"], hwsrc=IFACE["mac"], pdst="192.0.2.88")
            return [(other, self.reply(other))], []
        self.backend.srp.side_effect = answers
        self.assertEqual(lan.probe_arp([TARGET], IFACE)["hosts"], [])

    def test_cancel_retains_observed_results_and_sends_no_next_batch(self):
        stop = threading.Event()
        def answers(packets, **kw):
            stop.set()
            return [(packets[0], self.reply(packets[0]))], []
        self.backend.srp.side_effect = answers
        targets = [f"192.0.2.{n}" for n in range(30, 160)]
        result = lan.probe_arp(targets, IFACE, stop_event=stop)
        self.assertEqual(result["status"], "cancelled")
        self.assertTrue(result["cancelled"])
        self.assertEqual(result["completed"], 64)
        self.assertEqual(len(result["hosts"]), 1)
        self.backend.srp.assert_called_once()

    def test_cancel_before_start_sends_nothing(self):
        stop = threading.Event()
        stop.set()
        result = lan.probe_arp([TARGET], IFACE, stop_event=stop)
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(result["attempted"], 0)
        self.backend.srp.assert_not_called()

    def test_same_mac_multiple_addresses_produces_proxy_warning(self):
        self.backend.srp.side_effect = lambda packets, **kw: ([(p, self.reply(p)) for p in packets], [])
        result = lan.probe_arp([TARGET, "192.0.2.78"], IFACE)
        self.assertEqual(len(result["hosts"]), 2)
        self.assertTrue(any("代理 ARP" in line for line in result["warnings"]))

    def test_conflicting_mac_does_not_choose_one_as_identity(self):
        self.backend.srp.side_effect = lambda packets, **kw: ([(packets[0], self.reply(packets[0])),
                        (packets[0], self.reply(packets[0], mac="02:00:00:00:00:88"))], [])
        result = lan.probe_arp([TARGET], IFACE)
        self.assertIsNone(result["hosts"][0]["mac"])
        self.assertEqual(len(result["hosts"][0]["mac_conflicts"]), 2)

    def test_time_budget_reports_partial_coverage(self):
        with patch.object(lan.time, "monotonic", side_effect=[0.0, 0.0, 13.0]):
            result = lan.probe_arp([f"192.0.2.{n}" for n in range(30, 160)], IFACE)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["reason"], "time_budget")
        self.assertTrue(result["budget_exhausted"])
        self.assertEqual(result["completed"], 64)
        self.backend.srp.assert_called_once()

    def test_validation_prevents_accidental_large_or_invalid_requests(self):
        for addresses, timeout in (([TARGET]*4097, 0.8), (["not an ip"], 0.8), ([TARGET], float("nan")), ([TARGET], True)):
            with self.subTest(addresses=len(addresses), timeout=timeout):
                with self.assertRaises(ValueError):
                    lan.probe_arp(addresses, IFACE, timeout=timeout)
        self.backend.srp.assert_not_called()


if __name__ == "__main__":
    unittest.main()
