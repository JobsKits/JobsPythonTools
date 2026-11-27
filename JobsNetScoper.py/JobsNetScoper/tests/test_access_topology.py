"""Manual access choices remain independent of discovery and safe across reports."""

import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from netscope.gui.access_topology import AccessTopology
from netscope.gui.preferences import Preferences


def device(node_id, mac=None, kind="device"):
    return {"id": node_id, "mac": mac, "kind": kind, "status": "configured" if kind == "gateway" else "observed"}


def report(*devices, mode="scan", cidr="192.168.1.0/24", historical=False):
    return {"mode": mode, "scope": {"cidr": cidr}, "historical": historical,
            "devices": list(devices), "edges": [{"kind": "default-route", "source": "host", "target": "gateway"}]}


class AccessTopologyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "preferences.json"
        self.preferences = Preferences(self.path)
        self.topology = AccessTopology(self.preferences)
        self.gateway = device("gateway", "02:00:00:00:00:01", "gateway")
        self.ap = device("time-capsule", "02:00:00:00:00:02")
        self.endpoint = device("host", "02:00:00:00:00:03", "local")
        self.report = report(self.gateway, self.ap, self.endpoint)
        self.topology.start_report(self.report)

    @staticmethod
    def pairs(topology, source_report):
        return [(edge["source"], edge["target"]) for edge in topology.relations(source_report)]

    def test_no_access_point_or_association_is_inferred_from_a_route(self):
        self.assertEqual([], self.topology.access_points(self.report))
        self.assertEqual([], self.topology.relations(self.report))
        self.topology.set_access_point(self.report, "gateway")
        self.assertEqual(["gateway"], [point["id"] for point in self.topology.access_points(self.report)])
        self.assertEqual([], self.topology.relations(self.report))

    def test_durable_relations_follow_macs_across_address_changes_and_reopen(self):
        before = copy.deepcopy(self.report)
        self.topology.set_access_point(self.report, "time-capsule")
        self.topology.assign(self.report, "host", "time-capsule")
        result = self.topology.relations(self.report)
        self.assertEqual(("time-capsule", "host", "manual", "manual"),
                         (result[0]["source"], result[0]["target"], result[0]["confidence"], result[0]["source_type"]))
        self.assertEqual(before, self.report)

        reopened = AccessTopology(Preferences(self.path))
        changed = report(device("capsule-new-address", self.ap["mac"]),
                         device("host-new-address", self.endpoint["mac"]))
        self.assertEqual([("capsule-new-address", "host-new-address")], self.pairs(reopened, changed))
        self.assertEqual([], self.pairs(reopened, {**changed, "scope": {"cidr": "192.168.2.0/24"}}))
        self.assertEqual([], self.pairs(reopened, {**changed, "historical": True}))
        self.assertEqual([], self.pairs(reopened, {**changed, "mode": "pcap"}))

    def test_ip_only_and_placeholder_choices_expire_at_next_report(self):
        uncertain = device("host", "02:00:00:00:00:00")
        live = report(self.ap, uncertain)
        self.topology.set_access_point(live, "time-capsule")
        self.topology.assign(live, "host", "time-capsule")
        self.assertEqual([("time-capsule", "host")], self.pairs(self.topology, live))
        self.assertEqual([], self.pairs(AccessTopology(Preferences(self.path)), live))
        reused = report(self.ap, device("host", "02:00:00:00:00:77"))
        self.topology.start_report(reused)
        self.assertEqual([], self.pairs(self.topology, reused))

    def test_demo_access_edits_are_isolated_and_real_session_is_restored(self):
        live = report(device("gateway", kind="gateway"), self.endpoint)
        self.topology.set_access_point(live, "gateway")
        self.topology.assign(live, "host", "gateway")
        demo = {**live, "mode": "demo"}
        self.topology.start_report(demo)
        self.assertEqual([], self.pairs(self.topology, demo))
        demo_point = self.topology.add_access_point(demo, "演示 AP")
        self.topology.assign(demo, "host", demo_point)
        self.assertEqual([(demo_point, "host")], self.pairs(self.topology, demo))
        self.assertEqual([("gateway", "host")], self.pairs(self.topology, live))
        self.assertFalse(self.path.exists())

    def test_manual_labels_uplinks_cycles_and_reversible_assignments(self):
        modem = self.topology.add_access_point(self.report, "\n光猫\x1b ")
        self.topology.set_access_point(self.report, "time-capsule")
        self.topology.assign(self.report, "time-capsule", modem)
        self.topology.assign(self.report, "host", "time-capsule")
        self.assertEqual(["time-capsule", modem],
                         [point["id"] for point in self.topology.access_points(self.report)])
        self.assertEqual("光猫", self.topology.access_points(self.report)[1]["display_name"])
        self.assertEqual([(modem, "time-capsule"), ("time-capsule", "host")],
                         self.pairs(self.topology, self.report))
        with self.assertRaises(ValueError):
            self.topology.assign(self.report, modem, "time-capsule")
        self.topology.remove_access_point(self.report, modem)
        self.assertEqual([("time-capsule", "host")], self.pairs(self.topology, self.report))
        self.topology.assign(self.report, "host", None)
        self.assertEqual([], self.pairs(self.topology, self.report))
        self.assertNotIn("光猫", self.path.read_text())

    def test_reassign_and_remove_durable_access_point(self):
        self.topology.set_access_point(self.report, "gateway")
        self.topology.set_access_point(self.report, "time-capsule")
        self.topology.assign(self.report, "host", "gateway")
        self.topology.assign(self.report, "host", "time-capsule")
        self.assertEqual([("time-capsule", "host")], self.pairs(self.topology, self.report))
        self.topology.set_access_point(self.report, "time-capsule", False)
        reopened = AccessTopology(Preferences(self.path))
        self.assertEqual([], self.pairs(reopened, self.report))
        self.assertEqual(["gateway"], [point["id"] for point in reopened.access_points(self.report)])

    def test_ambiguous_macs_and_nondevice_nodes_cannot_be_durable(self):
        later = report(self.ap, self.endpoint, device("duplicate", self.ap["mac"]),
                       device("segment", kind="segment"), device("neighbor", kind="neighbor"))
        self.assertEqual(["time-capsule", "host", "duplicate"],
                         [candidate["id"] for candidate in self.topology.candidates(later)])
        with self.assertRaises(ValueError):
            self.topology.set_access_point(later, "segment")
        self.topology.set_access_point(later, "time-capsule")
        self.topology.assign(later, "host", "time-capsule")
        self.assertFalse(self.path.exists())
        self.assertEqual([("time-capsule", "host")], self.pairs(self.topology, later))

    def test_save_failure_does_not_commit_a_durable_role(self):
        with patch.object(self.preferences, "flush", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.topology.set_access_point(self.report, "gateway")
        self.assertEqual([], self.topology.access_points(self.report))
        self.preferences.flush()
        self.assertEqual([], AccessTopology(Preferences(self.path)).access_points(self.report))


if __name__ == "__main__":
    unittest.main()
