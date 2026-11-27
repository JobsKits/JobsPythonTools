"""Fixtures and bounded execution checks. These tests never scan a network."""

import base64
import ctypes
import json
import socket
import struct
import subprocess
import threading
import unittest
from unittest.mock import MagicMock, patch

from netscope import system


IFACE = {"name": "Ethernet", "ipv4": "192.168.12.20", "prefixlen": 24, "index": 7}


class NeighborParsingTests(unittest.TestCase):
    def test_mac_formats_and_invalid_addresses(self):
        self.assertEqual(system.normalize_mac("a:b:c:d:e:f"), "0a:0b:0c:0d:0e:0f")
        self.assertEqual(system.normalize_mac("AA-BB-CC-DD-EE-FF"), "aa:bb:cc:dd:ee:ff")
        self.assertEqual(system.normalize_mac("aabb.ccdd.eeff"), "aa:bb:cc:dd:ee:ff")
        for invalid in (None, "00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff", "01:00:5e:00:00:01", "arbitrary"):
            self.assertIsNone(system.normalize_mac(invalid))

    def test_windows_single_object_stale_numeric_state(self):
        data = {"IPAddress": "192.168.12.1", "LinkLayerAddress": "AA-BB-CC-DD-EE-FF",
                "InterfaceAlias": "Ethernet", "InterfaceIndex": 7, "State": 4}
        parsed = system._windows_neighbors(data)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["state"], "Stale")
        self.assertEqual(parsed[0]["source"], "Get-NetNeighbor")
        self.assertNotIn("status", parsed[0])

    def test_windows_incomplete_unreachable_and_multicast_removed(self):
        data = {"IPAddress": "192.168.12.1", "LinkLayerAddress": "AA-BB-CC-DD-EE-FF", "State": 5}
        parsed = system._windows_neighbors([
            dict(data, State=0), dict(data, State=1),
            dict(data, IPAddress="224.0.0.1"), dict(data, IPAddress="::1"),
            dict(data, LinkLayerAddress="00-00-00-00-00-00"), data,
        ])
        self.assertEqual(len(parsed), 1)

    def test_linux_states_preserved(self):
        data = [{"dst": "10.0.0.1", "dev": "eth0", "lladdr": "02:01:02:03:04:05", "state": ["STALE"]},
                {"dst": "10.0.0.2", "dev": "eth0", "state": ["INCOMPLETE"]},
                {"dst": "10.0.0.3", "dev": "eth0", "lladdr": "02:01:02:03:04:06", "state": ["FAILED"]}]
        self.assertEqual(system._linux_neighbors(data)[0]["state"], "STALE")
        self.assertEqual(len(system._linux_neighbors(data)), 1)

    def test_darwin_unpadded_mac_and_interface(self):
        text = """? (10.0.0.1) at a:b:c:d:e:f on en0 ifscope [ethernet]
? (10.0.0.2) at (incomplete) on en0 ifscope [ethernet]
? (10.0.1.1) at 02:00:00:00:00:02 on en1 permanent [ethernet]
"""
        parsed = system._mac_neighbors(text)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["mac"], "0a:0b:0c:0d:0e:0f")
        self.assertEqual(parsed[1]["state"], "Permanent")
        self.assertEqual(len(system._filter_neighbors(parsed, {"name": "en1"})), 1)

    def test_proc_only_complete_entries_no_live_claim(self):
        text = """IP address HW type Flags HW address Mask Device
192.168.12.1 0x1 0x2 02:01:02:03:04:05 * eth0
192.168.12.2 0x1 0x0 00:00:00:00:00:00 * eth0
192.168.12.3 0x1 0x6 02:01:02:03:04:06 * eth0
"""
        parsed = system._proc_neighbors(text)
        self.assertEqual([row["state"] for row in parsed], ["Cached", "Permanent"])

    def test_interface_index_filter_and_same_subnet_other_nic(self):
        neighbors = [{"ip": "192.168.12.1", "interface": "Wi-Fi", "index": 8},
                     {"ip": "192.168.12.2", "interface": "adapter alias changed", "index": 7}]
        self.assertEqual(system._filter_neighbors(neighbors, IFACE), neighbors[1:])


