"""Execute the real macOS launchers with zsh and an inert Python recorder.

This regression suite exercises shell evaluation, not only ``zsh -n``.  It
never installs dependencies, launches the application, or performs a build.
The outer delivery folders are intentionally absent from an installed wheel;
that environment skips these source-delivery tests cleanly.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest


ENTRIES = {
    "【MacOS】启动网络拓扑.command": ["-m", "netscope.bootstrap"],
    "【MacOS】📦生成dmg.command": ["-m", "netscope.build", "macos"],
}


class MacLauncherExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zsh = shutil.which("zsh")
        if cls.zsh is None:
            raise unittest.SkipTest("zsh is unavailable; real shell execution requires zsh")
        delivery = Path(__file__).resolve().parents[2]
        sources = {name: delivery / name / name for name in ENTRIES}
        missing = [str(path) for path in sources.values() if not path.is_file()]
        if missing:
            raise unittest.SkipTest(
                "Outer launcher delivery is unavailable (normal for an installed wheel): "
                + ", ".join(missing)
            )
        # A single snapshot prevents another editor's mid-run changes from
        # making different scenarios execute different versions of a launcher.
        cls.source_bytes = {name: path.read_bytes() for name, path in sources.items()}
        cls.helper_bytes = (delivery / "bootstrap" / "native-posix.sh" / "native-posix.sh").read_bytes()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="jobs-launcher-execution-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.desktop = self.root / "Desktop"
        self.desktop.mkdir()
        self.delivery = self.desktop / "中文 空格 📦 网络工具" / "JobsNetScoper.py"
        self.source_root = self.delivery / "JobsNetScoper" / "src"
        self.marker = self.source_root / "netscope" / "bootstrap.py"
        self.marker.parent.mkdir(parents=True)
        self.marker.write_text("# Fixture only; this file is never imported.\n", encoding="utf-8")
        helper = self.delivery / "bootstrap" / "native-posix.sh" / "native-posix.sh"
        helper.parent.mkdir(parents=True)
        helper.write_bytes(self.helper_bytes)
        self.scripts = {}
        for name, content in self.source_bytes.items():
            path = self.delivery / name / name
            path.parent.mkdir()
            path.write_bytes(content)
            path.chmod(0o755)
            self.scripts[name] = path

        self.record_file = self.root / "python-calls.jsonl"
        recorder = self.root / "inert recorder.py"
        recorder.write_text(
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "record = {'argv': sys.argv[1:], 'cwd': os.getcwd(), "
            "'pythonpath': os.environ.get('PYTHONPATH', '')}\n"
            "with Path(os.environ['JOBSNETSCOPE_TEST_RECORD']).open('a', encoding='utf-8') as stream:\n"
            "    stream.write(json.dumps(record, ensure_ascii=False) + '\\n')\n"
            "if sys.argv[1:2] == ['-c']:\n"
            "    raise SystemExit(0)\n"
            "print('INERT_PYTHON_STUB: no application, install, or build was run')\n"
            "raise SystemExit(int(os.environ.get('JOBSNETSCOPE_TEST_EXIT', '0')))\n",
            encoding="utf-8",
        )
        bin_directory = self.root / "stub bin 中文"
        bin_directory.mkdir()
        python_stub = bin_directory / "python3"
        python_stub.write_text(
            "#!/bin/sh\nexec " + shlex.quote(sys.executable) + " "
            + shlex.quote(str(recorder)) + ' "$@"\n',
            encoding="utf-8",
        )
        python_stub.chmod(0o755)
        zdotdir = self.root / "empty-zdotdir"
        zdotdir.mkdir()
        self.environment = os.environ.copy()
        self.environment.update({
            "PATH": str(bin_directory) + os.pathsep + self.environment.get("PATH", ""),
            "ZDOTDIR": str(zdotdir),
            "JOBSNETSCOPE_TEST_RECORD": str(self.record_file),
            "JOBSNETSCOPE_TEST_EXIT": "0",
        })
        self.environment.pop("PYTHONPATH", None)
        # A stale parent configuration must not affect this inert recorder.
        self.environment.pop("PYTHONHOME", None)

    def run_entry(self, name, *, cwd, relative=False, entry=None, arguments=(),
                  function_argzero=None, existing_pythonpath=None, exit_code=0,
                  direct=False):
        self.record_file.unlink(missing_ok=True)
        path = self.scripts[name] if entry is None else entry
        invocation = os.path.relpath(path, cwd) if relative else str(path)
        if relative and not invocation.startswith("."):
            invocation = "./" + invocation
        environment = self.environment.copy()
        environment["JOBSNETSCOPE_TEST_EXIT"] = str(exit_code)
        if existing_pythonpath is not None:
            environment["PYTHONPATH"] = existing_pythonpath
        command = [] if direct else [self.zsh, "-f"]
        if not direct and function_argzero is not None:
            command.extend(["-o", "FUNCTION_ARGZERO" if function_argzero else "NO_FUNCTION_ARGZERO"])
        command.extend([invocation, *arguments])
        completed = subprocess.run(
            command, cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, encoding="utf-8", timeout=10,
        )
        calls = []
        if self.record_file.is_file():
            calls = [json.loads(line) for line in self.record_file.read_text(encoding="utf-8").splitlines()]
        return completed, calls

    def assert_forwarded(self, name, completed, calls, *, arguments=(),
                         existing_pythonpath=None, exit_code=0):
        self.assertEqual(completed.returncode, exit_code, completed.stdout + completed.stderr)
        self.assertIn("INERT_PYTHON_STUB", completed.stdout)
        self.assertEqual(len(calls), 2, calls)
        self.assertEqual(calls[0]["argv"][0], "-c")
        self.assertEqual(calls[1]["argv"], [*ENTRIES[name], *arguments])
        expected = str(self.source_root)
        if existing_pythonpath:
            expected += os.pathsep + existing_pythonpath
        self.assertEqual(calls[1]["pythonpath"], expected)

    def test_absolute_entry_from_desktop_uses_script_location(self):
        for name in ENTRIES:
            with self.subTest(entry=name):
                completed, calls = self.run_entry(name, cwd=self.desktop)
                self.assert_forwarded(name, completed, calls)

    def test_absolute_entry_from_delivery_root_uses_script_location(self):
        for name in ENTRIES:
            with self.subTest(entry=name):
                completed, calls = self.run_entry(name, cwd=self.delivery)
                self.assert_forwarded(name, completed, calls)

    def test_relative_entry_from_desktop_and_delivery_root(self):
        for name in ENTRIES:
            for cwd in (self.desktop, self.delivery):
                with self.subTest(entry=name, cwd=cwd.name):
                    completed, calls = self.run_entry(name, cwd=cwd, relative=True)
                    self.assert_forwarded(name, completed, calls)

    def test_entry_folder_accepts_absolute_and_relative_entry(self):
        for name in ENTRIES:
            for relative in (False, True):
                with self.subTest(entry=name, relative=relative):
                    completed, calls = self.run_entry(name, cwd=self.scripts[name].parent, relative=relative)
                    self.assert_forwarded(name, completed, calls)

    def test_function_argzero_on_and_off_do_not_change_root(self):
        for name in ENTRIES:
            for enabled in (True, False):
                with self.subTest(entry=name, function_argzero=enabled):
                    completed, calls = self.run_entry(name, cwd=self.desktop, function_argzero=enabled)
                    self.assert_forwarded(name, completed, calls)

    def test_desktop_symlink_resolves_to_complete_delivery(self):
        for index, name in enumerate(ENTRIES):
            alias = self.desktop / f"快捷入口 {index} 📦.command"
            alias.symlink_to(self.scripts[name])
            for relative in (False, True):
                with self.subTest(entry=name, relative=relative):
                    completed, calls = self.run_entry(name, cwd=self.desktop, entry=alias, relative=relative)
                    self.assert_forwarded(name, completed, calls)

    def test_relative_symlink_target_resolves_to_complete_delivery(self):
        for index, name in enumerate(ENTRIES):
            alias = self.desktop / f"相对快捷入口 {index} 📱.command"
            alias.symlink_to(os.path.relpath(self.scripts[name], alias.parent))
            with self.subTest(entry=name):
                completed, calls = self.run_entry(name, cwd=self.delivery, entry=alias)
                self.assert_forwarded(name, completed, calls)

    def test_existing_pythonpath_and_spaced_arguments_are_preserved(self):
        previous = str(self.root / "existing Python path 中文") + os.pathsep + str(self.root / "second path")
        arguments = ("argument with spaces 中文 📱", "--value", "literal 'quote' & $value", "")
        for name in ENTRIES:
            with self.subTest(entry=name):
                completed, calls = self.run_entry(
                    name, cwd=self.desktop, arguments=arguments, existing_pythonpath=previous,
                )
                self.assert_forwarded(name, completed, calls, arguments=arguments, existing_pythonpath=previous)

    def test_nonzero_python_exit_code_is_forwarded(self):
        for name in ENTRIES:
            with self.subTest(entry=name):
                completed, calls = self.run_entry(name, cwd=self.desktop, exit_code=7)
                self.assert_forwarded(name, completed, calls, exit_code=7)

    def test_missing_source_fails_before_python_and_reports_resolved_paths(self):
        self.marker.unlink()
        for name in ENTRIES:
            with self.subTest(entry=name):
                completed, calls = self.run_entry(name, cwd=self.desktop)
                self.assertEqual(completed.returncode, 1)
                self.assertEqual(calls, [], "Missing sources must stop before probing or running Python")
                self.assertIn(str(self.delivery), completed.stderr)
                self.assertIn(str(self.marker), completed.stderr)

    @unittest.skipUnless(Path("/bin/zsh").is_file(), "Direct .command execution requires its /bin/zsh shebang")
    def test_executable_shebang_entry_from_desktop(self):
        for name in ENTRIES:
            with self.subTest(entry=name):
                completed, calls = self.run_entry(name, cwd=self.desktop, direct=True)
                self.assert_forwarded(name, completed, calls)


if __name__ == "__main__":
    unittest.main()
