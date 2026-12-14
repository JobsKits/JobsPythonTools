"""桌面程序发现与运行保护。Created by Jobs."""
import os
from pathlib import Path
import plistlib
import subprocess
import sys

import psutil

from .core import SwitchError


VSCODE_CLIENT = 'VS Code · Codex'
CLIENT_NAMES = {
    'codex', 'chatgpt', 'codexplusplus', 'codex++', 'codex-code-mode-host',
    'codex.exe', 'chatgpt.exe', 'codexplusplus.exe', 'codex-code-mode-host.exe',
}


def discover_apps():
    """按 Bundle ID 发现 macOS 官方应用；Windows 使用用户选择路径。"""
    found = []
    if sys.platform == 'darwin':
        for root in (Path('/Applications'), Path.home() / 'Applications'):
            for app in root.glob('*.app'):
                try:
                    info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
                    if info.get('CFBundleIdentifier') in ('com.openai.codex', 'com.openai.chat'):
                        found.append(app)
                except (OSError, ValueError):
                    pass
    elif sys.platform == 'win32':
        base = Path(os.environ.get('LOCALAPPDATA', str(Path.home())))
        for path in (base / 'Programs/Codex/Codex.exe', base / 'Programs/ChatGPT/ChatGPT.exe'):
            if path.is_file():
                found.append(path)
    return found


class ClientsRunning(SwitchError):
    """仅保留可展示的来源和 PID，不展示路径、命令行或环境。"""
    def __init__(self, clients):
        self.clients = clients
        pid, name = clients[0]
        super().__init__(f'检测到其它 Codex / CLI / IDE 后端仍在运行（PID {pid}：{name}）。请关闭该客户端后重试。')


def _client_name(info):
    executable = (info.get('exe') or '').replace('\\', '/').casefold()
    if any(f'/{folder}/extensions/openai.chatgpt-' in executable
           for folder in ('.vscode', '.vscode-insiders')):
        return VSCODE_CLIENT
    return info['name']


def require_stopped(*, excluding=()):
    """关闭前可排除已定位的桌面进程，写入前始终检查全部客户端。"""
    clients = []
    try:
        for process in psutil.process_iter(['pid', 'name', 'exe']):
            if process.info['pid'] == os.getpid():
                continue
            name = (process.info['name'] or '').lower()
            if name not in CLIENT_NAMES and not name.startswith('codex ('):
                continue
            label = _client_name(process.info)
            if label != VSCODE_CLIENT and process in excluding:
                continue
            clients.append((process.pid, label))
    except psutil.Error:
        raise SwitchError('无法可靠检查进程，停止切换。') from None
    if clients:
        raise ClientsRunning(clients)


def launch(path: Path):
    """通过系统启动所选桌面应用，macOS 沿用桌面语言偏好。"""
    if not path.exists():
        raise SwitchError('请选择实际存在的桌面应用。')
    suffix = path.suffix.lower()
    try:
        if sys.platform == 'darwin' and suffix == '.app':
            # open 会转发进程环境。让应用从系统和自身偏好读取语言。
            desktop_env = {
                name: value for name, value in os.environ.items()
                if name not in ('LANG', 'LANGUAGE', 'AppleLanguages', 'AppleLocale')
                and not name.startswith('LC_')
            }
            subprocess.run(
                ['/usr/bin/open', str(path.absolute())],
                env=desktop_env,
                check=True,
                timeout=15,
            )
            return
        if sys.platform == 'win32' and suffix == '.exe':
            subprocess.Popen([str(path)], cwd=path.parent)
            return
    except (OSError, subprocess.SubprocessError):
        raise SwitchError('无法启动所选桌面应用。') from None
    raise SwitchError('macOS 请选择 .app，Windows 请选择 .exe。')


def app_processes(path: Path):
    """按所选程序路径及其子进程定位，不误关浏览器扩展或其它应用。"""
    root = str(path.resolve())
    found = {}
    for process in psutil.process_iter(['pid', 'exe', 'name']):
        if process.pid == os.getpid() or process.pid in found:
            continue
        executable = process.info['exe']
        if not executable:
            continue
        value = str(Path(executable).resolve())
        if sys.platform == 'win32':
            matches = value.casefold() == root.casefold()
        else:
            matches = value.startswith(root + os.sep) if path.suffix == '.app' else value == root
        if matches:
            found[process.pid] = process
            try:
                for child in process.children(recursive=True):
                    if child.pid != os.getpid():
                        found[child.pid] = child
            except psutil.NoSuchProcess:
                pass
    return list(found.values())


def close_app(path: Path):
    """先正常退出，等待后清理目标程序残留；不触碰无关 Codex 客户端。"""
    processes = app_processes(path)
    # 确认框停留期间可能打开了新的客户端，退出桌面前重新核对。
    require_stopped(excluding=processes)
    if not processes:
        return
    if sys.platform == 'darwin':
        info = plistlib.loads((path / 'Contents/Info.plist').read_bytes())
        bundle = info.get('CFBundleIdentifier')
        if not bundle:
            raise SwitchError('所选应用没有 Bundle ID，无法正常退出。')
        script = 'on run argv\n tell application id (item 1 of argv) to quit\nend run'
        try:
            subprocess.run(['osascript', '-e', script, bundle], check=False, timeout=5,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            pass
    elif sys.platform == 'win32':
        env = dict(os.environ, JOBS_CLOSE_PIDS=','.join(str(p.pid) for p in processes))
        script = '$env:JOBS_CLOSE_PIDS.Split(",") | ForEach-Object { $p = Get-Process -Id ([int]$_) -ErrorAction SilentlyContinue; if ($p) { $null = $p.CloseMainWindow() } }'
        try:
            subprocess.run(['powershell.exe', '-NoProfile', '-Command', script], env=env,
                           check=False, timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            pass
    else:
        raise SwitchError('仅支持 Windows 和 macOS。')
    _, alive = psutil.wait_procs(processes, timeout=5)
    # 仅处理已定位的目标进程；psutil 会检查 PID 复用。
    for process in alive:
        try:
            process.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(alive, timeout=3)
    for process in alive:
        try:
            process.kill()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(alive, timeout=2)
    if alive or app_processes(path):
        raise SwitchError('所选桌面应用未能完全退出，未切换登录文件。')