class SnapshotParsingTests(unittest.TestCase):
    def test_windows_single_objects_and_metric_based_gateway(self):
        data = {
            "ips": {"IPAddress": "192.168.12.20", "PrefixLength": 24, "InterfaceAlias": "以太网",
                    "InterfaceIndex": 7, "AddressState": 4},
            "ipifs": {"InterfaceIndex": 7, "InterfaceMetric": 25, "Connected": True},
            "adapters": {"InterfaceIndex": 7, "MacAddress": "02-AA-BB-CC-DD-EE"},
            "routes": [
                {"DestinationPrefix": "0.0.0.0/0", "NextHop": "192.168.12.2", "InterfaceAlias": "以太网",
                 "InterfaceIndex": 7, "RouteMetric": 100},
                {"DestinationPrefix": "0.0.0.0/0", "NextHop": "192.168.12.1", "InterfaceAlias": "以太网",
                 "InterfaceIndex": 7, "RouteMetric": 1},
            ], "neighbors": None, "warnings": None,
        }
        parsed = system._parse_windows_snapshot(data)
        interface = parsed["interfaces"][0]
        self.assertEqual(interface["gateway"], "192.168.12.1")
        self.assertEqual(interface["mac"], "02:aa:bb:cc:dd:ee")
        self.assertEqual(parsed["routes"][1]["metric"], 26)

    def test_windows_duplicate_tentative_loopback_removed(self):
        base = {"IPAddress": "192.168.12.20", "PrefixLength": 24, "InterfaceIndex": 7}
        data = {"ips": [dict(base, AddressState=2), dict(base, AddressState=1),
                        dict(base, IPAddress="127.0.0.1"), dict(base, PrefixLength=33)]}
        self.assertEqual(system._parse_windows_snapshot(data)["interfaces"], [])

    def test_linux_multiple_ipv4_addresses_and_ipv6_ignored(self):
        data = [{"ifname": "eth0", "ifindex": 2, "flags": ["UP"], "address": "02:00:00:00:00:01",
                 "addr_info": [{"family": "inet", "local": "10.1.0.2", "prefixlen": 16},
                               {"family": "inet", "local": "10.2.0.2", "prefixlen": 24},
                               {"family": "inet6", "local": "fe80::1", "prefixlen": 64}]}]
        self.assertEqual(len(system._linux_interfaces(data)), 2)
        self.assertTrue(system._linux_interfaces(data)[0]["is_up"])

    def test_linux_policy_routes_preserved_local_broadcast_ignored(self):
        data = [{"dst": "default", "dev": "eth0", "gateway": "10.0.0.1", "metric": 30},
                {"dst": "10.0.0.0/8", "dev": "tun0", "table": 52},
                {"type": "local", "dst": "10.0.0.2", "dev": "eth0", "table": "local"}]
        parsed = system._linux_routes(data)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["destination"], "0.0.0.0/0")
        self.assertEqual(parsed[1]["table"], 52)

    @patch.object(socket, "if_nametoindex", side_effect=OSError("fixture"))
    def test_darwin_ifconfig_hex_mask_alias_down_and_loopback(self, _):
        text = """lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384
\tinet 127.0.0.1 netmask 0xff000000
en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tether 02:00:00:00:00:01
\tinet6 fe80::1%en0 prefixlen 64
\tinet 192.168.12.20 netmask 0xffffff00 broadcast 192.168.12.255
\tinet 192.168.13.20 netmask 255.255.255.0 broadcast 192.168.13.255
\tstatus: active
en1: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tinet 10.0.0.2 netmask 0xffffff00 broadcast 10.0.0.255
\tstatus: inactive
"""
        parsed = system._mac_interfaces(text)
        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0]["prefixlen"], 24)
        self.assertTrue(parsed[0]["is_up"])
        self.assertFalse(parsed[2]["is_up"])
        redacted = system._mac_interfaces(text.replace("02:00:00:00:00:01", "02:00:00:00:00:00"))
        self.assertIsNone(redacted[0]["mac"])

    def test_darwin_route_header_and_short_destinations(self):
        text = """Routing tables
Internet:
Destination        Gateway            Flags               Netif Expire
default            192.168.12.1       UGScg                 en0
10/8               link#9            UCS                   utun0
192.168.12         link#4            UCS                   en0
192.168.12.20      02:00:00:00:00:01  UHLWI                 en0
"""
        parsed = system._mac_routes(text)
        self.assertEqual([route["destination"] for route in parsed],
                         ["0.0.0.0/0", "10.0.0.0/8", "192.168.12.0/24", "192.168.12.20/32"])
        self.assertEqual(parsed[0]["interface"], "en0")

    def test_proc_routes_little_endian(self):
        text = """Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT
eth0 00000000 010CA8C0 0003 0 0 100 00000000 0 0 0
eth0 000CA8C0 00000000 0001 0 0 100 00FFFFFF 0 0 0
"""
        parsed = system._proc_routes(text)
        self.assertEqual(parsed[0]["gateway"], "192.168.12.1")
        self.assertEqual(parsed[1]["destination"], "192.168.12.0/24")
        self.assertIsNone(parsed[1]["gateway"])


