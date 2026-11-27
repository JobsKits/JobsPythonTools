"""Capture authorization regressions: no real sockets or privileged mutations."""

import errno
import os
from pathlib import Path
import stat
import subprocess
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from netscope import capture_permissions as permissions
from netscope.passive import CapturePermissionRequired, CaptureUnavailable, _capture_error, capture


INTERFACE = {"name": "en0", "ipv4": "192.168.1.15", "prefixlen": 24}
CHARACTER = SimpleNamespace(st_mode=stat.S_IFCHR | 0o600, st_rdev=0x170000, st_uid=0)
DENIED = permissions.CaptureAccess("macos", "permission_required", "BPF 权限不足", True, "/dev/bpf0")
READY = permissions.CaptureAccess("macos", "ready", "BPF 可以打开", device="/dev/bpf0")


class CaptureAccessTests(unittest.TestCase):
    def setUp(self):
        self.platform = patch.object(permissions.sys, "platform", "darwin").start()
        self.uid = patch.object(permissions.os, "getuid", return_value=501).start()
        self.lstat = patch.object(permissions.os, "lstat", side_effect=FileNotFoundError()).start()
        self.open = patch.object(permissions.os, "open", side_effect=AssertionError("no real device opens")).start()
        self.close = patch.object(permissions.os, "close").start()
        self.fstat = patch.object(permissions.os, "fstat", return_value=CHARACTER).start()
        self.addCleanup(patch.stopall)

    def devices(self, mapping):
        def lookup(path):
            if path not in mapping:
                raise FileNotFoundError(path)
            return mapping[path]
        self.lstat.side_effect = lookup

    def test_denied_bpf_is_actionable_before_loading_scapy(self):
        self.devices({"/dev/bpf0": CHARACTER})
        self.open.side_effect = PermissionError(errno.EACCES, "Permission denied")
        access = permissions.check_capture_access()
        self.assertEqual("permission_required", access.status)
        self.assertEqual("/dev/bpf0", access.device)
        self.assertTrue(access.can_repair)
        self.assertEqual("macos", access.as_dict()["platform"])
        with patch("netscope.passive._load_scapy") as load, self.assertRaises(CapturePermissionRequired) as caught:
            capture(INTERFACE)
        load.assert_not_called()
        self.assertEqual("capture_permission_required", caught.exception.code)
        self.assertEqual(access, caught.exception.access)
        self.close.assert_not_called()

    def test_ready_opens_and_immediately_closes_without_interface_or_read(self):
        self.devices({"/dev/bpf0": CHARACTER})
        self.open.side_effect = None
        self.open.return_value = 17
        with patch.object(permissions.os, "read", side_effect=AssertionError("must not read packets")):
            access = permissions.check_capture_access()
        self.assertEqual("ready", access.status)
        self.close.assert_called_once_with(17)
        self.assertFalse(access.can_repair)
        flags = self.open.call_args.args[1]
        self.assertEqual(os.O_RDWR, flags & os.O_RDWR)
        self.assertTrue(flags & os.O_NOFOLLOW)

    def test_busy_handle_skips_to_next_real_device(self):
        self.devices({"/dev/bpf0": CHARACTER, "/dev/bpf1": CHARACTER})
        self.open.side_effect = [OSError(errno.EBUSY, "busy"), 18]
        access = permissions.check_capture_access()
        self.assertEqual("ready", access.status)
        self.assertEqual("/dev/bpf1", access.device)
        self.close.assert_called_once_with(18)

    def test_first_permission_denied_stops_like_scapy_even_with_later_device(self):
        self.devices({"/dev/bpf0": CHARACTER, "/dev/bpf1": CHARACTER})
        self.open.side_effect = [PermissionError(errno.EACCES, "denied"), 18]
        self.assertEqual("permission_required", permissions.check_capture_access().status)
        self.open.assert_called_once()

    def test_busy_devices_are_not_misdiagnosed_as_permissions(self):
        self.devices({"/dev/bpf0": CHARACTER})
        self.open.side_effect = OSError(errno.EBUSY, "busy")
        access = permissions.check_capture_access()
        self.assertEqual("unavailable", access.status)
        self.assertFalse(access.can_repair)
        self.assertIn("占用", access.detail)

    def test_missing_devices_and_fake_paths_are_never_opened(self):
        for mode in (stat.S_IFLNK, stat.S_IFREG, stat.S_IFDIR):
            with self.subTest(mode=mode):
                self.devices({"/dev/bpf0": SimpleNamespace(st_mode=mode | 0o600)})
                self.assertEqual("unavailable", permissions.check_capture_access().status)
        self.devices({})
        self.assertEqual("unavailable", permissions.check_capture_access().status)
        self.open.assert_not_called()

    def test_changed_device_is_closed_and_rejected(self):
        self.devices({"/dev/bpf0": CHARACTER})
        self.open.side_effect = None
        self.open.return_value = 17
        self.fstat.return_value = SimpleNamespace(st_mode=stat.S_IFCHR | 0o600, st_rdev=0x180000)
        self.assertEqual("unavailable", permissions.check_capture_access().status)
        self.close.assert_called_once_with(17)

    def test_other_platforms_are_unknown_and_do_not_probe_mac_devices(self):
        for platform_name, expected in (("win32", "windows"), ("linux", "linux"), ("freebsd14", "freebsd14")):
            with self.subTest(platform=platform_name), patch.object(permissions.sys, "platform", platform_name):
                access = permissions.check_capture_access()
                self.assertEqual("unknown", access.status)
                self.assertEqual(expected, access.platform)
                self.assertFalse(access.can_repair)
        self.lstat.assert_not_called()
        self.open.assert_not_called()

    def test_precancelled_and_offline_paths_do_not_require_device_access(self):
        event = threading.Event()
        event.set()
        with patch("netscope.passive.check_capture_access", side_effect=AssertionError("unexpected live check")):
            self.assertTrue(capture(INTERFACE, stop_event=event)["cancelled"])
            with patch("netscope.passive._load_scapy", return_value=Mock()):
                with self.assertRaisesRegex(CaptureUnavailable, "找不到抓包文件"):
                    capture(INTERFACE, pcap_path=Path("/not-a-real-file-JobsNetScoper.pcap"))


