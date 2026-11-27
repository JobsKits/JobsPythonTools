"""Read-only capture preflight and opt-in, narrowly scoped macOS BPF repair.

No function runs the GUI or a Python script as root.  ``check_capture_access``
never attaches a BPF descriptor to an interface and never reads packets.
``repair_macos_bpf_access`` is an explicit user action, not startup behaviour:
macOS authorizes a fixed shell program which grants the current account access
to existing root-owned BPF character devices until they are recreated/rebooted.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import errno
import os
import re
import shlex
import stat
import subprocess
import sys
from typing import Any


WIRESHARK_MACOS_HELP = "https://www.wireshark.org/docs/wsug_html_chunked/ChBuildInstallOSXInstall.html"
_BPF_COUNT = 256  # Scapy's native BSD backend tries /dev/bpf0 through bpf255.
_BPF_PATH = re.compile(r"/dev/bpf[0-9]+\b")
_AUTH_CANCELLED = re.compile(r"\(-128\)(?:\s|$)")


@dataclass(frozen=True)
class CaptureAccess:
    """A permission check, not a promise that a driver will capture traffic."""

    platform: str
    status: str  # ready / permission_required / unavailable / unknown
    detail: str
    can_repair: bool = False
    device: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CaptureRepairResult:
    status: str  # repaired / cancelled / failed / unsupported
    detail: str
    access: CaptureAccess

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _platform() -> str:
    if sys.platform == "darwin":
        return "macos"
    if sys.platform == "win32":
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    return sys.platform


def _clean(value: Any, limit: int = 600) -> str:
    return " ".join(str(value).split())[:limit]


def _can_authorize() -> bool:
    return sys.platform == "darwin" and 0 < os.getuid() <= 2_147_483_647


def _permission_status(device: str = "") -> CaptureAccess:
    return CaptureAccess(
        "macos", "permission_required",
        f"macOS 未授予当前账户抓包设备 {device or '/dev/bpf*'} 的读写权限。"
        "普通扫描和离线抓包导入仍可使用。",
        _can_authorize(), device,
    )


def check_capture_access() -> CaptureAccess:
    """Check macOS's actual BPF open permission without sniffing or sending.

    On other platforms this returns ``unknown``: package/administrator presence
    does not prove that an Npcap or Linux capture socket can be opened.  The live
    capture backend remains authoritative and preserves its actual error.
    """
    platform_name = _platform()
    if platform_name == "windows":
        return CaptureAccess(platform_name, "unknown",
                             "Windows 抓包权限未实测；需由实际 Npcap 接口验证驱动及访问权限。")
    if platform_name == "linux":
        return CaptureAccess(platform_name, "unknown",
                             "Linux 抓包权限未实测；实际抓包还受 CAP_NET_RAW、容器及系统策略影响。")
    if platform_name != "macos":
        return CaptureAccess(platform_name, "unknown", "此平台抓包权限未实测。")

    existing = False
    last_error = ""
    for number in range(_BPF_COUNT):
        device = f"/dev/bpf{number}"
        try:
            info = os.lstat(device)
        except FileNotFoundError:
            continue
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM):
                return _permission_status(device)
            last_error = _clean(exc)
            continue
        # Never follow links or open regular files that happen to have this name.
        if not stat.S_ISCHR(info.st_mode):
            continue
        existing = True
        descriptor = None
        try:
            descriptor = os.open(device, os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
                                 | getattr(os, "O_CLOEXEC", 0))
            opened = os.fstat(descriptor)
            if not stat.S_ISCHR(opened.st_mode) or opened.st_rdev != info.st_rdev:
                return CaptureAccess("macos", "unavailable", "抓包设备在检查期间发生变化，请重试。", device=device)
            return CaptureAccess("macos", "ready",
                                 f"当前账户可以打开 {device}；已立即关闭测试句柄，尚未验证网卡捕获。",
                                 device=device)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM):
                # Match Scapy: its native BPF backend stops at the first denied
                # device, even if some later device might be accessible.
                return _permission_status(device)
            last_error = _clean(exc)
        finally:
            if descriptor is not None:
                os.close(descriptor)
    if not existing:
        return CaptureAccess("macos", "unavailable", "没有找到可用的 /dev/bpfN 字符设备；请检查系统抓包设备。")
    return CaptureAccess("macos", "unavailable",
                         "暂时无法打开 BPF 抓包设备，设备可能正被占用。" + (f" 原因：{last_error}" if last_error else ""))


def permission_error_access(exc: BaseException) -> CaptureAccess | None:
    """Recognize native and Scapy-wrapped permission errors, preserving causes.

    Scapy wraps EACCES as ``Scapy_Exception`` without retaining ``errno``; the
    specific /dev/bpfN + permission text must therefore be recognized as well.
    Unrelated driver, interface and argument failures are not permissions.
    """
    seen: set[int] = set()
    current: BaseException | None = exc
    for _ in range(12):
        if current is None or id(current) in seen:
            break
        seen.add(id(current))
        message = _clean(current, 2000).lower()
        denied = (isinstance(current, PermissionError)
                  or isinstance(current, OSError)
                  and (current.errno in (errno.EACCES, errno.EPERM)
                       or getattr(current, "winerror", None) in (5, 10013)))
        permission_words = any(word in message for word in
                               ("permission denied", "operation not permitted", "access is denied", "access denied"))
        capture_words = any(word in message for word in ("/dev/bpf", "npcap", "pcap", "raw socket", "packet socket"))
        if denied or permission_words and capture_words:
            device_match = _BPF_PATH.search(message)
            if device_match is not None or sys.platform == "darwin":
                return _permission_status(device_match.group(0) if device_match is not None else "")
            platform_name = _platform()
            if platform_name == "windows":
                detail = "Windows 抓包访问被拒绝，请检查 Npcap 的管理员访问限制及系统授权。"
            elif platform_name == "linux":
                detail = "Linux 抓包权限不足，请检查捕获进程的 CAP_NET_RAW 和系统策略。"
            else:
                detail = "捕获权限不足，请检查系统抓包权限。"
            return CaptureAccess(platform_name, "permission_required", detail)
        current = current.__cause__ or current.__context__
    return None


def _repair_shell(uid: int) -> str:
    """Build fixed privileged work; the only input is an already-validated UID.

    /dev is root-controlled.  Every target is a literal /dev/bpf + loop number;
    both before stat and immediately before mutation, symlinks/non-devices are
    excluded.  We do not change group/other access or take another user's device.
    """
    if isinstance(uid, bool) or not isinstance(uid, int) or not 0 < uid <= 2_147_483_647:
        raise ValueError("只能为当前非 root 账户修复抓包权限。")
    return f"""set -eu
PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH
target_uid={uid}
test ! -L /dev
test "$(/usr/bin/stat -f %u /dev)" = 0
changed=0
number=0
while test "$number" -lt 256; do
    device="/dev/bpf$number"
    number=$((number + 1))
    if test ! -c "$device" || test -L "$device"; then
        continue
    fi
    owner=$(/usr/bin/stat -f %u "$device")
    if test "$owner" != 0 && test "$owner" != "$target_uid"; then
        continue
    fi
    test -c "$device"
    test ! -L "$device"
    /usr/sbin/chown -h "$target_uid" "$device"
    /bin/chmod u+rw "$device"
    changed=$((changed + 1))
done
test "$changed" -gt 0
printf 'JOBS_BPF_REPAIRED:%s\\n' "$changed"
"""


def _repair_applescript(uid: int) -> str:
    # A clean shell environment, absolute system executables and an inline
    # program avoid loading any writable project/Python file with privileges.
    command = "/usr/bin/env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin /bin/sh -c " + shlex.quote(_repair_shell(uid))
    # AppleScript strings use backslash quoting.  Preserve intentional shell
    # escapes and line breaks without permitting a new AppleScript statement.
    literal = command.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
    return f'do shell script "{literal}" with administrator privileges\n'


def repair_macos_bpf_access() -> CaptureRepairResult:
    """Ask macOS to authorize temporary per-account BPF device access.

    GUI callers must disclose the scope and call only after a repair click, in a
    background worker.  Native authorization handles credentials; this function
    neither receives nor stores them.  Cancellation does not retry or prompt.
    """
    before = check_capture_access()
    if sys.platform != "darwin":
        return CaptureRepairResult("unsupported", "此修复入口仅适用于 macOS。", before)
    if before.status == "ready":
        return CaptureRepairResult("repaired", "抓包设备权限已可用，无需修改。", before)
    if before.status != "permission_required" or not before.can_repair:
        return CaptureRepairResult("failed", "当前问题不能通过此账户权限修复解决。 " + before.detail, before)
    uid = os.getuid()
    script = _repair_applescript(uid)
    try:
        completed = subprocess.run(
            ["/usr/bin/osascript", "-"], input=script, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180,
            check=False, env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"},
        )
    except subprocess.TimeoutExpired:
        # The authorization subprocess may have been accepted at the deadline;
        # a fresh check reports the actual state, never a made-up rollback.
        after = check_capture_access()
        return CaptureRepairResult("failed", "等待 macOS 管理员授权超时；请关闭仍显示的授权窗口并重新检查权限。", after)
    except OSError as exc:
        return CaptureRepairResult("failed", "无法启动 macOS 系统授权：" + _clean(exc), before)
    if completed.returncode:
        detail = _clean(completed.stderr or completed.stdout)
        if _AUTH_CANCELLED.search(detail):
            return CaptureRepairResult("cancelled", "已取消管理员授权，未执行权限修复。", before)
        return CaptureRepairResult("failed", "macOS 未完成权限修复：" + detail, check_capture_access())
    after = check_capture_access()
    if after.status != "ready":
        return CaptureRepairResult("failed", "系统授权已结束，但抓包权限复检未通过。 " + after.detail, after)
    return CaptureRepairResult("repaired",
                               "当前账户的 BPF 抓包权限复检通过；重启或抓包设备重建后可能需要再次授权。", after)
