"""Source/PYZ and package entries must bootstrap once and bypass it when ready.

Only the routing files execute. Their CLI/bootstrap targets are inert modules,
so these checks cannot discover environments, install packages, or open a GUI.
"""
from __future__ import annotations

import os
from pathlib import Path
import runpy
import sys
from types import ModuleType
import unittest
from unittest import mock

import netscope


class EntryPointContract:
    """Shared behavioral cases, collected only through the two TestCase classes."""

    entry_kind: str

    @classmethod
    def setUpClass(cls):
        package = Path(netscope.__file__).resolve().parent
        cls.source_entry = package.parent / "__main__.py"
        if cls.entry_kind == "source" and not (
            cls.source_entry.is_file() and (package.parent.parent / "pyproject.toml").is_file()
        ):
            raise unittest.SkipTest("Top-level source/PYZ entry is absent from an installed wheel")

    def execute_entry(self, *, ready, frozen, expected):
        arguments = ["gui", "--demo", "--screenshot", "中文 输出 📦/preview.png"]
        calls = []
        result_code = 17

        def record(target):
            def invoke():
                calls.append((target, list(sys.argv[1:]), sys.executable))
                return result_code
            return invoke

        bootstrap = ModuleType("netscope.bootstrap")
        bootstrap.main = mock.Mock(side_effect=record("bootstrap"))
        cli = ModuleType("netscope.cli")
        cli.main = mock.Mock(side_effect=record("cli"))
        executable = "/fixture/JobsNetScoper.app/Contents/MacOS/JobsNetScoper" if frozen else sys.executable
        with mock.patch.dict(sys.modules, {"netscope.bootstrap": bootstrap, "netscope.cli": cli}), \
             mock.patch.dict(os.environ), \
             mock.patch.object(sys, "frozen", frozen, create=True), \
             mock.patch.object(sys, "executable", executable), \
             mock.patch.object(sys, "argv", ["jobs-entry", *arguments]), \
             mock.patch("subprocess.run", side_effect=AssertionError("Entry routing must not invoke an interpreter")), \
             mock.patch("subprocess.Popen", side_effect=AssertionError("Entry routing must not launch another process")):
            if ready is None:
                os.environ.pop("JOBSNETSCOPE_ENV_READY", None)
            else:
                os.environ["JOBSNETSCOPE_ENV_READY"] = ready
            with self.assertRaises(SystemExit) as exited:
                if self.entry_kind == "source":
                    runpy.run_path(str(self.source_entry), run_name="__main__")
                else:
                    runpy.run_module("netscope", run_name="__main__", alter_sys=True)
            self.assertEqual(exited.exception.code, result_code)
            self.assertEqual(calls, [(expected, arguments, executable)])
        chosen = bootstrap.main if expected == "bootstrap" else cli.main
        other = cli.main if expected == "bootstrap" else bootstrap.main
        chosen.assert_called_once_with()
        other.assert_not_called()

    def test_unprepared_entry_routes_to_bootstrap_once(self):
        for ready in (None, "0", "true"):
            with self.subTest(ready=ready):
                self.execute_entry(ready=ready, frozen=False, expected="bootstrap")

    def test_prepared_child_routes_directly_to_cli_without_rebootstrapping(self):
        self.execute_entry(ready="1", frozen=False, expected="cli")

    def test_frozen_executable_routes_to_cli_and_is_never_used_as_python(self):
        for ready in (None, "0", "1"):
            with self.subTest(ready=ready):
                self.execute_entry(ready=ready, frozen=True, expected="cli")


class SourceEntryPointTests(EntryPointContract, unittest.TestCase):
    entry_kind = "source"


class PackageEntryPointTests(EntryPointContract, unittest.TestCase):
    entry_kind = "package"


if __name__ == "__main__":
    unittest.main()