class CaptureErrorTests(unittest.TestCase):
    def test_exact_user_scapy_error_is_machine_readable_permission_failure(self):
        class Scapy_Exception(Exception):
            pass
        message = ("Permission denied: could not open /dev/bpf0. "
                   "Make sure to be running Scapy as root ! (sudo)")
        failure = Scapy_Exception(message)
        with patch.object(permissions.sys, "platform", "darwin"), patch.object(permissions.os, "getuid", return_value=501):
            error = _capture_error(failure)
        self.assertIsInstance(error, CapturePermissionRequired)
        self.assertEqual("/dev/bpf0", error.access.device)
        self.assertEqual("macos", error.access.platform)
        self.assertTrue(error.access.can_repair)
        self.assertIn("Scapy_Exception", str(error))
        self.assertIn(message, str(error))
        self.assertIn("普通扫描和离线抓包导入仍可使用", str(error))

    def test_native_permission_exception_nested_in_backend_error_is_recognized(self):
        inner = PermissionError(errno.EPERM, "Operation not permitted")
        outer = RuntimeError("capture startup failed")
        outer.__cause__ = inner
        with patch.object(permissions.sys, "platform", "linux"):
            error = _capture_error(outer)
        self.assertIsInstance(error, CapturePermissionRequired)
        self.assertEqual("linux", error.access.platform)
        self.assertFalse(error.access.can_repair)

    def test_windows_permission_failure_has_windows_guidance(self):
        error = OSError("capture denied")
        error.winerror = 5
        with patch.object(permissions.sys, "platform", "win32"):
            access = permissions.permission_error_access(error)
        self.assertEqual("windows", access.platform)
        self.assertIn("Npcap", access.detail)
        self.assertFalse(access.can_repair)

    def test_no_permission_guess_for_api_missing_driver_or_busy_errors(self):
        for error in (ValueError("'timeout' isn't supported with AsyncSniffer"),
                      RuntimeError("Npcap driver is not installed"),
                      RuntimeError("No /dev/bpf handle is available !"),
                      RuntimeError("Permission denied writing report.json"),
                      OSError(errno.ENODEV, "interface missing")):
            with self.subTest(error=error):
                self.assertIsNone(permissions.permission_error_access(error))
                self.assertNotIsInstance(_capture_error(error), CapturePermissionRequired)

    def test_cause_cycles_are_bounded(self):
        error = RuntimeError("capture failed")
        error.__cause__ = error
        self.assertIsNone(permissions.permission_error_access(error))


