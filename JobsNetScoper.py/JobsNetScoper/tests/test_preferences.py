"""Persistent GUI state and device annotations preserve network evidence."""

import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from netscope.gui.preferences import (
    MAX_CONFIG_BYTES, Preferences, address_name_key, annotate_report, annotation_key,
    persistent_overrides, session_annotation_key, set_address_name,
)


class PreferencesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.path = self.directory / "中文配置" / "config.json"

    def test_theme_and_layout_survive_atomic_save_and_reload(self):
        preferences = Preferences(self.path)
        self.assertEqual("system", preferences.get("theme"))
        preferences.set("theme", "dark")
        preferences.set("splitter_sizes", [900, 240])
        self.assertFalse(self.path.exists())
        preferences.flush()
        reopened = Preferences(self.path)
        self.assertEqual("dark", reopened.get("theme"))
        self.assertEqual([900, 240], reopened.get("splitter_sizes"))
        self.assertEqual([], reopened.warnings)
        self.assertEqual([self.path], list(self.path.parent.iterdir()))

    def test_get_and_set_do_not_share_mutable_state_with_caller(self):
        preferences = Preferences(self.path)
        sizes = [900, 240]
        preferences.set("layout", sizes)
        sizes[0] = 1
        got = preferences.get("layout")
        got.append(500)
        self.assertEqual([900, 240], preferences.get("layout"))

    def test_malformed_or_oversized_file_uses_defaults_without_destroying_input(self):
        self.path.parent.mkdir()
        for value in (b"{broken", b"[]", b'{"value": NaN}', b" " * (MAX_CONFIG_BYTES + 1)):
            with self.subTest(length=len(value)):
                self.path.write_bytes(value)
                preferences = Preferences(self.path)
                self.assertEqual("system", preferences.get("theme"))
                self.assertTrue(preferences.warnings)
                self.assertEqual(value, self.path.read_bytes())

    def test_failed_replace_preserves_previous_config_and_cleans_temporary_file(self):
        preferences = Preferences(self.path)
        preferences.flush()
        original = self.path.read_bytes()
        preferences.set("theme", "dark")
        with patch("netscope.gui.preferences.os.replace", side_effect=OSError("read only")):
            with self.assertRaises(OSError):
                preferences.flush()
        self.assertEqual(original, self.path.read_bytes())
        self.assertEqual([self.path], list(self.path.parent.iterdir()))

    def test_rejects_invalid_or_unbounded_preferences_before_mutation(self):
        preferences = Preferences(self.path)
        for key, value in (("theme", "sepia"), ("bad", float("nan")),
                           ("too_large", "x" * MAX_CONFIG_BYTES), ("", 1)):
            with self.subTest(key=key), self.assertRaises((ValueError, TypeError)):
                preferences.set(key, value)
        self.assertEqual("system", preferences.get("theme"))
        self.assertIsNone(preferences.get("bad"))

    def test_only_stable_annotations_persist_but_session_annotations_stay_in_memory(self):
        key = "mac:02:00:00:00:00:09|network:192.168.1.0/24"
        session = "session:host:192.168.1.9"
        preferences = Preferences(self.path)
        preferences.set("overrides", {
            key: {"display_name": "客厅设备", "device_type": "phone"},
            session: {"display_name": "临时手机", "device_type": "phone"},
        })
        preferences.flush()
        self.assertIn(session, preferences.get("overrides"))
        reopened = Preferences(self.path)
        self.assertEqual({key}, set(reopened.get("overrides")))
        self.assertNotIn(session, self.path.read_text(encoding="utf-8"))

    def test_default_path_uses_runtime_user_home(self):
        with patch("netscope.gui.preferences.Path.home", return_value=self.directory):
            self.assertEqual(self.directory / "JobsNetScoper" / "config.json", Preferences().path)