class CommandAndProbeTests(unittest.TestCase):
    def test_local_os_versions_use_specific_platform_metadata(self):
        with patch.object(system.platform, "mac_ver", return_value=("27.2.1", ("", "", ""), "arm64")):
            self.assertEqual(system._local_os_version("Darwin"), "macOS 27.2.1")
        with patch.object(system.platform, "win32_ver", return_value=("11", "10.0.26100", "", "")):
            self.assertEqual(system._local_os_version("Windows"), "Windows 11 (10.0.26100)")
        with patch.object(system.platform, "freedesktop_os_release", return_value={"PRETTY_NAME": "Linux Example 42"}):
            self.assertEqual(system._local_os_version("Linux"), "Linux Example 42")
        with patch.object(system.platform, "freedesktop_os_release", side_effect=FileNotFoundError):
            self.assertEqual(system._local_os_version("Linux"), "")

    @patch.object(system.platform, "system", return_value="Darwin")
    @patch.object(system, "_run_command", return_value=subprocess.CompletedProcess([], 0, "", ""))
    def test_no_macos_neighbor_output_has_a_bounded_diagnostic(self, run, _):
        neighbors, warnings = system.read_neighbors()
        self.assertEqual(neighbors, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("缓存可能为空", warnings[0])
        self.assertIn("本地网络授权", warnings[0])
        run.assert_called_once_with(["/usr/sbin/arp", "-an"])

    @patch.object(system.subprocess, "run")
    def test_local_commands_no_shell_and_timeout(self, run):
        run.return_value = subprocess.CompletedProcess(["fixture"], 0, b"\xef\xbb\xbfhello", b"")
        output = system._run_command(["fixture", "argument with space"], timeout=2.0)
        self.assertEqual(output.stdout, "hello")
        self.assertEqual(run.call_args.kwargs["timeout"], 2.0)
        self.assertNotIn("shell", run.call_args.kwargs)
        self.assertEqual(run.call_args.kwargs["env"]["LC_ALL"], "C")

    @patch.object(system.shutil, "which", return_value="powershell.exe")
    @patch.object(system, "_run_command")
    def test_powershell_encoded_command_and_unicode_json(self, run, _):
        run.return_value = subprocess.CompletedProcess([], 0, '{"name":"以太网"}', "")
        self.assertEqual(system._powershell("Get-Item fixture")["name"], "以太网")
        args = run.call_args.args[0]
        self.assertIn("-NonInteractive", args)
        decoded = base64.b64decode(args[-1]).decode("utf-16le")
        self.assertIn("OutputEncoding", decoded)

    def test_ping_positive_exact_target_and_rtt(self):
        text = "64 bytes from 192.168.12.1: icmp_seq=0 ttl=64 time=1.234 ms"
        self.assertEqual(system._parse_ping_reply(text, 0, "192.168.12.1"), (True, 1.234))
        self.assertEqual(system._parse_ping_reply(text, 0, "192.168.12.11"), (False, None))

    def test_windows_unreachable_exit_zero_is_not_alive(self):
        text = "Reply from 192.168.12.20: Destination host unreachable.\nPackets: Sent = 1, Received = 1, Lost = 0"
        self.assertEqual(system._parse_ping_reply(text, 0, "192.168.12.1"), (False, None))
        text = "Reply from 192.168.12.1: bytes=32 time<1ms TTL=64"
        self.assertEqual(system._parse_ping_reply(text, 0, "192.168.12.1"), (True, None))

    @patch.object(system.shutil, "which", return_value="/usr/bin/ping")
    def test_ping_source_and_os_timeout_units(self, _):
        linux = system._ping_command("192.168.12.1", IFACE["ipv4"], "Linux", 0.8)
        darwin = system._ping_command("192.168.12.1", IFACE["ipv4"], "Darwin", 0.8)
        self.assertEqual(linux[linux.index("-I") + 1], IFACE["ipv4"])
        self.assertEqual(linux[linux.index("-W") + 1], "1")
        self.assertEqual(darwin[darwin.index("-S") + 1], IFACE["ipv4"])
        self.assertEqual(darwin[darwin.index("-W") + 1], "800")

    @patch.object(system, "_probe_one")
    def test_validation_prevents_invalid_or_excessive_probes(self, probe):
        for kwargs in ({"workers": 100}, {"timeout": float("nan")}, {"timeout": 0},
                       {"ports": [0]}, {"ports": list(range(1, 18))}):
            with self.assertRaises(ValueError):
                system.probe_hosts(["192.168.12.1"], IFACE, **kwargs)
        for addresses in (["224.0.0.1"], ["127.0.0.1"], ["; rm -rf /"], ["10.0.0.1"] * 4097):
            with self.assertRaises(ValueError):
                system.probe_hosts(addresses, IFACE)
        probe.assert_not_called()

    @patch.object(system, "_probe_one")
    def test_cancelled_before_start_does_not_probe(self, probe):
        event = threading.Event()
        event.set()
        result = system.probe_hosts(["192.168.12.1"], IFACE, stop_event=event)
        self.assertTrue(result["cancelled"])
        self.assertEqual(result["attempted"], 0)
        probe.assert_not_called()

    @patch.object(system, "_probe_one")
    def test_cancellation_preserves_completed_results_and_stops_submission(self, probe):
        event = threading.Event()
        def fake_probe(address, interface, timeout, ports, stop):
            event.set()
            return {"ip": address, "status": "responded"}, ["fixture warning"], True
        probe.side_effect = fake_probe
        result = system.probe_hosts([f"192.168.12.{i}" for i in range(1, 5)], IFACE,
                                    workers=1, stop_event=event)
        self.assertEqual(probe.call_count, 1)
        self.assertTrue(result["cancelled"])
        self.assertEqual(result["completed"], 1)
        self.assertEqual(len(result["hosts"]), 1)

    @patch.object(system, "_probe_one")
    def test_duplicates_sorted_and_progress_total(self, probe):
        probe.side_effect = lambda address, *args: ({"ip": address}, ["same warning"], True)
        progress = MagicMock()
        result = system.probe_hosts(["192.168.12.9", "192.168.12.2", "192.168.12.9"],
                                    IFACE, workers=1, progress=progress)
        self.assertEqual([host["ip"] for host in result["hosts"]], ["192.168.12.2", "192.168.12.9"])
        self.assertEqual(result["warnings"], ["same warning"])
        self.assertEqual(progress.call_args.args, (2, 2))

    @patch.object(system.platform, "system", return_value="Linux")
    @patch.object(system, "_run_command", side_effect=subprocess.TimeoutExpired("ping", 1))
    def test_ping_timeout_is_not_false_positive(self, run, _):
        host, warnings, attempted = system._probe_one("192.168.12.1", IFACE, 0.8, [], threading.Event())
        self.assertIsNone(host)
        self.assertTrue(attempted)
        self.assertEqual(warnings, [])
        self.assertAlmostEqual(run.call_args.kwargs["timeout"], 1.55)

    @patch.object(system.platform, "system", return_value="Linux")
    @patch.object(system, "_run_command", return_value=subprocess.CompletedProcess([], 1, "", ""))
    @patch.object(system.socket, "socket")
    def test_tcp_probe_binds_source_and_does_not_invent_latency(self, sock, *_):
        connection = sock.return_value.__enter__.return_value
        connection.connect_ex.return_value = 0
        host, warnings, _ = system._probe_one("192.168.12.1", IFACE, 0.8, [443], threading.Event())
        connection.bind.assert_called_once_with((IFACE["ipv4"], 0))
        self.assertEqual(host["open_ports"], [443])
        self.assertIsNone(host["rtt_ms"])
        self.assertEqual(host["evidence"][0]["source"], "tcp-connect")

    @patch.object(system.platform, "system", return_value="Windows")
    @patch.object(system, "_powershell")
    def test_read_neighbors_single_object_filtered(self, powershell, _):
        powershell.return_value = {"IPAddress": "192.168.12.1", "LinkLayerAddress": "02:01:02:03:04:05",
                                   "InterfaceAlias": "Ethernet", "InterfaceIndex": 7, "State": 4}
        neighbors, warnings = system.read_neighbors(IFACE)
        self.assertEqual(len(neighbors), 1)
        self.assertEqual(warnings, [])
        self.assertNotIn("\n | Convert", powershell.call_args.args[0])


class NativeWindowsIcmpTests(unittest.TestCase):
    def make_dll(self, status=0, address="192.168.12.1", count=1):
        dll = MagicMock()
        dll.IcmpCreateFile.return_value = 1234
        def send(*args):
            reply = args[9]
            header = socket.inet_aton(address) + struct.pack("=II", status, 7)
            reply.raw = header + bytes(len(reply) - len(header))
            return count
        dll.IcmpSendEcho2Ex.side_effect = send
        return dll

    def test_source_address_reply_header_and_handle_cleanup(self):
        dll = self.make_dll()
        with patch.object(ctypes, "WinDLL", create=True, return_value=dll):
            self.assertEqual(system._windows_icmp("192.168.12.1", IFACE["ipv4"], 0.8), (True, 7.0))
        args = dll.IcmpSendEcho2Ex.call_args.args
        self.assertEqual(args[4], struct.unpack("=I", socket.inet_aton(IFACE["ipv4"]))[0])
        self.assertEqual(args[-1], 800)
        dll.IcmpCloseHandle.assert_called_once_with(1234)

    def test_unreachable_status_is_not_alive(self):
        for status, address in ((11003, "192.168.12.1"), (0, "192.168.12.254")):
            dll = self.make_dll(status=status, address=address)
            with patch.object(ctypes, "WinDLL", create=True, return_value=dll):
                self.assertEqual(system._windows_icmp("192.168.12.1", IFACE["ipv4"], 0.8), (False, None))
            dll.IcmpCloseHandle.assert_called_once()

    def test_native_timeout_and_permission_error(self):
        for error, raises in ((11010, False), (5, True)):
            dll = self.make_dll(count=0)
            with patch.object(ctypes, "WinDLL", create=True, return_value=dll), \
                    patch.object(ctypes, "get_last_error", create=True, return_value=error):
                if raises:
                    with self.assertRaises(OSError):
                        system._windows_icmp("192.168.12.1", IFACE["ipv4"], 0.8)
                else:
                    self.assertEqual(system._windows_icmp("192.168.12.1", IFACE["ipv4"], 0.8), (False, None))
            dll.IcmpCloseHandle.assert_called_once()


if __name__ == "__main__":
    unittest.main()
