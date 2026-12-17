"""Real bounded child logging and mocked probes; no dependency downloads."""
from __future__ import annotations
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
from netscope import environment

HOST = {"platform": "linux", "architecture": "x86_64", "macos": ""}
IDENTITY = {"version": [3, 13, 2], "releaselevel": "final", "implementation": "cpython",
            "architecture": "x86_64", "bits": 64, "platform": "linux", "gil_disabled": False, "debug": False}


class EnvironmentProbeTests(unittest.TestCase):
    def test_identity_rejects_wrong_version_architecture_abi_and_prerelease(self):
        self.assertTrue(environment.compatible_identity(IDENTITY, HOST)[0])
        for fields in ({"version": [3, 15, 0]}, {"version": [3, 9, 9]}, {"architecture": "arm64"},
                       {"bits": 32}, {"gil_disabled": True}, {"debug": True},
                       {"releaselevel": "candidate"}, {"implementation": "pypy"}):
            with self.subTest(fields=fields):
                ok, reason = environment.compatible_identity({**IDENTITY, **fields}, HOST)
                self.assertFalse(ok)
                self.assertTrue(reason)

    def test_architecture_aliases_match_native_host(self):
        self.assertTrue(environment.compatible_identity({**IDENTITY, "architecture": "AMD64"}, HOST)[0])
        self.assertTrue(environment.compatible_identity({**IDENTITY, "architecture": "aarch64"},
                                                        {**HOST, "architecture": "arm64"})[0])

    def test_selected_python_json_controls_identity(self):
        payload = {"identity": IDENTITY, "checks": {"venv": {"ok": True}}}
        completed = subprocess.CompletedProcess([], 0, environment.MARKER + json.dumps(payload) + "\n", "")
        with mock.patch.object(environment.subprocess, "run", return_value=completed) as run:
            result = environment.probe_identity(Path("/fixture/python3.13"), HOST)
        self.assertEqual([3, 13, 2], result["identity"]["version"])
        self.assertTrue(result["compatible"])
        self.assertEqual("/fixture/python3.13", run.call_args.args[0][0])
        self.assertIn("-I", run.call_args.args[0])

    def test_cpp_abort_preserves_successful_imports_and_qt_stderr(self):
        imports = {"checks": {"PySide6": {"ok": True, "detail": "6.10.3"}}, "versions": {"PySide6": "6.10.3"}, "ok": False}
        failed = subprocess.CompletedProcess([], -6, environment.MARKER + json.dumps(imports), "qt.qpa: Could not load platform plugin cocoa")
        pip = subprocess.CompletedProcess([], 0, "No broken requirements found.", "")
        identity = {"identity": IDENTITY, "compatible": True, "checks": {}}
        with mock.patch.object(environment.subprocess, "run", side_effect=[failed, pip]):
            result = environment.probe_environment(Path("/fixture/python"), host=HOST, identity_result=identity)
        self.assertFalse(result["ok"])
        self.assertTrue(result["checks"]["PySide6"]["ok"])
        self.assertFalse(result["checks"]["qt_application_svg"]["ok"])
        self.assertIn("cocoa", environment.probe_detail(result))

    def test_pip_check_conflict_prevents_false_health(self):
        healthy = {"checks": {"qt_application_svg": {"ok": True, "detail": "painted"}}, "ok": True}
        probe = subprocess.CompletedProcess([], 0, environment.MARKER + json.dumps(healthy), "")
        pip = subprocess.CompletedProcess([], 1, "somepackage requires missing dependency", "")
        with mock.patch.object(environment.subprocess, "run", side_effect=[probe, pip]):
            result = environment.probe_environment(Path("/fixture/python"), host=HOST,
                         identity_result={"identity": IDENTITY, "compatible": True})
        self.assertFalse(result["ok"])
        self.assertIn("missing dependency", result["checks"]["pip_check"]["detail"])

    def test_invalid_json_and_timeout_do_not_count_as_identity(self):
        for outcome in (subprocess.CompletedProcess([], 0, "not JSON", ""), subprocess.TimeoutExpired("python", 15)):
            with self.subTest(outcome=outcome), mock.patch.object(environment.subprocess, "run") as run:
                if isinstance(outcome, Exception):
                    run.side_effect = outcome
                else:
                    run.return_value = outcome
                self.assertFalse(environment.probe_identity(Path("/fixture/python"), HOST)["compatible"])

    def test_svg_probe_checks_pixels_and_scapy_does_not_enumerate_interfaces(self):
        code = environment.health_code(build=True)
        for expected in ("renderer.render(painter)", "image.pixelColor", "QtWidgets.QApplication", "scapy.packet", "scapy.utils"):
            self.assertIn(expected, code)
        self.assertNotIn("scapy.all", code)
        self.assertNotIn("scapy.sendrecv", code)


class EnvironmentAuditTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="jobs-environment-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.log = (self.root / "build.log").open("w", encoding="utf-8")
        self.addCleanup(self.log.close)

    def test_report_is_adjacent_atomic_and_later_failure_replaces_ready(self):
        with contextlib.redirect_stdout(io.StringIO()):
            environment.record_check(self.log, "imports", True, "passed")
            environment.save_report(self.log, status="ready")
            environment.record_check(self.log, "source_gui", False, "ready file absent")
        path = environment.report_path(self.log)
        self.assertEqual(self.root / "build.environment.json", path)
        data = json.loads(path.read_text())
        self.assertEqual("failed", data["status"])
        self.assertEqual([True, False], [check["ok"] for check in data["checks"]])
        self.assertEqual([], list(self.root.glob(".environment-*.tmp")))
        self.assertIsNone(environment.report_path(io.StringIO()))

    def test_failed_atomic_write_keeps_previous_report(self):
        environment.save_report(self.log, status="checking")
        path = environment.report_path(self.log)
        before = path.read_bytes()
        with mock.patch.object(environment.os, "replace", side_effect=OSError("read-only")):
            with self.assertRaises(OSError):
                environment.save_report(self.log, status="ready")
        self.assertEqual(before, path.read_bytes())
        self.assertEqual([], list(self.root.glob(".environment-*.tmp")))

    def test_real_child_output_is_teed_with_multiline_specific_errors(self):
        output = io.StringIO()
        command = [sys.executable, "-c", "import sys;print('download phase',flush=True);print('SSL certificate verify failed',file=sys.stderr,flush=True);sys.exit(7)"]
        with contextlib.redirect_stdout(output), self.assertRaises(environment.EnvironmentFailure) as caught:
            environment.run_command(command, self.log, stage="fixture pip", timeout=5)
        self.assertEqual("SSL / 证书", caught.exception.category)
        self.assertIn("download phase\n", str(caught.exception))
        self.assertIn("certificate verify failed", output.getvalue())
        self.assertIn("certificate verify failed", (self.root / "build.log").read_text())
        data = json.loads(environment.report_path(self.log).read_text())
        self.assertEqual("failed", data["commands"][0]["status"])

    def test_real_child_timeout_is_bounded_and_recorded(self):
        command = [sys.executable, "-c", "import time;print('started',flush=True);time.sleep(60)"]
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(environment.EnvironmentFailure, "timeout"):
            environment.run_command(command, self.log, stage="fixture timeout", timeout=0.25)
        data = json.loads(environment.report_path(self.log).read_text())
        self.assertEqual("failed", data["commands"][0]["status"])
        self.assertIn("started", data["commands"][0]["tail"])

    def test_proxy_secrets_are_redacted_but_newlines_survive(self):
        value = "first line\nhttps://alice:secret@proxy.example:443/failure\nlast line"
        cleaned = environment.clean_text(value)
        self.assertNotIn("secret", cleaned)
        self.assertIn("proxy.example", cleaned)
        self.assertEqual(2, cleaned.count("\n"))

    def test_uv_region_fails_closed_on_offline_or_conflicting_trace(self):
        for body, expected in [(b"loc=CN\n", "CN"), (b"loc=CN\nloc=US", "unknown"), (b"loc=CNx", "unknown"),
                               (b"loc=HK\n", "overseas"), (b"loc=TW\n", "overseas"), (b"loc=MO\n", "overseas")]:
            with self.subTest(body=body), mock.patch.dict(os.environ, {"JOBS_DOWNLOAD_REGION": ""}), \
                 mock.patch.object(environment.urllib.request, "urlopen", return_value=io.BytesIO(body)):
                self.assertEqual(expected, environment._uv_region())
        with mock.patch.dict(os.environ, {"JOBS_DOWNLOAD_REGION": ""}), \
             mock.patch.object(environment.urllib.request, "urlopen", side_effect=TimeoutError):
            self.assertEqual("unknown", environment._uv_region())

    def test_uv_official_api_retries_exact_asset_after_sustained_slow_stream(self):
        url = environment.UV_RELEASE_ROOT + "/0.13.10/uv-test.tar.gz"
        package = b"synthetic package"
        expected = hashlib.sha256(package).hexdigest()
        meta = {"tag_name": "0.13.10", "assets": [{"browser_download_url": url, "state": "uploaded",
                                                    "id": 123, "digest": "sha256:" + expected}]}
        calls = []
        def retrieve(source, timeout):
            target = source if isinstance(source, str) else source.full_url
            calls.append(target)
            return io.BytesIO(json.dumps(meta).encode() if "/tags/" in target else package)
        for region in ("US", "unknown"):
            calls.clear()
            with self.subTest(region=region), contextlib.redirect_stdout(io.StringIO()), \
                 mock.patch.dict(os.environ, {"JOBS_DOWNLOAD_REGION": region}), \
                 mock.patch.object(environment.urllib.request, "urlopen", side_effect=retrieve), \
                 mock.patch.object(environment.time, "monotonic", side_effect=[0, 21, 22, 23]):
                environment.save_report(self.log, uv_download={})
                environment._uv_verified_archive(url, self.root / "uv-test.tar.gz", "0.13.10", expected, self.log)
                self.assertEqual(3, len(calls))
                self.assertTrue(calls[-1].endswith("/releases/assets/123"))
                self.assertFalse(any(".cn/" in call for call in calls))

    def test_uv_mainland_bad_mirror_falls_back_without_replacing_official_digest(self):
        url = environment.UV_RELEASE_ROOT + "/0.13.10/uv-test.tar.gz"
        package = b"synthetic package"
        sample = io.BytesIO(b"\x1f\x8b" + bytes(65534))
        sample.status = 206
        sample.headers = {"Content-Range": "bytes 0-65535/1048576"}
        destination = self.root / "uv-test.tar.gz"
        with mock.patch.dict(os.environ, {"JOBS_DOWNLOAD_REGION": "CN"}), contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.object(environment.urllib.request, "urlopen",
                               side_effect=[sample, io.BytesIO(b"invalid"), io.BytesIO(package)]) as opened:
            environment.save_report(self.log, uv_download={})
            environment._uv_verified_archive(url, destination, "0.13.10", hashlib.sha256(package).hexdigest(), self.log)
            self.assertEqual(package, destination.read_bytes())
            self.assertIn("sdu.edu.cn/", opened.call_args_list[0].args[0].full_url)
            self.assertEqual(url, opened.call_args_list[-1].args[0])

    def test_uv_retry_cancellation_does_not_trigger_mirror(self):
        url = environment.UV_RELEASE_ROOT + "/0.13.10/uv-test.tar.gz"
        with mock.patch.dict(os.environ, {"JOBS_DOWNLOAD_REGION": "unknown"}), contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.object(environment.urllib.request, "urlopen", side_effect=TimeoutError) as opened, \
             mock.patch.object(environment.time, "sleep", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            environment._uv_verified_archive(url, self.root / "uv-test.tar.gz", "0.13.10", "0" * 64, self.log)
        self.assertFalse(any(".cn/" in call.args[0] for call in opened.call_args_list))

    @mock.patch.dict(os.environ, {"JOBS_DOWNLOAD_REGION": "US"})
    def test_native_uv_checks_sha_and_extracts_only_the_expected_binary(self):
        archive = io.BytesIO()
        binary = b"synthetic uv binary for a no-execution test"
        with tarfile.open(fileobj=archive, mode="w:gz") as bundle:
            info = tarfile.TarInfo("uv-x86_64-unknown-linux-gnu/uv")
            info.size = len(binary)
            bundle.addfile(info, io.BytesIO(binary))
            poison = tarfile.TarInfo("../../outside")
            poison.size = 4
            bundle.addfile(poison, io.BytesIO(b"nope"))
        data = archive.getvalue()
        checksum = hashlib.sha256(data).hexdigest().encode() + b"  uv.tar.gz\n"
        def retrieve(url, timeout):
            return io.BytesIO(checksum if str(url).endswith(".sha256") else data)
        with mock.patch.object(environment.urllib.request, "urlopen", side_effect=retrieve), contextlib.redirect_stdout(io.StringIO()):
            executable = environment.download_native_uv(self.root / "cache", HOST, self.log, version="0.13.10")
        self.assertEqual(binary, executable.read_bytes())
        self.assertFalse((self.root / "outside").exists())
        wrong_cache = self.root / "wrong-checksum"
        with mock.patch.object(environment.urllib.request, "urlopen", side_effect=[io.BytesIO(b"0" * 64), io.BytesIO(data)]), \
             contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(environment.EnvironmentFailure, "SHA-256"):
            environment.download_native_uv(wrong_cache, HOST, self.log, version="0.13.10")
        self.assertFalse([path for path in wrong_cache.glob("**/uv") if path.is_file()])

    def test_uv_release_resolver_accepts_only_stable_metadata(self):
        for release, accepted in [({"tag_name": "0.13.10", "prerelease": False, "draft": False}, True),
                                  ({"tag_name": "0.14.0-rc.1", "prerelease": True, "draft": False}, False),
                                  ({"tag_name": "../outside", "prerelease": False, "draft": False}, False)]:
            with self.subTest(release=release), contextlib.redirect_stdout(io.StringIO()), \
                 mock.patch.object(environment.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(release).encode())):
                if accepted:
                    self.assertEqual("0.13.10", environment.resolve_uv_release(self.log))
                else:
                    with self.assertRaises(environment.EnvironmentFailure):
                        environment.resolve_uv_release(self.log)


if __name__ == "__main__":
    unittest.main()
