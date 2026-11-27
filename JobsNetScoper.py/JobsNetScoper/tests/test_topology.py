"""Meaningful scope/evidence regression tests; no real network I/O."""

import copy
import unittest

from netscope.topology import build_report, choose_interface, demo_report, make_scope


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.nic = {"name": "Wi-Fi", "ipv4": "10.16.8.22", "prefixlen": 16,
                    "gateway": "10.16.0.1", "mac": "02:00:00:00:00:22", "is_up": True, "metric": 10}

    def test_auto_large_subnet_narrows_and_discloses_coverage(self):
        scope, targets, warnings = make_scope(self.nic, None)
        self.assertEqual(scope["cidr"], "10.16.8.0/24")
        self.assertEqual(len(targets), 253)
        self.assertNotIn(self.nic["ipv4"], targets)
        self.assertEqual(scope["omitted_hosts"], 65280)
        self.assertTrue(scope["partial"])
        self.assertTrue(warnings)

    def test_explicit_oversize_rejected_instead_of_silent_truncation(self):
        with self.assertRaisesRegex(ValueError, "超过"):
            make_scope(self.nic, "10.16.0.0/16")

    def test_remote_or_unaligned_subnet_rejected(self):
        for cidr in ("10.17.0.0/24", "10.16.8.1/24", "::/64"):
            with self.subTest(cidr=cidr), self.assertRaises(ValueError):
                make_scope(self.nic, cidr)

    def test_small_host_limit_narrows_without_huge_iteration(self):
        scope, targets, _ = make_scope(self.nic, None, 1)
        self.assertEqual(scope["cidr"], "10.16.8.20/30")
        self.assertEqual(targets, ["10.16.8.21"])

    def test_rfc3021_small_subnets(self):
        for prefix, count in ((31, 1), (32, 0)):
            nic = {**self.nic, "prefixlen": prefix}
            _, targets, _ = make_scope(nic, None)
            self.assertEqual(len(targets), count)

    def test_passive_scope_keeps_real_network_without_materializing_hosts(self):
        scope, targets, _ = make_scope({**self.nic, "prefixlen": 8}, None, active=False)
        self.assertEqual(scope["cidr"], "10.0.0.0/8")
        self.assertEqual(targets, [])

    def test_ambiguous_alias_requires_exact_ip(self):
        other = {**self.nic, "ipv4": "10.16.8.23"}
        snapshot = {"interfaces": [self.nic, other]}
        with self.assertRaisesRegex(ValueError, "多个 IPv4"):
            choose_interface(snapshot, "Wi-Fi")
        self.assertEqual(choose_interface(snapshot, "10.16.8.23"), other)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.nic = {"name": "Wi-Fi", "ipv4": "192.168.3.20", "prefixlen": 24,
                    "gateway": "192.168.3.1", "mac": "02:00:00:00:00:20", "is_up": True}
        self.snapshot = {"interfaces": [self.nic], "routes": [], "neighbors": []}
        self.scope, _, _ = make_scope(self.nic, None)

    def report(self, **kwargs):
        return build_report(self.snapshot, self.nic, self.scope, mode="scan", **kwargs)

    def host(self, report, ip):
        return next(d for d in report["devices"] if d["ip"] == ip)

    def test_cached_reachable_is_still_cache_not_current_online(self):
        report = self.report(neighbors=[{"ip": "192.168.3.9", "mac": "02:00:00:00:00:09",
                                        "state": "Reachable", "interface": "Wi-Fi"}])
        self.assertEqual(self.host(report, "192.168.3.9")["status"], "cached")
        self.assertEqual(report["summary"]["fresh_remote_devices"], 0)

    def test_local_os_version_only_comes_from_the_live_snapshot(self):
        self.snapshot["os_version"] = "macOS 27.2.1"
        captured = {"devices": [{"ip": "192.168.3.9", "status": "observed",
                                 "os_version": "a remote hint"}]}
        report = self.report(capture=captured)
        local = self.host(report, self.nic["ipv4"])
        self.assertEqual((local["os_version"], local["os_version_source"]), ("macOS 27.2.1", "local-system"))
        node = next(node for node in report["nodes"] if node["id"] == local["id"])
        self.assertEqual(node["os_version"], local["os_version"])
        self.assertNotIn("os_version", self.host(report, "192.168.3.9"))
        offline = build_report(self.snapshot, self.nic, self.scope, mode="pcap", capture=captured)
        self.assertNotIn("os_version", self.host(offline, self.nic["ipv4"]))

    def test_other_interface_and_out_of_scope_neighbors_excluded(self):
        records = [{"ip": "192.168.3.9", "mac": "02:00:00:00:00:09", "interface": "VPN"},
                   {"ip": "10.0.0.5", "mac": "02:00:00:00:00:05", "interface": "Wi-Fi"}]
        report = self.report(neighbors=records)
        self.assertEqual(len(report["devices"]), 2)

    def test_physical_switch_not_fabricated(self):
        report = self.report()
        self.assertTrue(any(n["kind"] == "segment" for n in report["nodes"]))
        self.assertFalse(any(n["kind"] == "switch" for n in report["nodes"]))
        membership = [e for e in report["edges"] if e["kind"] == "subnet-membership"]
        self.assertEqual({e["confidence"] for e in membership}, {"configured", "inferred"})

    def test_mac_conflicts_stay_unknown_despite_cache(self):
        report = self.report(neighbors=[{"ip": "192.168.3.9", "mac": "02:00:00:00:00:09",
                                        "interface": "Wi-Fi"}],
                             capture={"devices": [{"ip": "192.168.3.9", "mac": None,
                                                   "mac_conflicts": ["02:00:00:00:00:09", "02:00:00:00:00:99"],
                                                   "status": "observed"}]})
        self.assertIsNone(self.host(report, "192.168.3.9")["mac"])

    def test_spoofed_sender_does_not_replace_local_config_mac(self):
        report = self.report(capture={"devices": [{"ip": self.nic["ipv4"], "mac": "02:00:00:00:00:99", "status": "observed"}]})
        self.assertEqual(self.host(report, self.nic["ipv4"])["mac"], self.nic["mac"])
        self.assertTrue(any("多个 MAC" in w for w in report["warnings"]))

    def test_last_seen_does_not_go_backwards(self):
        report = self.report(capture={"devices": [{"ip": "192.168.3.9", "status": "observed", "last_seen": "2026-11-20T02:00:00+00:00"}]},
                             probes={"hosts": [{"ip": "192.168.3.9", "status": "responded", "last_seen": "2026-11-20T01:00:00+00:00"}]})
        self.assertEqual(self.host(report, "192.168.3.9")["last_seen"], "2026-11-20T02:00:00+00:00")

    def test_lldp_withdrawal_not_drawn_and_old_timestamp_preserved(self):
        report = self.report(capture={"advertisements": [
            {"ttl": 0, "system_name": "withdrawn"},
            {"ttl": 120, "system_name": "historical", "last_seen": "2020-01-01T00:00:00+00:00"}]})
        nodes = [n for n in report["nodes"] if n["kind"] == "neighbor"]
        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0]["evidence"][0]["timestamp"], "2020-01-01T00:00:00+00:00")

    def test_partial_cancel_marked_and_external_flows_not_on_lan(self):
        report = self.report(probes={"cancelled": True, "completed": 3},
                             capture={"flows": [{"source": self.nic["ipv4"], "target": "203.0.113.4", "protocol": "TCP"}]})
        self.assertTrue(report["scope"]["partial"])
        self.assertEqual(report["scope"]["probed_hosts"], 3)
        self.assertFalse(any(n.get("ip") == "203.0.113.4" for n in report["nodes"]))

    def test_report_does_not_mutate_snapshot_and_demo_marked(self):
        original = copy.deepcopy(self.snapshot)
        self.report()
        self.assertEqual(self.snapshot, original)
        report = demo_report()
        self.assertEqual(report["mode"], "demo")
        self.assertTrue(any("虚构" in w for w in report["warnings"]))


if __name__ == "__main__":
    unittest.main()
