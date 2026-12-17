"""Native first-run recovery with fake download/uv commands and isolated caches."""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import venv

try:
    import pty
except ImportError:
    pty = None


DELIVERY = Path(__file__).resolve().parents[2]
POSIX = DELIVERY / "bootstrap/native-posix.sh/native-posix.sh"
WINDOWS = DELIVERY / "bootstrap/native-windows.ps1/native-windows.ps1"
WINDOWS_ENTRIES = {
    "【Windows】启动网络拓扑.bat": ("bootstrap", []),
    "【Windows】📦生成exe.bat": ("build", ["windows"]),
}


@unittest.skipUnless(POSIX.is_file() and pty is not None, "Native source delivery / POSIX PTY unavailable")
class NativeBootstrapTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="JobsNetScoper-native-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "中文 空格"
        self.root.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name in ("tar", "gzip", "tr", "od", "awk", "cat", "mkdir", "mktemp", "mv", "ln", "grep", "rm", "chmod", "date", "shasum", "sha256sum"):
            found = shutil.which(name)
            if found:
                (self.bin / name).symlink_to(found)
        self.write_executable(self.bin / "uname", "#!/bin/sh\ncase \"$1\" in -s) printf '%s\\n' \"${TEST_OS:-Linux}\" ;; -m) printf '%s\\n' \"${TEST_ARCH:-x86_64}\" ;; esac\n")
        self.write_executable(self.bin / "ldd", "#!/bin/sh\nprintf '%s\\n' 'GNU libc fixture'\n")
        self.write_executable(self.bin / "sw_vers", "#!/bin/sh\nprintf '%s\\n' \"${TEST_MACOS:-13.0}\"\n")
        self.records = self.root / "commands.jsonl"
        self.python_recorder = self.root / "fake-python.py"
        self.python_recorder.write_text(
            "import json,os,sys\nfrom pathlib import Path\n"
            "with open(os.environ['TEST_COMMAND_LOG'],'a',encoding='utf-8') as f: f.write(json.dumps({'tool':'python','args':sys.argv[1:],'approved':os.environ.get('JOBSNETSCOPE_INSTALL_APPROVED'),'uv':os.environ.get('JOBSNETSCOPE_UV'),'pythonpath':os.environ.get('PYTHONPATH')})+'\\n')\n"
            "if sys.argv[1:2]==['-c']:\n"
            " sys.version_info=tuple(map(int,os.environ.get('TEST_PYTHON_VERSION','3.13.0').split('.')))\n"
            " exec(sys.argv[2]); raise SystemExit(0)\n"
            "print('FAKE_MANAGER_OK')\nraise SystemExit(int(os.environ.get('TEST_MANAGER_EXIT','0')))\n",
            encoding="utf-8",
        )
        self.uv_recorder = self.root / "fake-uv.py"
        self.uv_recorder.write_text(
            "import json,os,sys\nfrom pathlib import Path\n"
            "with open(os.environ['TEST_COMMAND_LOG'],'a',encoding='utf-8') as f: f.write(json.dumps({'tool':'uv','args':sys.argv[1:]})+'\\n')\n"
            "a=sys.argv[1:]\n"
            "if a==['--version']: print('uv 0.13.10 (fixture)'); raise SystemExit(0)\n"
            "if a==['python','install','--help']: print('--no-bin --no-registry'); raise SystemExit(0)\n"
            "if a[:2]==['python','install']:\n"
            " if os.environ.get('TEST_UV_FAIL'): print('synthetic DNS resolution failed',file=sys.stderr); raise SystemExit(47)\n"
            " target=Path(a[a.index('--install-dir')+1])/'cpython-3.13-test'/'bin'/'python3.13'\n"
            " target.parent.mkdir(parents=True,exist_ok=True)\n"
            " target.write_text(os.environ['TEST_PYTHON_WRAPPER']); target.chmod(0o700)\n"
            " raise SystemExit(0)\n"
            "if a[:2]==['python','find']:\n"
            " print(os.environ.get('TEST_OUTSIDE_PYTHON') or str(Path(os.environ['UV_PYTHON_INSTALL_DIR'])/'cpython-3.13-test'/'bin'/'python3.13')); raise SystemExit(0)\n"
            "raise SystemExit(99)\n",
            encoding="utf-8",
        )
        self.archive = self.root / "release.tar.gz"
        self.make_archive()
        downloader = self.root / "fake-curl.py"
        downloader.write_text(
            "import hashlib,json,os,shutil,sys\nfrom pathlib import Path\n"
            "a=sys.argv[1:]; url=a[-1]; output=Path(a[a.index('--output')+1])\n"
            "with open(os.environ['TEST_COMMAND_LOG'],'a',encoding='utf-8') as f: f.write(json.dumps({'tool':'curl','args':a})+'\\n')\n"
            "if os.environ.get('TEST_CURL_FAIL'): print('curl: (60) SSL certificate problem: fixture issuer',file=sys.stderr); raise SystemExit(60)\n"
            "if url.endswith('/cdn-cgi/trace'): print(os.environ.get('TEST_TRACE','loc=US')); raise SystemExit(0)\n"
            "if url.endswith('/releases/latest'): print('https://github.com/astral-sh/uv/releases/tag/' + os.environ.get('TEST_TAG','0.13.10'),end=''); raise SystemExit(0)\n"
            "source=Path(os.environ['TEST_ARCHIVE'])\n"
            "if '--range' in a:\n"
            " sample=source.read_bytes()[:65536]; output.write_bytes(sample)\n"
            " Path(a[a.index('--dump-header')+1]).write_text(f'HTTP/2 206\\ncontent-range: bytes 0-65535/{source.stat().st_size}\\n')\n"
            " print('206 65536 0.1 450000'); raise SystemExit(0)\n"
            "if url.endswith('.sha256'):\n"
            " digest='0'*64 if os.environ.get('TEST_BAD_SHA') else hashlib.sha256(source.read_bytes()).hexdigest()\n"
            " output.write_text(digest+'  release.tar.gz\\n')\n"
            "elif os.environ.get('TEST_BAD_MIRROR') and '.cn/' in url: output.write_bytes(b'wrong archive')\n"
            "elif os.environ.get('TEST_SLOW') and '--http1.1' not in a: raise SystemExit(28)\n"
            "elif os.environ.get('TEST_CANCEL'): raise SystemExit(130)\n"
            "else: shutil.copyfile(source,output)\n",
            encoding="utf-8",
        )
        self.write_executable(self.bin / "curl", self.wrapper(downloader))
        self.env = os.environ.copy()
        self.env.update({"HOME": str(self.root), "JOBS_DOWNLOAD_REGION": "US", "PATH": str(self.bin), "XDG_CACHE_HOME": str(self.root / "cache"),
                         "TEST_COMMAND_LOG": str(self.records), "TEST_ARCHIVE": str(self.archive),
                         "TEST_PYTHON_WRAPPER": self.wrapper(self.python_recorder), "TERM": "dumb"})
        for key in ("PYTHONPATH", "PYTHONHOME", "JOBSNETSCOPE_INSTALL_APPROVED", "JOBSNETSCOPE_UV"):
            self.env.pop(key, None)

    @staticmethod
    def write_executable(path, contents):
        path.write_text(contents, encoding="utf-8")
        path.chmod(0o755)

    @staticmethod
    def wrapper(script):
        return "#!/bin/sh\nexec " + shlex.quote(sys.executable) + " " + shlex.quote(str(script)) + ' "$@"\n'

    def make_archive(self, member="uv-x86_64-unknown-linux-gnu/uv"):
        payload = self.wrapper(self.uv_recorder).encode()
        with tarfile.open(self.archive, "w:gz") as archive:
            info = tarfile.TarInfo(member)
            info.size, info.mode = len(payload), 0o755
            archive.addfile(info, io.BytesIO(payload))
            padding = tarfile.TarInfo("fixture-sample")
            padding.size = 70000
            archive.addfile(padding, io.BytesIO(os.urandom(padding.size)))

    def calls(self, tool=None):
        lines = [json.loads(line) for line in self.records.read_text().splitlines()] if self.records.exists() else []
        return [line for line in lines if tool is None or line["tool"] == tool]

    def run_helper(self, *, answer=None, environment=None, body=None, shell="/bin/sh"):
        body = body or '. "$1"; jobsnetscope_find_python || jobsnetscope_install_python || exit $?; "$PYTHON_BIN" -m netscope.bootstrap gui --demo'
        command = [shell, "-c", body, "native-fixture", str(POSIX)]
        env = {**self.env, **(environment or {})}
        if answer is None:
            return subprocess.run(command, env=env, cwd=self.root, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, encoding="utf-8", timeout=10)
        master, slave = pty.openpty()
        try:
            process = subprocess.Popen(command, env=env, cwd=self.root, stdin=slave,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            os.close(slave)
            slave = None
            os.write(master, answer.encode())
            stdout, stderr = process.communicate(timeout=10)
            return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        finally:
            if slave is not None:
                os.close(slave)
            os.close(master)

    def test_python_315_is_forwarded_without_uv_or_install_prompt(self):
        self.write_executable(self.bin / "python3", self.wrapper(self.python_recorder))
        result = self.run_helper(environment={"TEST_PYTHON_VERSION": "3.15.0"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("FAKE_MANAGER_OK", result.stdout)
        self.assertEqual(self.calls("curl"), [])
        self.assertEqual(self.calls("uv"), [])
        self.assertNotIn("直接回车安装", result.stderr)
        self.assertFalse((self.root / "cache").exists())

    def test_missing_python_requires_interactive_confirmation(self):
        result = self.run_helper()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("没有交互终端", result.stderr)
        self.assertEqual(self.calls(), [])
        self.assertFalse((self.root / "cache").exists())

    def test_whitespace_cancels_before_download_or_cache_creation(self):
        result = self.run_helper(answer=" \n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("安装已取消", result.stderr)
        self.assertEqual(self.calls(), [])
        self.assertFalse((self.root / "cache").exists())

    def test_verified_native_recovery_installs_privately_then_hands_off_once(self):
        result = self.run_helper(answer="\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("FAKE_MANAGER_OK", result.stdout)
        urls = [call["args"][-1] for call in self.calls("curl")]
        self.assertEqual(3, len(urls))
        self.assertTrue(urls[0].endswith("/releases/latest"))
        self.assertIn("/download/0.13.10/", urls[1])
        self.assertEqual(urls[2] + ".sha256", urls[1])
        self.assertIn("--speed-limit", self.calls("curl")[-1]["args"])
        install = next(call["args"] for call in self.calls("uv") if call["args"][:3] == ["python", "install", "3.13"])
        self.assertIn("--no-bin", install)
        self.assertIn("--no-config", install)
        self.assertIn(str(self.root / "cache/JobsNetScoper/Python"), install)
        find = next(call["args"] for call in self.calls("uv") if call["args"][:2] == ["python", "find"])
        self.assertIn("--system", find)
        self.assertIn("--no-project", find)
        self.assertIn("--no-python-downloads", find)
        launch = self.calls("python")[-1]
        self.assertEqual(launch["approved"], "1")
        self.assertTrue(launch["uv"].endswith("/uv/0.13.10/uv"))
        self.assertEqual(result.stderr.count("直接回车安装"), 1)
        self.assertFalse(list((self.root / "cache/JobsNetScoper").glob(".native-bootstrap.*")))

    def test_existing_managed_python_is_reused_without_a_second_download(self):
        self.assertEqual(self.run_helper(answer="\n").returncode, 0)
        self.records.unlink()
        result = self.run_helper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls("curl"), [])
        self.assertNotIn("直接回车安装", result.stderr)

    def test_mainland_mirror_uses_official_hash_then_falls_back_on_bad_data(self):
        result = self.run_helper(answer="\n", environment={"JOBS_DOWNLOAD_REGION": "", "TEST_TRACE": "loc=CN",
                                                          "TEST_BAD_MIRROR": "1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        urls = [c["args"][-1] for c in self.calls("curl")]
        self.assertTrue(urls[1].startswith("https://github.com/") and urls[1].endswith(".sha256"))
        self.assertEqual(2, len([url for url in urls if ".sdu.edu.cn/" in url]))
        self.assertEqual(urls[-1] + ".sha256", urls[1])

    def test_unknown_region_slow_transfer_changes_transport_without_mainland(self):
        result = self.run_helper(answer="\n", environment={"JOBS_DOWNLOAD_REGION": "", "TEST_TRACE": "loc=CN\nloc=HK",
                                                          "TEST_SLOW": "1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(".cn/" in call["args"][-1] for call in self.calls("curl")))
        self.assertIn("--http1.1", self.calls("curl")[-1]["args"])

    def test_cancelled_transfer_does_not_retry(self):
        result = self.run_helper(answer="\n", environment={"TEST_CANCEL": "1"})
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(3, len(self.calls("curl")))
        self.assertEqual([], self.calls("uv"))

    def test_checksum_mismatch_never_executes_uv(self):
        result = self.run_helper(answer="\n", environment={"TEST_BAD_SHA": "1"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA-256 不匹配", result.stderr)
        self.assertEqual(self.calls("uv"), [])
        self.assertNotIn("FAKE_MANAGER_OK", result.stdout)

    def test_tls_failure_keeps_concrete_reason_and_does_not_continue(self):
        result = self.run_helper(answer="\n", environment={"TEST_CURL_FAIL": "1"})
        self.assertEqual(result.returncode, 60)
        self.assertIn("SSL certificate problem", result.stderr)
        self.assertIn("日志", result.stderr)
        self.assertEqual(self.calls("uv"), [])

    def test_archive_without_known_member_is_rejected(self):
        self.make_archive("unrelated/uv")
        result = self.run_helper(answer="\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("已知 uv 可执行文件", result.stderr)
        self.assertEqual(self.calls("uv"), [])

    def test_uv_failure_is_propagated_without_a_manager_launch(self):
        result = self.run_helper(answer="\n", environment={"TEST_UV_FAIL": "1"})
        self.assertEqual(result.returncode, 47)
        self.assertIn("synthetic DNS resolution failed", result.stderr)
        self.assertNotIn("FAKE_MANAGER_OK", result.stdout)

    def test_installer_cannot_return_an_interpreter_outside_application_cache(self):
        result = self.run_helper(answer="\n", environment={"TEST_OUTSIDE_PYTHON": sys.executable})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("应用缓存之外", result.stderr)
        self.assertNotIn("FAKE_MANAGER_OK", result.stdout)

    def test_unsupported_architecture_stops_before_confirmation_or_download(self):
        result = self.run_helper(environment={"TEST_ARCH": "mips64"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("不支持 CPU", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_macos_12_is_rejected_before_native_installation(self):
        body = '. "$1"; jobsnetscope_install_python'
        result = self.run_helper(body=body, environment={"TEST_OS": "Darwin", "TEST_MACOS": "12.7", "TEST_ARCH": "arm64"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("macOS 13+", result.stderr)
        self.assertEqual(self.calls(), [])

    @unittest.skipUnless(shutil.which("zsh"), "zsh unavailable")
    def test_source_library_native_recovery_also_works_under_zsh(self):
        result = self.run_helper(answer="\n", shell=shutil.which("zsh"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("FAKE_MANAGER_OK", result.stdout)


@unittest.skipUnless(WINDOWS.is_file(), "Outer native Windows delivery unavailable")
class WindowsNativeStaticTests(unittest.TestCase):
    def test_known_archive_member_hash_tls_and_private_install_contract(self):
        source = WINDOWS.read_text(encoding="utf-8-sig")
        for token in ("releases/latest", "tag_name", "Get-FileHash", "SHA256", "Invoke-WebRequest", "--no-registry", "--no-bin", "-0p", "PYTHON_MANAGER_AUTOMATIC_INSTALL", "ExtractToFile"):
            self.assertIn(token, source)
        self.assertNotIn("Invoke-Expression", source)
        self.assertNotIn("SkipCertificateCheck", source)
        self.assertNotIn("Set-ExecutionPolicy", source)
        self.assertNotIn("Expand-Archive", source)
        self.assertIn("$entries.Count -ne 1", source)
        self.assertIn("[Console]::IsInputRedirected", source)
        self.assertIn("$answer.Length -ne 0", source)

    def test_bat_uses_existing_python_before_process_scoped_powershell(self):
        for name in WINDOWS_ENTRIES:
            with self.subTest(entry=name):
                data = (DELIVERY / name / name).read_bytes()
                source = data.decode("ascii")
                self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
                self.assertLess(source.index("where python.exe"), source.index(":native_repair"))
                self.assertLess(source.index("py -0p"), source.index(":native_repair"))
                self.assertIn("goto python_ready", source)
                invocation = '"%JOBSNETSCOPE_POWERSHELL%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%JOBSNETSCOPE_NATIVE_HELPER%" -OutputFile "%JOBSNETSCOPE_RECEIPT%"'
                self.assertEqual(source.count("-ExecutionPolicy"), 1)
                self.assertIn(invocation + '\r\nset "JOBSNETSCOPE_EXIT=%ERRORLEVEL%"', source)
                self.assertNotIn("Set-ExecutionPolicy", source)
                self.assertNotIn("-EncodedCommand", source)
                self.assertNotIn("where powershell.exe", source)
                self.assertIn(r"%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe", source)
                self.assertIn(r"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe", source)
                self.assertIn('if not exist "%JOBSNETSCOPE_POWERSHELL%" goto powershell_error', source)
                receipt = 'set /p "PYTHON_BIN="<"%JOBSNETSCOPE_RECEIPT%"'
                self.assertIn("chcp 65001", source[source.index(invocation):source.index(receipt)])
                self.assertIn('in (\'chcp\')', source)
                self.assertIn(":finish\r\ncall :restore_codepage", source)
                self.assertIn(":path_error\r\ncall :restore_codepage", source)
                self.assertIn("chcp %JOBSNETSCOPE_ORIGINAL_CP%", source)
                self.assertIn("set \"JOBSNETSCOPE_RECEIPT=\"", source)
                self.assertIn("if not defined JOBSNETSCOPE_RECEIPT goto finish", source)
                self.assertIn("if /i not", source)
                self.assertIn("setlocal DisableDelayedExpansion", source)

    def test_windows_powershell_51_preserves_source_and_receipt_encodings(self):
        data = WINDOWS.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        source = data.decode("utf-8-sig")
        self.assertIn("#Requires -Version 5.1", source)
        self.assertIn("json.dumps(dict(executable=sys.executable))", source)
        self.assertIn("ConvertFrom-Json -InputObject $lines[0]", source)
        self.assertIn("New-Object Text.UTF8Encoding($false)", source)
        self.assertNotIn(">>$log", source.lower())
        self.assertEqual(source.count("-Encoding UTF8 -Append"), 4)


@unittest.skipUnless(sys.platform == "win32" and WINDOWS.is_file(), "Windows PowerShell 5.1 and cmd required")
class WindowsBatchRuntimeTests(unittest.TestCase):
    def test_cold_wrappers_preserve_unicode_paths_arguments_and_exit_codes(self):
        system_dir = Path(os.environ["SystemRoot"]) / "System32"
        powershell = system_dir / "WindowsPowerShell/v1.0/powershell.exe"
        policy = subprocess.run([str(powershell), "-NoLogo", "-NoProfile", "-Command",
                                 "Get-ExecutionPolicy -Scope MachinePolicy; Get-ExecutionPolicy -Scope UserPolicy"],
                                capture_output=True, check=True, timeout=25)
        if policy.stdout.split() != [b"Undefined", b"Undefined"]:
            self.skipTest("MachinePolicy or UserPolicy applies on this Windows host")
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "中文 & ! 路径"
            fixture.mkdir()
            runtime = fixture / "解释器"
            venv.EnvBuilder(with_pip=False).create(runtime)
            module_dir = fixture / "JobsNetScoper/src/netscope"
            module_dir.mkdir(parents=True)
            helper = fixture / "bootstrap/native-windows.ps1/native-windows.ps1"
            helper.parent.mkdir(parents=True)
            helper.write_text(
                """#Requires -Version 5.1
param([string]$OutputFile)
if ($env:FIXTURE_HELPER_EXIT -ne '0') { exit ([int]$env:FIXTURE_HELPER_EXIT) }
if ((Get-ExecutionPolicy -Scope Process) -ne 'Bypass') { exit 24 }
[IO.File]::WriteAllText($OutputFile, $env:FIXTURE_PYTHON + [Environment]::NewLine, (New-Object Text.UTF8Encoding($false)))
""", encoding="utf-8-sig", newline="\r\n")
            trace = Path(directory) / "trace.json"
            codepage = Path(directory) / "codepage.txt"
            driver = Path(directory) / "run-fixture.cmd"
            driver.write_bytes(b"""@echo off
setlocal DisableDelayedExpansion
chcp 437 >nul
call "%FIXTURE_BAT_ENTRY%" --fixture "%FIXTURE_ARGUMENT%"
set "FIXTURE_RESULT=%ERRORLEVEL%"
for /f "tokens=2 delims=:" %%C in ('chcp') do >"%FIXTURE_CODEPAGE%" echo %%C
exit /b %FIXTURE_RESULT%
""".replace(b"\n", b"\r\n"))
            native_env = {
                **os.environ, "PATH": str(system_dir), "TEMP": str(fixture),
                "JOBSNETSCOPE_NO_PAUSE": "1", "FIXTURE_TRACE": str(trace),
                "FIXTURE_PYTHON": str(runtime / "Scripts/python.exe"),
                "FIXTURE_ARGUMENT": "参数 42", "FIXTURE_CODEPAGE": str(codepage),
            }
            cmd = system_dir / "cmd.exe"
            for name, (module, initial_args) in WINDOWS_ENTRIES.items():
                with self.subTest(entry=name):
                    (module_dir / (module + ".py")).write_text(
                        "import json, os, sys\nfrom pathlib import Path\n"
                        "Path(os.environ['FIXTURE_TRACE']).write_text(json.dumps(sys.argv[1:]), encoding='utf-8')\n"
                        "raise SystemExit(int(os.environ['FIXTURE_PYTHON_EXIT']))\n",
                        encoding="utf-8",
                    )
                    entry = fixture / name / name
                    entry.parent.mkdir()
                    shutil.copyfile(DELIVERY / name / name, entry)
                    command = f'"{cmd}" /d /s /c ""{driver}""'
                    for helper_code, python_code in ((0, 0), (0, 19), (17, 0)):
                        trace.unlink(missing_ok=True)
                        codepage.unlink(missing_ok=True)
                        env = dict(native_env, FIXTURE_HELPER_EXIT=str(helper_code),
                                   FIXTURE_PYTHON_EXIT=str(python_code), FIXTURE_BAT_ENTRY=str(entry))
                        result = subprocess.run(command, cwd=directory, env=env, stdin=subprocess.DEVNULL,
                                                capture_output=True, timeout=25,
                                                creationflags=subprocess.CREATE_NEW_CONSOLE)
                        self.assertEqual(result.returncode, helper_code or python_code, result.stderr)
                        self.assertEqual(codepage.read_bytes().strip(), b"437")
                        self.assertFalse(list(fixture.glob("JobsNetScoper-bootstrap-*")))
                        if helper_code:
                            self.assertFalse(trace.exists())
                            self.assertIn(b"Native bootstrap stopped", result.stderr)
                        else:
                            self.assertEqual(json.loads(trace.read_text(encoding="utf-8")),
                                             [*initial_args, "--fixture", "参数 42"])


if __name__ == "__main__":
    unittest.main()