class CaptureRepairTests(unittest.TestCase):
    def setUp(self):
        patch.object(permissions.sys, "platform", "darwin").start()
        patch.object(permissions.os, "getuid", return_value=501).start()
        self.check = patch.object(permissions, "check_capture_access", side_effect=[DENIED, READY]).start()
        self.run = patch.object(permissions.subprocess, "run", return_value=SimpleNamespace(
            returncode=0, stdout="JOBS_BPF_REPAIRED:2", stderr="")).start()
        self.addCleanup(patch.stopall)

    def test_explicit_repair_uses_native_authorization_fixed_system_commands_then_rechecks(self):
        result = permissions.repair_macos_bpf_access()
        self.assertEqual("repaired", result.status)
        self.assertEqual(READY, result.access)
        self.assertEqual(2, self.check.call_count)
        call = self.run.call_args
        self.assertEqual(["/usr/bin/osascript", "-"], call.args[0])
        self.assertNotIn("shell", call.kwargs)
        self.assertIn("with administrator privileges", call.kwargs["input"])
        self.assertIn("target_uid=501", call.kwargs["input"])
        self.assertNotIn("password", call.kwargs["input"])
        self.assertNotIn("python", call.kwargs["input"])
        self.assertEqual({"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}, call.kwargs["env"])
        self.assertIn("macos", result.as_dict()["access"]["platform"])

    def test_cancellation_is_distinct_and_never_retries(self):
        self.run.return_value = SimpleNamespace(returncode=1, stdout="", stderr="execution error: User canceled. (-128)")
        result = permissions.repair_macos_bpf_access()
        self.assertEqual("cancelled", result.status)
        self.run.assert_called_once()
        self.check.assert_called_once()

    def test_native_authorization_rejection_preserves_actual_reason(self):
        self.run.return_value = SimpleNamespace(returncode=1, stdout="", stderr="execution error: Authorization denied. (-60005)")
        self.check.side_effect = [DENIED, DENIED]
        result = permissions.repair_macos_bpf_access()
        self.assertEqual("failed", result.status)
        self.assertIn("Authorization denied", result.detail)
        self.assertNotIn("安装", result.detail)

    def test_successful_authorization_does_not_claim_success_when_recheck_fails(self):
        self.check.side_effect = [DENIED, DENIED]
        self.assertEqual("failed", permissions.repair_macos_bpf_access().status)

    def test_timeout_rechecks_and_does_not_claim_rollback(self):
        self.run.side_effect = subprocess.TimeoutExpired("osascript", 180)
        result = permissions.repair_macos_bpf_access()
        self.assertEqual("failed", result.status)
        self.assertEqual(READY, result.access)
        self.assertIn("超时", result.detail)
        self.assertEqual(2, self.check.call_count)

    def test_missing_system_authorizer_is_a_failure_without_installation(self):
        self.run.side_effect = FileNotFoundError("osascript unavailable")
        result = permissions.repair_macos_bpf_access()
        self.assertEqual("failed", result.status)
        self.assertIn("osascript", result.detail)
        self.run.assert_called_once()

    def test_healthy_unsupported_and_unrelated_faults_do_not_request_privileges(self):
        cases = [
            ("darwin", READY, "repaired"),
            ("linux", permissions.CaptureAccess("linux", "unknown", "not checked"), "unsupported"),
            ("darwin", permissions.CaptureAccess("macos", "unavailable", "no devices"), "failed"),
        ]
        for platform_name, access, expected in cases:
            with self.subTest(platform=platform_name, state=access.status), patch.object(permissions.sys, "platform", platform_name):
                self.check.side_effect = None
                self.check.return_value = access
                self.assertEqual(expected, permissions.repair_macos_bpf_access().status)
        self.run.assert_not_called()

    def test_privileged_shell_validates_account_and_exact_device_scope(self):
        for invalid in (0, -1, 2_147_483_648, True, "501", "501; rm -rf /", 501.0):
            with self.subTest(uid=invalid), self.assertRaises(ValueError):
                permissions._repair_shell(invalid)
        script = permissions._repair_shell(501)
        self.assertIn('device="/dev/bpf$number"', script)
        self.assertIn('test ! -c "$device" || test -L "$device"', script)
        self.assertIn('test "$owner" != 0 && test "$owner" != "$target_uid"', script)
        self.assertIn('/usr/sbin/chown -h "$target_uid" "$device"', script)
        self.assertIn('/bin/chmod u+rw "$device"', script)
        for unsafe in ("666", "777", "g+rw", "o+rw", "LaunchDaemon", "sudo", "python", "eval", "source "):
            self.assertNotIn(unsafe, script)


if __name__ == "__main__":
    unittest.main()
