"""Regression checks for the paths and confirmations that bound build cleanup."""

import importlib.util
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def load_script(name):
    config = importlib.util.spec_from_file_location(
        name, SCRIPTS / f"{name}.py/{name}.py"
    )
    module = importlib.util.module_from_spec(config)
    config.loader.exec_module(module)
    return module


build = load_script("build")
shortcuts = load_script("artifact_shortcuts")


class BuildSafetyTests(unittest.TestCase):
    def setUp(self):
        self.workspace = TemporaryDirectory(prefix="jobs 测试 ")
        self.addCleanup(self.workspace.cleanup)
        self.root = Path(self.workspace.name).resolve() / "复本 归档"
        self.project = self.root / build.NAME
        self.spec = self.project / f"{build.NAME}.spec"
        launcher = self.project / "scripts/launch.py/launch.py"
        launcher.parent.mkdir(parents=True)
        for path in (self.spec, launcher, self.project / "pyproject.toml"):
            path.touch()
        fixture = patch.multiple(
            build, PROJECT=self.project, DELIVERY=self.root, SPEC=self.spec
        )
        fixture.start()
        self.addCleanup(fixture.stop)

    def test_unrelated_parent_name_and_nonempty_confirmation(self):
        self.assertEqual(build.validate_directories(), self.root / "dist")
        tty = SimpleNamespace(isatty=lambda: True)
        with patch.object(build.sys, "stdin", tty):
            with (
                patch("builtins.input", return_value=" "),
                self.assertRaises(build.Cancelled),
            ):
                build.confirm("确认")
            with (
                patch("builtins.input", side_effect=EOFError),
                self.assertRaises(build.Cancelled),
            ):
                build.confirm("确认")
        self.assertFalse((self.root / "dist").exists())

    @unittest.skipIf(build.WINDOWS, "Windows 普通账户的符号链接能力因主机而异")
    def test_dist_link_to_external_dir_is_rejected(self):
        external = self.root.parent / "用户文件"
        external.mkdir()
        keep = external / "keep.txt"
        keep.write_text("keep", encoding="utf-8")
        (self.root / "dist").symlink_to(external, target_is_directory=True)
        with self.assertRaises(RuntimeError):
            build.validate_directories()
        self.assertEqual(keep.read_text(encoding="utf-8"), "keep")

    @unittest.skipIf(build.WINDOWS, "Windows 快捷入口使用 COM")
    def test_mac_relative_links_and_existing_file_protection(self):
        release = self.root / "dist/2026.12.10 01-02-03"
        release.mkdir(parents=True)
        app = release / f"{build.NAME}.app"
        app.mkdir()
        disk = release / f"{build.NAME}.dmg"
        disk.touch()
        conflict = self.root / disk.name
        conflict.write_text("keep", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            shortcuts.publish_shortcuts(self.root, [app, disk])
        self.assertFalse((self.root / app.name).exists())
        self.assertEqual(conflict.read_text(encoding="utf-8"), "keep")
        conflict.unlink()
        shortcuts.publish_shortcuts(self.root, [app, disk])
        self.assertEqual((self.root / app.name).readlink(), app.relative_to(self.root))
        shortcuts.clear_shortcuts(self.root)
        self.assertFalse((self.root / app.name).exists())
        self.assertTrue(app.exists())

    def test_concurrent_build_cannot_take_lock(self):
        with build.build_lock(), self.assertRaises(RuntimeError), build.build_lock():
            self.fail("another builder entered the critical section")
        with build.build_lock():
            pass

    def test_mac_signer_normalizes_an_explicit_certificate(self):
        name = "Apple Development: Build Fixture"
        fingerprint = "B" * 40
        result = SimpleNamespace(stdout=f'  1) {fingerprint} "{name}"\n')
        with (
            patch.object(build, "MAC", True),
            patch.dict(os.environ, {build.MAC_SIGNER_ENV: name}),
        ):
            with patch.object(build.subprocess, "run", return_value=result):
                build.check_mac_signer()
            self.assertEqual(os.environ[build.MAC_SIGNER_ENV], fingerprint)

    def test_mac_signer_rejects_an_ambiguous_name(self):
        name = "Apple Development: Build Fixture"
        output = f'  1) {"A" * 40} "{name}"\n  2) {"B" * 40} "{name}"\n'
        with (
            patch.object(build, "MAC", True),
            patch.dict(os.environ, {build.MAC_SIGNER_ENV: name}),
            patch.object(
                build.subprocess, "run", return_value=SimpleNamespace(stdout=output)
            ),
            self.assertRaises(RuntimeError),
        ):
            build.check_mac_signer()
        self.assertFalse((self.root / "dist").exists())


if __name__ == "__main__":
    unittest.main()