class DeviceAnnotationTests(unittest.TestCase):
    def setUp(self):
        self.scope = {"cidr": "192.168.1.0/24", "original_cidr": "192.168.0.0/16",
                      "interface": "Wi-Fi 中文", "gateway": "192.168.1.1"}
        self.device = {"id": "host:192.168.1.9", "ip": "192.168.1.9", "kind": "device",
                       "mac": "02-AA-BB-CC-DD-09", "hostname": "unit-9", "status": "cached",
                       "evidence": [{"source": "neighbor-cache", "detail": "fixture", "confidence": "cached"}]}
        self.report = {"mode": "observe", "scope": self.scope, "devices": [self.device],
                       "nodes": [copy.deepcopy(self.device)]}

    def snapshot(self, *devices, **changes):
        return {**self.report, **changes, "devices": list(devices),
                "nodes": copy.deepcopy(list(devices))}

    def test_identity_uses_real_network_and_mac_not_dynamic_ip(self):
        expected = "mac:02:aa:bb:cc:dd:09|network:192.168.0.0/16"
        self.assertEqual(expected, annotation_key(self.device, self.scope))
        self.assertEqual(expected, annotation_key({**self.device, "ip": "192.168.2.66"}, self.scope))
        changed_scope = {"cidr": "10.0.0.0/24"}
        self.assertNotEqual(expected, annotation_key(self.device, changed_scope))

    def test_uncertain_mac_never_generates_persistent_identity(self):
        for fields in ({"mac": None}, {"mac": "ff:ff:ff:ff:ff:ff"}, {"mac": "00:00:00:00:00:00"},
                       {"mac_conflicts": ["02:00:00:00:00:99"]}, {"kind": "segment"}):
            with self.subTest(fields=fields):
                self.assertIsNone(annotation_key({**self.device, **fields}, self.scope))
        self.assertEqual("session:host:192.168.1.9", session_annotation_key(self.device))

    def test_manual_name_and_type_are_synced_without_mutating_original_evidence(self):
        original = copy.deepcopy(self.report)
        key = annotation_key(self.device, self.scope)
        annotated = annotate_report(self.report, {key: {"display_name": "我的手机", "device_type": "phone"}})
        self.assertEqual(original, self.report)
        for record in (annotated["devices"][0], annotated["nodes"][0]):
            self.assertEqual("我的手机", record["display_name"])
            self.assertEqual("phone", record["display_type"])
            self.assertEqual("manual", record["type_source"])
            self.assertEqual("unit-9", record["hostname"])
            self.assertEqual(self.device["evidence"], record["evidence"])

    def test_name_only_annotation_survives_reopen_or_export(self):
        key = annotation_key(self.device, self.scope)
        once = annotate_report(self.report, {key: {"display_name": "房间设备"}})
        twice = annotate_report(once)
        self.assertEqual("房间设备", twice["devices"][0]["display_name"])
        self.assertEqual("unknown", twice["devices"][0]["display_type"])
        self.assertEqual("manual", twice["devices"][0]["name_source"])

    def test_manual_icon_in_saved_demo_survives_without_local_overrides(self):
        self.report["mode"] = "demo"
        self.device["demo_type"] = "phone"
        self.report["nodes"][0]["demo_type"] = "phone"
        key = annotation_key(self.device, self.scope)
        once = annotate_report(self.report, {key: {"device_type": "tablet", "display_name": "手动平板"}})
        reopened = annotate_report(once)
        self.assertEqual("tablet", reopened["devices"][0]["display_type"])
        self.assertEqual("tablet", reopened["nodes"][0]["display_type"])
        self.assertEqual("manual", reopened["devices"][0]["type_source"])
        self.assertEqual("手动平板", reopened["devices"][0]["display_name"])

    def test_session_annotation_has_precedence_without_becoming_persistent(self):
        overrides = {annotation_key(self.device, self.scope): {"device_type": "desktop"},
                     session_annotation_key(self.device): {"device_type": "tablet"}}
        result = annotate_report(self.report, overrides)
        self.assertEqual("tablet", result["devices"][0]["display_type"])
        self.assertEqual(1, len(persistent_overrides(overrides)))

    def test_address_name_persists_across_restarts_and_narrower_scans(self):
        address_only = {**self.device, "mac": None}
        initial = self.snapshot(address_only)
        overrides = {session_annotation_key(address_only): {"device_type": "phone", "os_version": "Fixture OS"}}
        set_address_name(overrides, address_only, initial, "客厅设备")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "macless-annotations.json"
            preferences = Preferences(path)
            preferences.set("overrides", overrides)
            preferences.flush()
            saved = Preferences(path).get("overrides")
        self.assertEqual({address_name_key(address_only, initial)}, set(saved))
        narrowed = self.snapshot({**address_only, "hostname": "UNIT-9."}, mode="scan",
                                 scope={**self.scope, "cidr": "192.168.1.0/25"})
        result = annotate_report(narrowed, saved)
        for record in result["devices"] + result["nodes"]:
            self.assertEqual("客厅设备", record["display_name"])
            self.assertEqual("manual", record["name_source"])
            self.assertNotEqual("phone", record["display_type"])
            self.assertNotIn("os_version", record)

    def test_address_name_stays_with_the_live_scope_and_compatible_hostname(self):
        address_only = {**self.device, "mac": None}
        overrides = {}
        initial = self.snapshot(address_only)
        set_address_name(overrides, address_only, initial, "客厅设备")
        unrelated = (
            self.snapshot(address_only, scope={**self.scope, "interface": "ethernet"}),
            self.snapshot(address_only, scope={**self.scope, "gateway": "192.168.1.254"}),
            self.snapshot(address_only, scope={**self.scope, "original_cidr": "192.168.1.0/24"}),
            self.snapshot({**address_only, "hostname": "replacement-device"}),
            self.snapshot({**address_only, "mac_conflicts": ["02:00:00:00:00:09"]}),
            self.snapshot(address_only, mode="demo"),
            self.snapshot(address_only, mode="pcap"),
            self.snapshot(address_only, historical=True),
        )
        for report in unrelated:
            with self.subTest(report=report):
                self.assertNotEqual("客厅设备", annotate_report(report, overrides)["devices"][0]["display_name"])

    def test_mac_backed_alias_recovers_only_when_evidence_matches(self):
        key = annotation_key(self.device, self.scope)
        overrides = {key: {"display_name": "已确认设备", "device_type": "phone"}}
        set_address_name(overrides, self.device, self.report, "已确认设备")
        no_mac = {**self.device, "mac": None}
        recovered = annotate_report(self.snapshot(no_mac), overrides)["devices"][0]
        self.assertEqual("已确认设备", recovered["display_name"])
        self.assertNotEqual("phone", recovered["display_type"])
        replacement = {**self.device, "mac": "02:00:00:00:00:99"}
        self.assertNotEqual("已确认设备", annotate_report(self.snapshot(replacement), overrides)["devices"][0]["display_name"])
        moved = {**self.device, "id": "host:192.168.1.66", "ip": "192.168.1.66"}
        old_node, new_node = annotate_report(self.snapshot(no_mac, moved), overrides)["devices"]
        self.assertNotEqual("已确认设备", old_node["display_name"])
        self.assertEqual("已确认设备", new_node["display_name"])

    def test_rename_and_clear_a_mac_backed_alias_while_mac_is_missing(self):
        key = annotation_key(self.device, self.scope)
        overrides = {key: {"display_name": "原名称", "device_type": "phone", "os_version": "Fixture OS"}}
        set_address_name(overrides, self.device, self.report, "原名称")
        no_mac = {**self.device, "mac": None}
        partial = self.snapshot(no_mac)
        visible = annotate_report(partial, overrides)["devices"][0]
        self.assertEqual("原名称", visible["display_name"])
        set_address_name(overrides, visible, partial, "更新名称")
        self.assertEqual("更新名称", annotate_report(partial, overrides)["devices"][0]["display_name"])
        self.assertEqual("更新名称", annotate_report(self.report, overrides)["devices"][0]["display_name"])
        visible = annotate_report(partial, overrides)["devices"][0]
        set_address_name(overrides, visible, partial, "")
        self.assertNotIn(address_name_key(no_mac, partial), overrides)
        self.assertEqual({"device_type": "phone", "os_version": "Fixture OS"}, overrides[key])
        self.assertNotEqual("更新名称", annotate_report(self.report, overrides)["devices"][0]["display_name"])

    def test_reset_of_old_address_preserves_name_of_device_that_moved(self):
        key = annotation_key(self.device, self.scope)
        overrides = {key: {"display_name": "设备独有名称"}}
        set_address_name(overrides, self.device, self.report, "设备独有名称")
        moved = {**self.device, "id": "host:192.168.1.66", "ip": "192.168.1.66"}
        missing_mac = {**self.device, "mac": None}
        snapshot = self.snapshot(missing_mac, moved)
        old_node = annotate_report(snapshot, overrides)["devices"][0]
        self.assertNotEqual("设备独有名称", old_node["display_name"])
        set_address_name(overrides, old_node, snapshot, "")
        self.assertEqual("设备独有名称", annotate_report(snapshot, overrides)["devices"][1]["display_name"])

    def test_remote_ports_do_not_claim_type_and_hostname_clue_remains_inferred(self):
        self.device["open_ports"] = [443, 445]
        unknown = annotate_report(self.report)["devices"][0]
        self.assertEqual("unknown", unknown["display_type"])
        self.device["hostname"] = "Annas-iPhone"
        inferred = annotate_report(self.report)["devices"][0]
        self.assertEqual("phone", inferred["display_type"])
        self.assertEqual("inferred", inferred["type_source"])
        self.assertIn("未验证", inferred["type_reason"])

    def test_user_labels_are_bounded_and_control_characters_removed(self):
        key = annotation_key(self.device, self.scope)
        result = annotate_report(self.report, {key: {"display_name": "名称\n\x1b" + "字" * 200,
                                                     "device_type": "invalid"}})
        label = result["devices"][0]["display_name"]
        self.assertEqual(120, len(label))
        self.assertNotIn("\n", label)
        self.assertNotIn("\x1b", label)
        self.assertEqual("unknown", result["devices"][0]["display_type"])

    def test_manual_os_label_preserves_observations_and_text_provenance(self):
        key = annotation_key(self.device, self.scope)
        self.device["hostname"] = "looks-like-a-phone"
        original = copy.deepcopy(self.report)
        self.assertNotIn("os_version", annotate_report(self.report)["devices"][0])
        configured = persistent_overrides({key: {"os_version": "\nWindows 11\x1b "}})
        result = annotate_report(self.report, configured)
        self.assertEqual(original, self.report)
        for record in (result["devices"][0], result["nodes"][0]):
            self.assertEqual("Windows 11", record["os_version"])
            self.assertEqual("manual", record["os_version_source"])
            self.assertEqual(self.device["evidence"], record["evidence"])

    def test_local_os_version_is_read_from_host_report_and_keeps_source(self):
        local = {**self.device, "kind": "local", "os_version": "macOS 27.2.1",
                 "os_version_source": "local-system"}
        report = {**self.report, "devices": [local], "nodes": [copy.deepcopy(local)]}
        key = annotation_key(local, self.scope)
        result = annotate_report(report, {key: {"os_version": "Windows"}})
        self.assertEqual("macOS 27.2.1", result["nodes"][0]["os_version"])
        self.assertEqual("local-system", result["nodes"][0]["os_version_source"])


if __name__ == "__main__":
    unittest.main()
