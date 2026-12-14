"""自动退出流程只使用模拟进程，不关闭开发宿主。"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from jobs_codex_account_switcher import platforms
from jobs_codex_account_switcher.app import SwitchWorker
from jobs_codex_account_switcher.core import SwitchError


class ProcessSwitchTests(unittest.TestCase):
    def test_unrelated_names_do_not_block(self):
        processes = [SimpleNamespace(pid=123, info={'pid': 123, 'name': name})
                     for name in ('ChatGPT for Chrome', 'Codex Computer Use')]
        with patch.object(platforms.psutil, 'process_iter', return_value=processes):
            platforms.require_stopped()

    def test_cli_blocks_with_pid(self):
        process = SimpleNamespace(pid=123, info={'pid': 123, 'name': 'codex'})
        with patch.object(platforms.psutil, 'process_iter', return_value=[process]):
            with self.assertRaisesRegex(SwitchError, 'PID 123'):
                platforms.require_stopped()

    def test_preflight_excludes_selected_processes_only_and_guard_remains_strict(self):
        desktop = SimpleNamespace(pid=101, info={'pid': 101, 'name': 'ChatGPT'})
        child = SimpleNamespace(pid=102, info={'pid': 102, 'name': 'codex'})
        other = SimpleNamespace(pid=103, info={'pid': 103, 'name': 'codex'})
        target = [desktop, child]
        with patch.object(platforms.psutil, 'process_iter', return_value=target) as scan:
            platforms.require_stopped(excluding=target)
            with self.assertRaisesRegex(SwitchError, 'PID 101'):
                platforms.require_stopped()
            scan.return_value = target + [other]
            with self.assertRaises(platforms.ClientsRunning) as raised:
                platforms.require_stopped(excluding=target)
            self.assertEqual(raised.exception.clients, [(103, 'codex')])

    def test_vscode_paths_identify_backend_without_disclosing_paths(self):
        for executable in (
            '/home/example/.vscode/extensions/openai.chatgpt-1.2/bin/macos-aarch64/codex',
            r'C:\Users\example\.vscode\extensions\openai.chatgpt-1.2\bin\windows-x64\codex.exe',
        ):
            name = 'codex.exe' if executable.endswith('.exe') else 'codex'
            ide = SimpleNamespace(pid=201, info={'pid': 201, 'name': name, 'exe': executable})
            cli = SimpleNamespace(pid=202, info={'pid': 202, 'name': 'codex', 'exe': None})
            with self.subTest(path=executable), patch.object(
                platforms.psutil, 'process_iter', return_value=[ide, cli]
            ), self.assertRaises(platforms.ClientsRunning) as raised:
                platforms.require_stopped()
            self.assertEqual(raised.exception.clients, [(201, 'VS Code · Codex'), (202, 'codex')])
            self.assertNotIn('example', str(raised.exception))

    def test_new_client_at_close_blocks_before_quit_even_if_desktop_is_absent(self):
        desktop = Mock(pid=111, info={'pid': 111, 'name': 'ChatGPT'})
        cli = Mock(pid=222, info={'pid': 222, 'name': 'codex'})
        for targets in ([desktop], []):
            with (
                self.subTest(running=bool(targets)),
                patch.object(platforms, 'app_processes', return_value=targets),
                patch.object(platforms.psutil, 'process_iter', return_value=targets + [cli]),
                patch.object(platforms.subprocess, 'run') as run,
                self.assertRaisesRegex(platforms.ClientsRunning, 'PID 222'),
            ):
                platforms.close_app(Path('Example.app'))
            run.assert_not_called()
            desktop.terminate.assert_not_called()
            desktop.kill.assert_not_called()
            cli.terminate.assert_not_called()
            cli.kill.assert_not_called()

    def test_process_scan_error_stops_before_quit(self):
        with (
            patch.object(platforms, 'app_processes', return_value=[]),
            patch.object(platforms.psutil, 'process_iter', side_effect=platforms.psutil.AccessDenied()),
            self.assertRaisesRegex(SwitchError, '无法可靠检查进程'),
        ):
            platforms.close_app(Path('Example.app'))

    def test_worker_order(self):
        order = []
        engine = Mock()
        engine.switch.side_effect = lambda key: order.append('switch')
        worker = SwitchWorker(engine, 'target', Path('/Applications/ChatGPT.app'), None)
        with patch('jobs_codex_account_switcher.app.close_app', side_effect=lambda path: order.append('close')), patch('jobs_codex_account_switcher.app.launch', side_effect=lambda path: order.append('launch')):
            worker.run()
        self.assertEqual(order, ['close', 'switch', 'launch'])

    def test_failed_close_never_writes_or_launches(self):
        engine = Mock()
        worker = SwitchWorker(engine, 'target', Path('/Applications/ChatGPT.app'), None)
        with patch('jobs_codex_account_switcher.app.close_app', side_effect=SwitchError('still running')), patch('jobs_codex_account_switcher.app.launch') as launch:
            worker.run()
        engine.switch.assert_not_called()
        launch.assert_not_called()

    def test_macos_launch_opens_bundle_with_desktop_language_preferences(self):
        caller_env = {
            'LANG': 'en_US.UTF-8',
            'LANGUAGE': 'en',
            'LC_ALL': 'C',
            'LC_MESSAGES': 'C',
            'AppleLanguages': '(en)',
            'AppleLocale': 'en_US',
            'CODEX_HOME': '/test/custom-codex',
        }
        with tempfile.TemporaryDirectory() as folder:
            app_path = Path(folder) / '测试 App.app'
            app_path.mkdir()
            with (
                patch.object(platforms.sys, 'platform', 'darwin'),
                patch.dict(os.environ, caller_env, clear=True),
                patch.object(platforms.subprocess, 'run') as run,
            ):
                platforms.launch(app_path)
                self.assertEqual(dict(os.environ), caller_env)

        run.assert_called_once_with(
            ['/usr/bin/open', str(app_path)],
            env={'CODEX_HOME': '/test/custom-codex'},
            check=True,
            timeout=15,
        )

    def test_launch_error_becomes_actionable_message(self):
        with tempfile.TemporaryDirectory() as folder:
            app_path = Path(folder) / 'Demo.app'
            app_path.mkdir()
            with (
                patch.object(platforms.sys, 'platform', 'darwin'),
                patch.object(
                    platforms.subprocess,
                    'run',
                    side_effect=subprocess.CalledProcessError(1, 'open'),
                ),
                self.assertRaisesRegex(SwitchError, '无法启动所选桌面应用'),
            ):
                platforms.launch(app_path)
