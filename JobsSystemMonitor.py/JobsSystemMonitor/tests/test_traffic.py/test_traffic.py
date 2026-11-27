"""Regression tests for process and connection traffic accounting. Created by Jobs."""

import collections
import ipaddress
import struct
import subprocess
import unittest
from unittest.mock import patch

from jobs_system_monitor import traffic, windows_traffic


class NettopTests(unittest.TestCase):
    HEADER = ",interface,bytes_in,bytes_out,\n"
    CONNECTION = "tcp4 127.0.0.1:50500<->127.0.0.1:8080"

    def snapshot(self, received, sent, socket_received, socket_sent):
        """Produce one nettop sample with a process summary and a socket."""
        return subprocess.CompletedProcess(
            (), 0,
            self.HEADER + f"Example, Inc.123,,{received},{sent},\n"
            f"{self.CONNECTION},lo0,{socket_received},{socket_sent},\n"
            "udp4 *:*<->*:*,,,,\n",
            "",
        )

    def test_uses_process_delta_and_independent_connection_delta(self):
        samples = [self.snapshot(100, 200, 10, 20), self.snapshot(130, 250, 12, 40)]
        with (
            patch.object(traffic.subprocess, "run", side_effect=samples),
            patch.object(traffic.time, "monotonic", side_effect=[100, 100, 102, 102]),
            patch.object(traffic, "_mac_process", return_value=(
                "Example, Inc", "/Applications/Example.app/Contents/MacOS/Example", "123:time",
            )),
        ):
            collector = traffic._MacTrafficCollector()
            self.assertEqual(collector.sample().status, "warming_up")
            reading = collector.sample()
        self.assertEqual(reading.status, "ready")
        row, = reading.processes
        self.assertEqual(row.pid, 123)
        self.assertEqual((row.upload_bps, row.download_bps), (25, 15))
        detail, = row.details
        self.assertEqual(detail.kind, "connection")
        self.assertEqual((detail.upload_bps, detail.download_bps), (10, 1))

    def test_pid_reuse_discards_old_totals(self):
        samples = [self.snapshot(100, 200, 10, 20), self.snapshot(300, 500, 50, 75)]
        identities = [("old", "/old", "123:old"), ("new", "/new", "123:new")]
        with (
            patch.object(traffic.subprocess, "run", side_effect=samples),
            patch.object(traffic, "_mac_process", side_effect=identities),
        ):
            collector = traffic._MacTrafficCollector()
            collector.sample()
            self.assertEqual(collector.sample().processes, ())

    def test_missing_counter_schema_is_not_an_empty_result(self):
        with self.assertRaises(ValueError):
            traffic.parse_nettop_sample("raw human-readable output")


class WindowsTrafficTests(unittest.TestCase):
    def test_network_event_direction_and_endpoints(self):
        src = ipaddress.ip_address("2001:db8::1").packed
        dst = ipaddress.ip_address("2001:db8::2").packed
        outbound = struct.pack("<II", 123, 50) + dst + src + struct.pack("!HH", 443, 61000)
        inbound = struct.pack("<II", 123, 26) + src + dst + struct.pack("!HH", 61000, 443)
        send = windows_traffic.decode_network_event(windows_traffic.TCP_GUID, 2, 26, outbound)
        receive = windows_traffic.decode_network_event(windows_traffic.TCP_GUID, 2, 27, inbound)
        self.assertEqual((send.pid, send.size, send.received), (123, 50, False))
        self.assertEqual((receive.size, receive.received), (26, True))
        self.assertEqual(send.flow, receive.flow)
        self.assertEqual(windows_traffic._flow_label(receive.flow), "TCP [2001:db8::1]:61000 ↔ [2001:db8::2]:443")
        self.assertIsNone(windows_traffic.decode_network_event(
            windows_traffic.TCP_GUID, 2, 30, outbound,
        ))

    def test_retains_measured_flows_during_idle_window_and_avoids_pid_reuse(self):
        pid = 123
        new_process = windows_traffic._ProcessIdentity("new.exe", "C:/new.exe", 200, 300)
        flow = ("UDP", (bytes([127, 0, 0, 1]), 80), (bytes([127, 0, 0, 2]), 1040))
        event = windows_traffic._NetworkEvent(pid, True, 80, flow)
        pending = collections.deque([(event, 175), (event, 250)])
        with (
            patch.object(windows_traffic, "_EtwSession"),
            patch.object(windows_traffic, "resolve_windows_process", return_value=new_process),
        ):
            collector = windows_traffic.WindowsTrafficCollector()
            unresolved, resolved = collector._collect_rows(pending, 1, 2)
            self.assertEqual(unresolved.name, "")
            self.assertEqual(resolved.name, "new.exe")
            self.assertEqual(resolved.details[0].download_bps, 40)
            idle = collector._collect_rows(collections.deque(), 4, 3)
            self.assertEqual(idle[1].details[0].download_bps, 0)
            self.assertEqual(collector._collect_rows(collections.deque(), 6, 2), ())


if __name__ == "__main__":
    unittest.main()
