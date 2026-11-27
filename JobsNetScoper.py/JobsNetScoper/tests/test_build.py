"""Build safeguards tested without package installation or native compilation."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock
import zipfile

from netscope import build


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.real_project = Path(build.__file__).resolve().parents[2]
        self.temporary = tempfile.TemporaryDirectory(prefix="netscope-build-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.delivery = self.root / "JobsNetScoper.py"
        self.project = self.delivery / "JobsNetScoper"
        self.module_dir = self.project / "src" / "netscope"
        self.module_dir.mkdir(parents=True)
        (self.project / "pyproject.toml").write_text("[project]\nname='test'\n", encoding="utf-8")
        (self.project / "src" / "__main__.py").write_text('print("fixture")\n', encoding="utf-8")
        (self.delivery / "README.md").write_text("fixture README", encoding="utf-8")
        assets = self.module_dir / "assets" / "icons"
        assets.mkdir(parents=True)
        for name in ("app.svg", "desktop.svg", "phone.svg", "router.svg"):
            (assets / name).write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
        (assets.parent / "flags").mkdir()
        for code in ("cn", "us", "jp", "fr", "es", "de", "ru", "kr"):
            (assets.parent / "flags" / (code + ".svg")).write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
        from netscope.gui.i18n import SUPPORTED_LANGUAGES
        (assets.parent / "locales").mkdir()
        for code in SUPPORTED_LANGUAGES:
            (assets.parent / "locales" / (code + ".json")).write_text("{}", encoding="utf-8")
        (assets.parent / "fonts").mkdir()
        for name in ("NotoSerifTibetan-Regular.ttf", "OFL-NotoSerifTibetan.txt"):
            (assets.parent / "fonts" / name).write_bytes(b"fixture resource")
        self.selected_python = self.root / "user-cache" / "python-3.13" / "bin" / "python"
        self.events = []
        self.prepare = self.start_patch(build.bootstrap, "prepare_environment", side_effect=self.fake_prepare)
        self.report_path = self.start_patch(build.bootstrap, "environment_report_path",
                                            side_effect=self.fake_report_path, create=True)
        self.record_check = self.start_patch(build.bootstrap, "record_environment_check",
                                             side_effect=self.fake_record_check, create=True)
        self.module_path = self.module_dir / "build.py"
        self.module_path.write_text("# location fixture\n", encoding="utf-8")
        location = mock.patch.object(build, "__file__", str(self.module_path))
        location.start()
        self.addCleanup(location.stop)

    def start_patch(self, target, name, **kwargs):
        patch = mock.patch.object(target, name, **kwargs)
        value = patch.start()
        self.addCleanup(patch.stop)
        return value

    def test_missing_language_font_or_flag_is_rejected_without_touching_old_dist(self):
        _, old = self.old_dist()
        for relative in ("locales/bo.json", "fonts/NotoSerifTibetan-Regular.ttf", "fonts/OFL-NotoSerifTibetan.txt",
                         "flags/cn.svg", "flags/kr.svg"):
            with self.subTest(resource=relative):
                path = self.module_dir / "assets" / relative
                original = path.read_bytes()
                path.unlink()
                with self.assertRaisesRegex(RuntimeError, "未清理 dist"):
                    build.check_inputs(self.project, self.delivery)
                self.assertTrue(old.is_file())
                path.write_bytes(original)

    def fake_prepare(self, log, *, build=False):
        # Orchestration tests never inspect or install a real user's environment.
        self.events.append("prepare")
        report = Path(log.name).with_suffix(".environment.json")
        report.write_text(json.dumps({"python": str(self.selected_python), "build": build, "checks": []}),
                          encoding="utf-8")
        log.write("Fixture compatible environment ready.\n")
        return self.selected_python

    def fake_report_path(self, log):
        self.events.append("report")
        report = Path(log.name).with_suffix(".environment.json")
        return report if report.is_file() else None

    def fake_record_check(self, log, name, ok, detail=""):
        self.events.append(f"check:{name}:{ok}")
        report = Path(log.name).with_suffix(".environment.json")
        data = json.loads(report.read_text(encoding="utf-8"))
        data["checks"].append({"name": name, "ok": ok, "detail": detail})
        report.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def fake_gui(self, command, directory, log):
        phase = "source_gui" if command[-1] == str(self.project / "src") else "portable_gui"
        self.events.append(phase)
        (directory / "gui-smoke.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 1100)
        (directory / "gui-self-test.json").write_text('{"ok":true}', encoding="utf-8")

    def old_dist(self):
        dist = self.delivery / "dist"
        dist.mkdir()
        old = dist / "2025.01.01 00-00-00"
        old.mkdir()
        (old / "artifact.txt").write_text("keep until authorized", encoding="utf-8")
        return dist, old / "artifact.txt"

    def test_project_paths_use_module_location_not_current_directory(self):
        with mock.patch.object(build, "__file__", str(self.module_path)):
            with mock.patch("os.getcwd", return_value=str(self.root / "unrelated")):
                project, delivery = build.project_paths()
        self.assertEqual(project, self.project.resolve())
        self.assertEqual(delivery, self.delivery.resolve())

    def test_project_paths_reject_missing_manifest(self):
        (self.project / "pyproject.toml").unlink()
        with mock.patch.object(build, "__file__", str(self.module_path)):
            with self.assertRaises(RuntimeError):
                build.project_paths()

    def test_project_paths_reject_other_project_name(self):
        wrong = self.delivery / "UnrelatedProject"
        (wrong / "src" / "netscope").mkdir(parents=True)
        (wrong / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        with mock.patch.object(build, "__file__", str(wrong / "src" / "netscope" / "build.py")):
            with self.assertRaises(RuntimeError):
                build.project_paths()

    def test_rejects_dist_symlink_to_external_directory(self):
        external = self.root / "external"
        external.mkdir()
        sentinel = external / "important.txt"
        sentinel.write_text("preserve", encoding="utf-8")
        (self.delivery / "dist").symlink_to(external, target_is_directory=True)
        with self.assertRaises(RuntimeError):
            build.clean_dist(self.delivery)
        self.assertEqual(sentinel.read_text(), "preserve")

    def test_arbitrary_external_delivery_root_refused(self):
        external = self.root / "unrelated-project"
        (external / "dist").mkdir(parents=True)
        sentinel = external / "dist" / "keep.txt"
        sentinel.write_text("preserve", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            build.clean_dist(external)
        self.assertEqual(sentinel.read_text(), "preserve")

    def test_inner_project_is_not_accepted_as_delivery_root(self):
        misplaced_dist = self.project / "dist"
        misplaced_dist.mkdir()
        sentinel = misplaced_dist / "keep.txt"
        sentinel.write_text("preserve", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            build.clean_dist(self.project)
        self.assertTrue(sentinel.exists())

    def test_rejects_external_symlink_nested_in_dist(self):
        dist, old = self.old_dist()
        external = self.root / "source-file.txt"
        external.write_text("preserve", encoding="utf-8")
        (old.parent / "outside.txt").symlink_to(external)
        with self.assertRaises(RuntimeError):
            build.clean_dist(self.delivery)
        self.assertTrue(old.exists())
        self.assertEqual(external.read_text(), "preserve")
        self.assertTrue(dist.is_dir())

    def test_rejects_file_named_dist(self):
        path = self.delivery / "dist"
        path.write_text("not a build directory", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            build.clean_dist(self.delivery)
        self.assertEqual(path.read_text(), "not a build directory")

    def test_windows_reparse_attribute_detected_without_following_target(self):
        path = mock.Mock(spec=Path)
        path.is_symlink.return_value = False
        path.lstat.return_value = SimpleNamespace(st_file_attributes=0x400)
        self.assertTrue(build.is_link(path))
        path.lstat.return_value = SimpleNamespace(st_file_attributes=0x20)
        self.assertFalse(build.is_link(path))

    def test_windows_junction_dist_is_refused(self):
        dist, old = self.old_dist()
        original = build.is_link
        with mock.patch.object(build, "is_link", side_effect=lambda path: path == dist or original(path)):
            with self.assertRaises(RuntimeError):
                build.clean_dist(self.delivery)
        self.assertTrue(old.exists())

    def test_internal_bundle_symlink_is_removed_without_following(self):
        dist, old = self.old_dist()
        (old.parent / "internal-link").symlink_to("artifact.txt")
        report = self.delivery / "reports" / "network.json"
        report.parent.mkdir()
        report.write_text('{"keep":true}', encoding="utf-8")
        with mock.patch.object(build, "remove_old_shortcuts"):
            result = build.clean_dist(self.delivery)
        self.assertEqual(result, dist)
        self.assertEqual(list(dist.iterdir()), [])
        self.assertEqual(report.read_text(), '{"keep":true}')
        self.assertTrue(self.module_path.exists())
        self.assertTrue((self.project / "pyproject.toml").exists())

    def test_cleanup_failure_stops_and_preserves_existing_content(self):
        _, old = self.old_dist()
        with mock.patch.object(build, "remove_old_shortcuts"), mock.patch.object(
            build.shutil, "rmtree", side_effect=PermissionError("locked")
        ):
            with self.assertRaises(PermissionError):
                build.clean_dist(self.delivery)
        self.assertTrue(old.exists())

    def test_environment_and_source_gui_precede_build_confirmation_and_cleanup(self):
        _, old = self.old_dist()
        original_clean = build.clean_dist
        def approve(text):
            self.events.append("confirm")
            self.assertTrue(old.is_file())
            self.assertIn("check:source_gui:True", self.events)
            self.assertIn("环境已通过", text)
            return True
        def clean(delivery):
            self.events.append("clean")
            return original_clean(delivery)
        with mock.patch.object(build, "verify_gui", side_effect=self.fake_gui), \
             mock.patch.object(build, "confirm", side_effect=approve) as confirm, \
             mock.patch.object(build, "clean_dist", side_effect=clean), \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(build.main(["portable"]), 0)
        self.prepare.assert_called_once()
        self.assertEqual(self.prepare.call_args.kwargs, {"build": False})
        confirm.assert_called_once()
        for before, after in (("prepare", "report"), ("report", "source_gui"),
                              ("source_gui", "check:source_gui:True"),
                              ("check:native_tools:True", "confirm"), ("confirm", "clean")):
            self.assertLess(self.events.index(before), self.events.index(after), self.events)
        self.assertFalse(old.exists())
        self.assertTrue(list((self.delivery / "dist").rglob("JobsNetScoper.pyz")))

    def test_cancel_after_preflight_preserves_old_output_shortcuts_and_evidence(self):
        _, old = self.old_dist()
        shortcut = self.delivery / "JobsNetScoper.exe.lnk"
        shortcut.write_bytes(b"existing shortcut")
        with mock.patch.object(build, "verify_gui", side_effect=self.fake_gui), \
             mock.patch.object(build, "confirm", return_value=False) as confirm, \
             mock.patch.object(build, "clean_dist") as cleanup, \
             mock.patch.object(build, "remove_old_shortcuts") as remove, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(build.main(["portable"]), 1)
        self.prepare.assert_called_once()
        confirm.assert_called_once()
        cleanup.assert_not_called()
        remove.assert_not_called()
        self.assertTrue(old.exists())
        self.assertEqual(shortcut.read_bytes(), b"existing shortcut")
        logs = self.delivery / "build-logs"
        self.assertEqual(len(list(logs.glob("*.log"))), 1)
        reports = list(logs.glob("*.environment.json"))
        self.assertEqual(len(reports), 1)
        checks = json.loads(reports[0].read_text())["checks"]
        self.assertIn({"name": "source_gui", "ok": True}, [{"name": c["name"], "ok": c["ok"]} for c in checks])
        self.assertEqual(len(list(logs.glob("*-source-gui.png"))), 1)
        self.assertEqual(len(list(logs.glob("*-source-gui.json"))), 1)

    def test_unsupported_python_failure_never_asks_to_build_or_touches_old_output(self):
        _, old = self.old_dist()
        message = "当前 Python 3.15 arm64 不兼容 PySide6==6.10.3；兼容环境准备失败。"
        self.prepare.side_effect = RuntimeError(message)
        output, errors = io.StringIO(), io.StringIO()
        with mock.patch.object(build, "confirm") as confirm, \
             mock.patch.object(build, "verify_gui") as gui, \
             mock.patch.object(build, "clean_dist") as cleanup, \
             mock.patch.object(build, "remove_old_shortcuts") as remove, \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(build.main(["portable"]), 1)
        confirm.assert_not_called()
        gui.assert_not_called()
        cleanup.assert_not_called()
        remove.assert_not_called()
        self.assertIn("Python 3.15 arm64", errors.getvalue())
        self.assertNotIn("环境体检通过", output.getvalue())
        self.assertTrue(old.is_file())

    def test_dependency_failure_retains_concrete_multiline_pip_diagnostic(self):
        _, old = self.old_dist()
        def failed_install(log, *, build=False):
            self.fake_prepare(log, build=build)
            log.write("ERROR: No matching distribution found for PySide6==6.10.3\n")
            raise RuntimeError("依赖安装失败。\nERROR: No matching distribution found for PySide6==6.10.3\nRequires-Python: <3.15,>=3.9")
        self.prepare.side_effect = failed_install
        output, errors = io.StringIO(), io.StringIO()
        with mock.patch.object(build, "confirm") as confirm, \
             mock.patch.object(build, "clean_dist") as cleanup, \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(build.main(["portable"]), 1)
        confirm.assert_not_called()
        cleanup.assert_not_called()
        self.assertIn("\nERROR: No matching distribution found for PySide6==6.10.3\nRequires-Python: <3.15,>=3.9\n", errors.getvalue())
        self.assertIn("环境报告：", errors.getvalue())
        self.assertIn("日志：", errors.getvalue())
        self.assertTrue(old.is_file())

    def test_failure_with_interactive_stdin_does_not_add_an_inner_pause(self):
        self.prepare.side_effect = RuntimeError("dependency unavailable")
        with mock.patch.object(build.sys.stdin, "isatty", return_value=True), \
             mock.patch("builtins.input", side_effect=AssertionError("unexpected pause")) as read_input, \
             mock.patch.object(build, "confirm") as confirm, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(build.main(["portable"]), 1)
        read_input.assert_not_called()
        confirm.assert_not_called()

    def test_native_build_requests_the_unified_build_environment_once(self):
        _, old = self.old_dist()
        windows_os = mock.Mock(wraps=os)
        windows_os.name = "nt"
        self.prepare.side_effect = RuntimeError("fixture environment failure")
        with mock.patch.object(build, "os", windows_os), \
             mock.patch.object(build, "confirm") as confirm, \
             mock.patch.object(build, "clean_dist") as cleanup, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(build.main(["windows"]), 1)
        self.prepare.assert_called_once()
        self.assertEqual(self.prepare.call_args.kwargs, {"build": True})
        confirm.assert_not_called()
        cleanup.assert_not_called()
        self.assertTrue(old.is_file())

    def test_missing_resource_is_recorded_and_rejected_before_confirmation(self):
        _, old = self.old_dist()
        (self.module_dir / "assets" / "icons" / "phone.svg").unlink()
        with mock.patch.object(build, "confirm") as confirm, \
             mock.patch.object(build, "verify_gui") as gui, \
             mock.patch.object(build, "clean_dist") as cleanup, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(build.main(["portable"]), 1)
        self.prepare.assert_called_once()
        confirm.assert_not_called()
        gui.assert_not_called()
        cleanup.assert_not_called()
        self.assertIn("check:build_resources:False", self.events)
        self.assertTrue(old.exists())

    def test_source_gui_failure_is_recorded_before_any_build_confirmation(self):
        _, old = self.old_dist()
        output = io.StringIO()
        with mock.patch.object(build, "confirm") as confirm, \
             mock.patch.object(build, "verify_gui", side_effect=RuntimeError("Qt platform plugin unavailable")), \
             mock.patch.object(build, "clean_dist") as cleanup, \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(build.main(["portable"]), 1)
        confirm.assert_not_called()
        cleanup.assert_not_called()
        self.assertIn("check:source_gui:False", self.events)
        self.assertNotIn("check:source_gui:True", self.events)
        self.assertNotIn("环境体检通过", output.getvalue())
        self.assertTrue(old.exists())

    def test_missing_native_tool_fails_after_environment_before_confirmation(self):
        _, old = self.old_dist()
        with mock.patch.object(build.sys, "platform", "darwin"), \
             mock.patch.object(build.shutil, "which", return_value=None), \
             mock.patch.object(build, "verify_gui", side_effect=self.fake_gui), \
             mock.patch.object(build, "confirm") as confirm, \
             mock.patch.object(build, "clean_dist") as cleanup, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(build.main(["macos"]), 1)
        self.prepare.assert_called_once()
        self.assertEqual(self.prepare.call_args.kwargs, {"build": True})
        self.assertIn("check:source_gui:True", self.events)
        self.assertIn("check:native_tools:False", self.events)
        confirm.assert_not_called()
        cleanup.assert_not_called()
        self.assertTrue(old.exists())

    def test_selected_compatible_python_is_used_through_native_build_boundary(self):
        _, old = self.old_dist()
        windows_os = mock.Mock(wraps=os)
        windows_os.name = "nt"
        def icon(python, source, target, log):
            target.write_bytes(b"icon fixture")
            return target
        with mock.patch.object(build, "os", windows_os), \
             mock.patch.object(build.sys, "executable", str(self.root / "unsupported-python3.15")), \
             mock.patch.object(build, "check_build_tools"), \
             mock.patch.object(build, "verify_gui", side_effect=self.fake_gui) as gui, \
             mock.patch.object(build, "collect_runtime_licenses") as licenses, \
             mock.patch.object(build, "native_icon", side_effect=icon) as native_icon, \
             mock.patch.object(build, "confirm", return_value=True), \
             mock.patch.object(build, "_run", side_effect=RuntimeError("stop at native compiler boundary")) as run, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(build.main(["windows"]), 1)
        self.assertEqual(licenses.call_args.args[0], self.selected_python)
        self.assertEqual(native_icon.call_args.args[0], self.selected_python)
        self.assertEqual(gui.call_args_list[0].args[0], [str(self.selected_python), str(self.project / "src")])
        self.assertEqual(gui.call_args_list[1].args[0][0], str(self.selected_python))
        self.assertEqual(run.call_args.args[0][0], str(self.selected_python))
        self.assertEqual(run.call_args.args[0][1:3], ["-m", "PyInstaller"])
        self.assertFalse(old.exists(), "This test approved cleanup before reaching the mocked compiler")

    def test_pyinstaller_uses_windowed_and_absolute_packaged_resources(self):
        temporary = self.root / "build with spaces"
        for target in ("windows", "macos"):
            command = build.pyinstaller_command(Path(sys.executable), self.project, temporary,
                                               target, temporary / "app.ico", temporary / "asset-manifest.json")
            self.assertIn("--windowed", command)
            self.assertNotIn("--console", command)
            self.assertIn(f"{self.module_dir / 'assets'}:netscope/assets", command)
            self.assertIn("PySide6.QtSvg", command)
            self.assertEqual(command[-1], str(self.project / "src" / "__main__.py"))

    def test_asset_manifest_records_hashes_and_packaged_relative_paths(self):
        path = self.root / "asset-manifest.json"
        assets = self.module_dir / "assets"
        build.write_asset_manifest(assets, path)
        manifest = json.loads(path.read_text())
        self.assertEqual(manifest["resource_root"], "netscope/assets")
        self.assertIn("icons/phone.svg", [item["path"] for item in manifest["files"]])
        self.assertTrue(all(len(item["sha256"]) == 64 for item in manifest["files"]))
        self.assertNotIn(str(self.root), path.read_text())

    def test_mac_bundle_preserves_native_executable_and_embedded_resources(self):
        built = self.root / "built" / "JobsNetScoper.app"
        (built / "Contents" / "MacOS").mkdir(parents=True)
        executable = built / "Contents" / "MacOS" / "JobsNetScoper"
        executable.write_bytes(b"native-mach-o-fixture")
        resource = built / "Contents" / "Resources" / "netscope" / "assets" / "icons"
        resource.mkdir(parents=True)
        (resource / "phone.svg").write_text("fixture-svg")
        with (built / "Contents" / "Info.plist").open("wb") as stream:
            build.plistlib.dump({"CFBundleExecutable": "JobsNetScoper"}, stream)
        destination = self.root / "relocated output"
        destination.mkdir()
        app, copied = build.mac_app(built, destination)
        shutil.rmtree(built)
        self.assertEqual(copied.read_bytes(), b"native-mach-o-fixture")
        self.assertEqual((app / "Contents/Resources/netscope/assets/icons/phone.svg").read_text(), "fixture-svg")
        with (app / "Contents" / "Info.plist").open("rb") as stream:
            metadata = build.plistlib.load(stream)
        self.assertEqual(metadata["LSMinimumSystemVersion"], "13.0")
        key = "NSLocalNetworkUsageDescription"
        languages = metadata["CFBundleLocalizations"]
        self.assertEqual(len(languages), 10)
        self.assertIn("zh-Hans", languages)
        self.assertIn("zh-Hant", languages)
        for code in languages:
            file = app / "Contents" / "Resources" / f"{code}.lproj" / "InfoPlist.strings"
            self.assertTrue(build.plistlib.loads(file.read_bytes())[key])

    def test_native_verification_needs_fresh_valid_gui_evidence(self):
        with mock.patch.object(build, "_run") as run:
            with self.assertRaises(RuntimeError):
                build.verify_gui(["JobsNetScoper.exe"], self.root, io.StringIO())
        args = run.call_args.args[0]
        self.assertIn("--screenshot", args)
        self.assertNotIn("--version", args)
        screenshot = self.root / "gui-smoke.png"
        screenshot.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 1100)
        (self.root / "gui-self-test.json").write_text('{"ok":false}')
        with mock.patch.object(build, "_run"):
            with self.assertRaises(RuntimeError):
                build.verify_gui(["JobsNetScoper.exe"], self.root, io.StringIO())

    def test_gui_child_uses_prepared_environment_without_restarting_bootstrap(self):
        inherited = {"PYTHONPATH": "/unrelated/development-checkout", "PYTHONHOME": "/wrong/python", 
                     "JOBSNETSCOPE_READY_FILE": "/stale/ready.txt", "JOBSNETSCOPE_ENV_READY": "0"}
        with mock.patch.dict(build.os.environ, inherited), mock.patch.object(build, "_run") as run:
            with self.assertRaises(RuntimeError):
                build.verify_gui([str(self.selected_python), "JobsNetScoper.pyz"], self.root, io.StringIO())
            child_environment = run.call_args.kwargs["env"]
            self.assertEqual(child_environment["JOBSNETSCOPE_ENV_READY"], "1")
            for key in ("PYTHONPATH", "PYTHONHOME", "JOBSNETSCOPE_READY_FILE"):
                self.assertNotIn(key, child_environment)
            for key, value in inherited.items():
                self.assertEqual(build.os.environ[key], value, "The parent environment must stay unchanged")

    def test_fresh_gui_self_test_must_report_success(self):
        def produced(command, log, **kwargs):
            (self.root / "gui-smoke.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 1100)
            (self.root / "gui-self-test.json").write_text('{"ok":false,"error":"missing icons"}')
        with mock.patch.object(build, "_run", side_effect=produced):
            with self.assertRaisesRegex(RuntimeError, "GUI 自检没有通过"):
                build.verify_gui(["JobsNetScoper.exe"], self.root, io.StringIO())

    def test_native_distribution_copies_project_and_third_party_notices(self):
        (self.delivery / "LICENSE").write_text("project license")
        (self.delivery / "THIRD_PARTY_NOTICES.md").write_text("Qt / Scapy notices")
        (self.delivery / "LICENSES").mkdir()
        (self.delivery / "LICENSES" / "LGPL-3.0.txt").write_text("license body fixture")
        destination = self.root / "native runtime"
        destination.mkdir()
        build.copy_readme(self.delivery, destination)
        self.assertEqual((destination / "LICENSES" / "LGPL-3.0.txt").read_text(), "license body fixture")
        self.assertEqual((destination / "THIRD_PARTY_NOTICES.md").read_text(), "Qt / Scapy notices")
        self.assertEqual((self.delivery / "LICENSE").read_text(), "project license")

    def test_existing_shortcuts_all_validate_before_first_removal(self):
        dist, old = self.old_dist()
        app = old.parent / "JobsNetScoper.app"
        app.mkdir()
        shortcut = self.delivery / app.name
        shortcut.symlink_to(app.relative_to(self.delivery), target_is_directory=True)
        occupied = self.delivery / "JobsNetScoper.dmg"
        occupied.write_text("unrelated file")
        with mock.patch.object(build.sys, "platform", "darwin"):
            with self.assertRaises(RuntimeError):
                build.remove_old_shortcuts(self.delivery, dist)
        self.assertTrue(shortcut.is_symlink())
        self.assertEqual(occupied.read_text(), "unrelated file")

    def test_failed_shortcut_publish_removes_only_its_own_new_link(self):
        app = self.delivery / "dist" / "stamp" / "JobsNetScoper.app"
        app.mkdir(parents=True)
        package = app.parent / "JobsNetScoper.dmg"
        package.write_bytes(b"fixture")
        occupied = self.delivery / package.name
        occupied.write_bytes(b"unrelated")
        with self.assertRaises(RuntimeError):
            build.publish_shortcuts(self.delivery, app, app / "Contents/MacOS/JobsNetScoper", package)
        self.assertFalse((self.delivery / app.name).is_symlink())
        self.assertEqual(occupied.read_bytes(), b"unrelated")

    def test_portable_archive_is_relocatable_and_omits_bytecode(self):
        source = self.project / "src"
        (source / "__main__.py").write_text('print("portable works")\n', encoding="utf-8")
        cache = source / "__pycache__"
        cache.mkdir()
        (cache / "cached.pyc").write_bytes(b"skip")
        (source / "orphan.pyc").write_bytes(b"skip")
        output = self.delivery / "isolated output"
        output.mkdir()
        archive = build.portable(self.project, output)
        with zipfile.ZipFile(archive) as package:
            self.assertIn("__main__.py", package.namelist())
            self.assertIn("netscope/assets/icons/phone.svg", package.namelist())
            self.assertFalse(any("__pycache__" in name or name.endswith(".pyc") for name in package.namelist()))
        shutil.rmtree(source)
        executed = subprocess.run([sys.executable, "-I", str(archive)], cwd=self.root,
                                  capture_output=True, text=True, timeout=15, check=True)
        self.assertEqual(executed.stdout.strip(), "portable works")

    def test_real_portable_version_and_demo_need_no_source_checkout(self):
        project = self.real_project
        output = self.root / "standalone"
        output.mkdir()
        archive = build.portable(project, output)
        version = subprocess.run([sys.executable, "-I", str(archive), "--version"],
                                 cwd=output, capture_output=True, text=True, timeout=20, check=True)
        self.assertIn("JobsNetScoper", version.stdout)
        destination = output / "demo report"
        subprocess.run([sys.executable, "-I", str(archive), "demo", "--output", str(destination)],
                       cwd=output, capture_output=True, text=True, timeout=20, check=True)
        self.assertEqual(json.loads((destination / "network.json").read_text(encoding="utf-8"))["mode"], "demo")
        self.assertIn("report-data", (destination / "topology.html").read_text(encoding="utf-8"))
        self.assertTrue((destination / "devices.csv").is_file())


if __name__ == "__main__":
    unittest.main()
