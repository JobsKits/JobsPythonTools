"""Selection, one-time consent, verified generation publication and GUI handoff."""
from __future__ import annotations
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
from netscope import bootstrap
from netscope import environment as runtime

HOST = {"platform": "linux", "architecture": "x86_64", "macos": ""}


def candidate(path, version=(3, 13, 2), *, healthy=False, ensurepip=True):
    compatible = (3, 10) <= version < (3, 15)
    return {"requested_executable": str(path), "identity": {
        "executable": str(path), "version": list(version), "implementation": "cpython", "releaselevel": "final",
        "architecture": "x86_64", "bits": 64, "platform": "linux", "gil_disabled": False, "debug": False,
        "prefix": str(Path(path).parent.parent), "base_prefix": "/fixture/python"},
        "compatible": compatible, "compatibility_reason": "" if compatible else "Python 3.15 不受支持",
        "ok": healthy, "returncode": 0 if healthy else 1,
        "checks": {"venv": {"ok": True, "detail": "fixture"}, "ensurepip": {"ok": ensurepip, "detail": "fixture"},
                   "pip": {"ok": healthy, "detail": "fixture"},
                   "PySide6": {"ok": healthy, "detail": "6.10.3" if healthy else "PackageNotFoundError"}}}


class BootstrapEnvironmentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="jobs-bootstrap-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cache = self.root / "user-cache"
        self.parent = self.root / "parent315" / "python"
        self.base = self.root / "compatible313" / "python"
        for path in (self.parent, self.base):
            path.parent.mkdir(parents=True)
            path.touch()
        self.log_path = self.root / "startup.log"
        self.log = self.log_path.open("w", encoding="utf-8")
        self.addCleanup(self.log.close)
        self.patch(bootstrap, "user_cache_root", return_value=self.cache)
        self.patch(runtime, "host_identity", return_value=HOST)
        self.patch(bootstrap, "candidate_interpreters", return_value=[self.parent, self.base])
        self.identities = {str(self.parent): candidate(self.parent, (3, 15, 0)), str(self.base): candidate(self.base)}
        self.patch(runtime, "probe_identity", side_effect=lambda path, host=None: copy.deepcopy(self.identities[str(path)]))
        self.health = self.patch(runtime, "probe_environment", side_effect=lambda path, **kwargs: candidate(path, healthy=False))
        self.install = self.patch(bootstrap, "install_dependencies")
        self.commands = self.patch(runtime, "run_command", side_effect=self.run_command)
        self.confirm = self.patch(bootstrap, "confirm", return_value=True)
        self.patch(runtime, "write_log", side_effect=lambda log, message: (log.write(str(message) + "\n"), log.flush()))
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("JOBSNETSCOPE_INSTALL_APPROVED", None)
        os.environ.pop("JOBSNETSCOPE_UV", None)

    def patch(self, obj, name, **kwargs):
        patcher = mock.patch.object(obj, name, **kwargs)
        result = patcher.start()
        self.addCleanup(patcher.stop)
        return result

    def run_command(self, command, log, **kwargs):
        if "venv" in command:
            directory = Path(command[-1])
            directory.mkdir(parents=True)
            (directory / "pyvenv.cfg").write_text("home = /fixture/compatible313\n")
            python = bootstrap.environment_python(directory)
            python.parent.mkdir(exist_ok=True)
            python.touch()
        return "fixture success"

    def report(self):
        return json.loads(bootstrap.environment_report_path(self.log).read_text(encoding="utf-8"))

    def repaired_health(self, path, **kwargs):
        return candidate(path, healthy=Path(path).is_relative_to(self.cache))

    def test_healthy_current_environment_reuses_without_prompt_or_mutation(self):
        current = Path(sys.executable)
        self.patch(bootstrap, "candidate_interpreters", return_value=[current])
        self.identities[str(current)] = candidate(current, healthy=True)
        self.health.return_value = candidate(current, healthy=True)
        self.health.side_effect = None
        self.assertEqual(current, bootstrap.prepare_environment(self.log, build=True))
        self.confirm.assert_not_called()
        self.install.assert_not_called()
        self.commands.assert_not_called()
        self.assertFalse(self.cache.exists())
        self.assertEqual("ready", self.report()["status"])
        self.assertFalse(self.report()["repaired"])

    def test_healthy_cached_environment_reuses_after_incompatible_parent(self):
        self.health.return_value = candidate(self.base, healthy=True)
        self.health.side_effect = None
        self.assertEqual(self.base, bootstrap.prepare_environment(self.log))
        self.health.assert_called_once()
        self.assertEqual(self.base, self.health.call_args.args[0])
        self.confirm.assert_not_called()
        self.commands.assert_not_called()
        self.assertEqual([3, 15, 0], self.report()["candidates"][0]["identity"]["version"])

    def test_python315_parent_cannot_name_or_create_python313_environment(self):
        self.health.side_effect = self.repaired_health
        with mock.patch.object(bootstrap.sys, "executable", str(self.parent)):
            chosen = bootstrap.prepare_environment(self.log)
        self.assertIn("python-3.13-x86_64-64bit", str(chosen))
        self.assertNotIn("python-3.15", str(chosen))
        create = self.commands.call_args_list[0].args[0]
        self.assertEqual(str(self.base), create[0])
        self.assertEqual(["-m", "venv"], create[1:3])
        self.assertEqual(("PySide6==6.10.3", "scapy>=2.6,<3"), self.install.call_args.args[1])
        self.assertEqual(1, self.confirm.call_count)
        pointer = json.loads((self.cache / "current-gui.json").read_text())
        self.assertEqual(str(chosen), pointer["python"])
        self.assertTrue(Path(pointer["environment"]).is_dir())

    def test_cancel_creates_no_environment_and_installs_nothing(self):
        self.confirm.return_value = False
        with self.assertRaisesRegex(RuntimeError, "取消"):
            bootstrap.prepare_environment(self.log)
        self.commands.assert_not_called()
        self.install.assert_not_called()
        self.assertFalse(self.cache.exists())
        self.assertEqual("cancelled", self.report()["status"])

    def test_outer_approval_is_consumed_without_second_prompt(self):
        self.health.side_effect = self.repaired_health
        os.environ["JOBSNETSCOPE_INSTALL_APPROVED"] = "1"
        bootstrap.prepare_environment(self.log)
        self.confirm.assert_not_called()
        self.assertNotIn("JOBSNETSCOPE_INSTALL_APPROVED", os.environ)
        authorization = next(check for check in self.report()["checks"] if check["name"] == "installation_authorized")
        self.assertIn("外层", authorization["detail"])

    def test_pip_failure_keeps_old_pointer_and_specific_multiline_diagnostic(self):
        self.cache.mkdir()
        pointer = self.cache / "current-gui.json"
        original = '{"environment":"old successful generation"}'
        pointer.write_text(original)
        self.install.side_effect = runtime.EnvironmentFailure("pip", "ERROR: SSL certificate verify failed\nCould not fetch package")
        with self.assertRaisesRegex(RuntimeError, "SSL"):
            bootstrap.prepare_environment(self.log)
        self.assertEqual(original, pointer.read_text())
        self.assertTrue(list((self.cache / "Environments").iterdir()))
        result = self.report()
        self.assertEqual("failed", result["status"])
        self.assertIn("certificate verify failed", result["failure"])
        self.assertIn("\n", result["failure"])

    def test_failed_post_install_health_never_publishes_pointer(self):
        with self.assertRaisesRegex(RuntimeError, "复检"):
            bootstrap.prepare_environment(self.log)
        self.assertFalse((self.cache / "current-gui.json").exists())
        self.assertEqual("failed", self.report()["status"])

    def test_missing_ensurepip_uses_uv_without_broken_stdlib_venv_retry(self):
        self.identities[str(self.base)] = candidate(self.base, ensurepip=False)
        self.health.side_effect = self.repaired_health
        uv = self.root / "uv"
        self.patch(bootstrap, "_acquire_uv", return_value=uv)
        chosen = bootstrap.prepare_environment(self.log)
        arguments = [call.args[0] for call in self.commands.call_args_list]
        self.assertEqual(str(uv), arguments[0][0])
        self.assertIn("venv", arguments[0])
        self.assertIn("--no-python-downloads", arguments[0])
        self.assertIn(str(self.base), arguments[0])
        self.assertIn("pip", arguments[1])
        self.assertIn(str(chosen), arguments[1])
        self.install.assert_not_called()

    def test_failed_venv_is_retained_while_uv_builds_another_generation(self):
        self.health.side_effect = self.repaired_health
        self.patch(bootstrap, "_acquire_uv", return_value=self.root / "uv")
        failed = []
        def commands(command, log, **kwargs):
            if command[:3] == [str(self.base), "-m", "venv"]:
                directory = Path(command[-1])
                directory.mkdir()
                (directory / "partial.txt").write_text("keep")
                failed.append(directory)
                raise runtime.EnvironmentFailure("venv", "ensurepip is not available")
            return self.run_command(command, log, **kwargs)
        self.commands.side_effect = commands
        chosen = bootstrap.prepare_environment(self.log)
        self.assertEqual("keep", (failed[0] / "partial.txt").read_text())
        self.assertFalse(chosen.is_relative_to(failed[0]))
        self.assertEqual([str(failed[0])], self.report()["retained_failed_environments"])

    def test_no_compatible_python_uses_private_managed_interpreter(self):
        self.patch(bootstrap, "candidate_interpreters", return_value=[self.parent])
        self.health.side_effect = self.repaired_health
        uv = self.root / "uv"
        self.patch(bootstrap, "_acquire_uv", return_value=uv)
        managed = self.patch(bootstrap, "_managed_python", return_value=(self.base, candidate(self.base)))
        chosen = bootstrap.prepare_environment(self.log)
        managed.assert_called_once_with(uv, self.cache, HOST, self.log)
        self.assertIn("python-3.13", str(chosen))
        self.confirm.assert_called_once()

    def test_later_build_check_failure_changes_ready_report(self):
        self.health.side_effect = None
        self.health.return_value = candidate(self.base, healthy=True)
        bootstrap.prepare_environment(self.log)
        bootstrap.record_environment_check(self.log, "source_gui", False, "ready file never appeared")
        self.assertEqual("failed", self.report()["status"])
        self.assertEqual("source_gui", self.report()["checks"][-1]["name"])

    def test_failed_atomic_pointer_update_keeps_previous_generation_selection(self):
        self.cache.mkdir()
        pointer = self.cache / "current-gui.json"
        pointer.write_text('{"previous":"verified"}')
        before = pointer.read_bytes()
        directory = self.cache / "Environments" / "verified-next"
        directory.mkdir(parents=True)
        with mock.patch.object(bootstrap.os, "replace", side_effect=OSError("read-only")):
            with self.assertRaises(OSError):
                bootstrap._publish_pointer(self.cache, directory, candidate(self.base, healthy=True), build=False)
        self.assertEqual(before, pointer.read_bytes())
        self.assertEqual([], list(self.cache.glob(".current-*.tmp")))

    def test_cached_pointer_cannot_select_outside_app_cache_or_a_symlink(self):
        self.cache.mkdir()
        pointer = self.cache / "current-gui.json"
        pointer.write_text(json.dumps({"schema_version": "1.0", "environment": str(self.root / "unrelated")}))
        self.assertIsNone(bootstrap._cached_python(self.cache, False))
        directory = self.cache / "Environments" / "verified"
        directory.mkdir(parents=True)
        pointer.write_text(json.dumps({"schema_version": "1.0", "environment": str(directory)}))
        self.assertEqual(bootstrap.environment_python(directory), bootstrap._cached_python(self.cache, False))
        pointer.unlink()
        outside = self.root / "outside-pointer.json"
        outside.write_text(json.dumps({"schema_version": "1.0", "environment": str(directory)}))
        pointer.symlink_to(outside)
        self.assertIsNone(bootstrap._cached_python(self.cache, False))

    def test_unrelated_folder_symlink_and_source_tree_are_rejected(self):
        directory = self.root / "occupied"
        directory.mkdir()
        sentinel = directory / "important.txt"
        sentinel.write_text("keep")
        with self.assertRaises(RuntimeError):
            bootstrap.validate_environment(directory)
        self.assertEqual("keep", sentinel.read_text())
        link = self.root / "linked"
        link.symlink_to(directory, target_is_directory=True)
        with self.assertRaises(RuntimeError):
            bootstrap.validate_environment(link)
        project = self.root / "JobsNetScoper.py" / "JobsNetScoper"
        project.mkdir(parents=True)
        (project / "pyproject.toml").touch()
        with mock.patch.object(bootstrap, "__file__", str(project / "src/netscope/bootstrap.py")):
            with self.assertRaisesRegex(RuntimeError, "交付工程之外"):
                bootstrap.validate_environment(project.parent / ".cache" / "environment")


class BootstrapHandoffTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.log = self.root / "startup.log"
        self.log.touch()

    def test_whitespace_eof_and_noninteractive_never_authorize(self):
        for answer in (" ", "no", EOFError()):
            with self.subTest(answer=repr(answer)), mock.patch.object(bootstrap.sys.stdin, "isatty", return_value=True), \
                 mock.patch("builtins.input", side_effect=answer if isinstance(answer, Exception) else None, return_value=answer):
                self.assertFalse(bootstrap.confirm("fixture", action="安装"))
        with mock.patch.object(bootstrap.sys.stdin, "isatty", return_value=False), mock.patch("builtins.input") as ask:
            self.assertFalse(bootstrap.confirm("fixture", action="安装"))
            ask.assert_not_called()

    def test_cli_and_frozen_entry_bypass_environment_preparation(self):
        with mock.patch("netscope.cli.main", return_value=0) as cli, mock.patch.object(bootstrap, "prepare_environment") as prepare:
            self.assertEqual(0, bootstrap.main(["interfaces"]))
            with mock.patch.object(bootstrap.sys, "frozen", True, create=True):
                self.assertEqual(0, bootstrap.main(["gui"]))
        prepare.assert_not_called()
        self.assertEqual(2, cli.call_count)

    def test_child_marks_ready_and_does_not_inherit_install_approval(self):
        with mock.patch.dict(os.environ, {"JOBSNETSCOPE_INSTALL_APPROVED": "1"}):
            environment = bootstrap.launch_environment()
        self.assertEqual("1", environment["JOBSNETSCOPE_ENV_READY"])
        self.assertNotIn("JOBSNETSCOPE_INSTALL_APPROVED", environment)

    def test_detach_requires_this_child_ready_file(self):
        child = mock.Mock()
        child.poll.return_value = None
        def start(command, **kwargs):
            Path(kwargs["env"]["JOBSNETSCOPE_READY_FILE"]).write_text("ready")
            return child
        with mock.patch.object(bootstrap.subprocess, "Popen", side_effect=start) as popen, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, bootstrap.launch_gui(Path(sys.executable), ["gui", "--demo"], self.log))
        child.terminate.assert_not_called()
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        self.assertEqual("1", popen.call_args.kwargs["env"]["JOBSNETSCOPE_ENV_READY"])

    def test_early_failure_and_timeout_never_report_gui_success(self):
        child = mock.Mock()
        child.poll.return_value = 1
        with mock.patch.object(bootstrap.subprocess, "Popen", return_value=child):
            with self.assertRaisesRegex(RuntimeError, "代码 1"):
                bootstrap.launch_gui(Path(sys.executable), ["gui"], self.log)
        child.poll.return_value = None
        with mock.patch.object(bootstrap.subprocess, "Popen", return_value=child), \
             mock.patch.object(bootstrap.time, "monotonic", side_effect=[0, 21]):
            with self.assertRaisesRegex(RuntimeError, "20 秒"):
                bootstrap.launch_gui(Path(sys.executable), ["gui"], self.log)
        child.terminate.assert_called_once()

    def test_windows_prefers_pythonw_without_console(self):
        python = self.root / "python.exe"
        pythonw = self.root / "pythonw.exe"
        pythonw.touch()
        def start(command, **kwargs):
            Path(kwargs["env"]["JOBSNETSCOPE_READY_FILE"]).write_text("ready")
            return mock.Mock()
        with mock.patch.object(bootstrap.sys, "platform", "win32"), \
             mock.patch.object(bootstrap.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, create=True), \
             mock.patch.object(bootstrap.subprocess, "DETACHED_PROCESS", 8, create=True), \
             mock.patch.object(bootstrap.subprocess, "Popen", side_effect=start) as popen, contextlib.redirect_stdout(io.StringIO()):
            bootstrap.launch_gui(python, ["gui"], self.log)
        self.assertEqual(str(pythonw), popen.call_args.args[0][0])
        self.assertEqual(0x208, popen.call_args.kwargs["creationflags"])

    def test_relocated_pyz_and_windowed_python_keep_safe_handoff(self):
        archive = self.root / "中文 path" / "JobsNetScoper.pyz"
        archive.parent.mkdir()
        archive.touch()
        with mock.patch.object(bootstrap, "__file__", str(archive / "netscope/bootstrap.py")):
            command = bootstrap.application_command(Path(sys.executable), ["gui"])
        self.assertEqual([sys.executable, str(archive), "gui"], command)
        with mock.patch.object(bootstrap.sys, "stdout", None), mock.patch.object(bootstrap.sys, "stderr", None):
            bootstrap.say("test")
            bootstrap.say("failure", error=True)


if __name__ == "__main__":
    unittest.main()
