"""Bounded, isolated environment probes and auditable user-cache repairs.

This module uses only the standard library.  Every Python identity and Qt check
runs in the selected interpreter, so a parent running 3.15 cannot accidentally
label or construct a 3.13 environment with its own implementation details.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import queue
import re
import signal
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from typing import Any
import urllib.error
import urllib.request
import uuid
import weakref
import zipfile

QT_VERSION = "6.10.3"
UV_RELEASE_API = "https://api.github.com/repos/astral-sh/uv/releases/latest"
UV_RELEASE_ROOT = "https://github.com/astral-sh/uv/releases/download"
GUI_REQUIREMENTS = (f"PySide6=={QT_VERSION}", "scapy>=2.6,<3")
BUILD_REQUIREMENTS = (*GUI_REQUIREMENTS, "pyinstaller>=6.14,<7")
MARKER = "JOBSNETSCOPE_ENV_JSON="
_REPORTS: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def timestamp() -> str:
    """Keep diagnostics comparable without depending on the local date format."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_text(value: Any, limit: int = 16000) -> str:
    """Bound subprocess diagnostics and hide credentials embedded in proxy URLs."""
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", str(value))
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", " ", text)
    text = re.sub(r"(https?://)[^\s/@:]+:[^\s/@]+@", r"\1***@", text)
    return text[-limit:]


def write_log(log, message: Any) -> None:
    """Tee actual progress to the terminal and the same persistent log."""
    text = clean_text(message)
    log.write(text + ("" if text.endswith("\n") else "\n"))
    log.flush()
    if sys.stdout is not None:
        print(text, file=sys.stdout, flush=True)


def report_path(log) -> Path | None:
    """Named launcher/build logs receive an adjacent structured report."""
    name = getattr(log, "name", None)
    if not isinstance(name, (str, os.PathLike)) or str(name).startswith("<"):
        return None
    return Path(name).expanduser().absolute().with_suffix(".environment.json")


def report_data(log) -> dict:
    """Keep in-memory checks available even when the caller uses StringIO."""
    if log not in _REPORTS:
        _REPORTS[log] = {"schema_version": "1.0", "application": "JobsNetScoper",
                         "started_at": timestamp(), "status": "checking", "checks": [],
                         "candidates": [], "commands": []}
    return _REPORTS[log]


def save_report(log, **fields) -> None:
    """Atomically preserve diagnostic state, including failures and cancellation."""
    data = report_data(log)
    data.update(fields)
    data["updated_at"] = timestamp()
    destination = report_path(log)
    if destination is None:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent,
                                         prefix=".environment-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def record_check(log, name: str, ok: bool, detail: str = "") -> None:
    """Publish a concrete check; later build failures cannot leave a ready status."""
    data = report_data(log)
    data["checks"].append({"name": str(name), "ok": bool(ok), "detail": clean_text(detail), "at": timestamp()})
    if not ok and data.get("status") == "ready":
        data["status"] = "failed"
    write_log(log, f"[{'通过' if ok else '未通过'}] {name}" + ("：" + clean_text(detail) if detail else ""))
    save_report(log)


def normalize_architecture(value: str) -> str:
    """Unify the architecture spellings used by CPython, Windows and uv."""
    value = str(value).lower().replace("-", "_")
    return {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64", "arm64e": "arm64"}.get(value, value)


def host_identity() -> dict:
    """Detect native Apple Silicon even if the launching shell uses Rosetta."""
    architecture = platform.machine()
    if sys.platform == "darwin":
        try:
            result = subprocess.run(["/usr/sbin/sysctl", "-n", "hw.optional.arm64"],
                                    capture_output=True, text=True, timeout=3)
            if result.returncode == 0 and result.stdout.strip() == "1":
                architecture = "arm64"
        except (OSError, subprocess.TimeoutExpired):
            pass
    elif sys.platform == "win32":
        architecture = os.environ.get("PROCESSOR_ARCHITEW6432") or os.environ.get("PROCESSOR_ARCHITECTURE") or architecture
    return {"platform": sys.platform, "architecture": normalize_architecture(architecture),
            "macos": platform.mac_ver()[0] if sys.platform == "darwin" else ""}


def subprocess_environment(*, cache: Path | None = None) -> dict[str, str]:
    """Scope Python/uv configuration to the child without modifying shell state."""
    result = os.environ.copy()
    for key in list(result):
        if key in {"PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "CONDA_PREFIX", "JOBSNETSCOPE_INSTALL_APPROVED"} or key.startswith("UV_"):
            result.pop(key, None)
    result["PYTHONUNBUFFERED"] = "1"
    result["UV_NO_CONFIG"] = "1"
    result["UV_PYTHON_INSTALL_BIN"] = "0"
    result["UV_PYTHON_INSTALL_REGISTRY"] = "0"
    if cache is not None:
        result["UV_PYTHON_INSTALL_DIR"] = str(cache / "Python")
        result["UV_CACHE_DIR"] = str(cache / "uv-cache")
    return result


def classify_failure(text: str, *, returncode: int | None = None) -> str:
    """Distinguish actionable installer failures instead of hiding pip stderr."""
    value = text.lower()
    if any(term in value for term in ("ssl", "certificate_verify", "certificate verify", "tls", "证书")):
        return "SSL / 证书"
    if any(term in value for term in ("proxy", "407", "代理")):
        return "代理"
    if any(term in value for term in ("permission denied", "access is denied", "access denied", "read-only", "权限")):
        return "目录 / 权限"
    if any(term in value for term in ("requires-python", "requires a different python", "no matching distribution", "could not find a version", "resolutionimpossible", "resolution failed", "版本")):
        return "版本 / 依赖解析"
    if any(term in value for term in ("connection", "network", "name resolution", "name or service", "nodename", "timed out", "timeout", "urlopen", "unreachable")):
        return "网络 / 超时"
    if any(term in value for term in ("qt.qpa", "platform plugin", "xcb", "cocoa", "dll load failed", "dlopen")) or (returncode is not None and returncode < 0):
        return "Qt / 本机动态库"
    if any(term in value for term in ("ensurepip", "no module named venv", "no module named pip", "interpreter", "解释器", "no such file", "winerror 2")):
        return "解释器 / pip / venv"
    return "命令执行"


class EnvironmentFailure(RuntimeError):
    """Carry a bounded, readable cause from the exact failing child command."""

    def __init__(self, stage: str, detail: str, *, returncode: int | None = None):
        self.stage, self.detail, self.returncode = stage, clean_text(detail), returncode
        self.category = classify_failure(self.detail, returncode=returncode)
        super().__init__(f"{stage}失败 [{self.category}]" + (f"（退出码 {returncode}）" if returncode is not None else "")
                         + "\n" + (self.detail or "子进程未返回详细错误；请查看完整日志。"))


def run_command(command: list[str], log, *, stage: str, timeout: float = 1200,
                env: dict[str, str] | None = None) -> str:
    """Stream stdout/stderr while enforcing a deadline on only our child process."""
    command = [str(item) for item in command]
    entry = {"stage": stage, "argv": command, "started_at": timestamp(), "status": "running"}
    report_data(log)["commands"].append(entry)
    write_log(log, "$ " + json.dumps(command, ensure_ascii=False))
    save_report(log)
    process = None
    tail: deque[str] = deque(maxlen=80)
    try:
        options = {"start_new_session": True} if os.name != "nt" else {}
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                   bufsize=1, env=env or subprocess_environment(), **options)
        messages: queue.Queue = queue.Queue(maxsize=256)
        def read_output() -> None:
            try:
                for line in process.stdout:
                    messages.put(line)
            finally:
                messages.put(None)
        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()
        deadline, ended = time.monotonic() + timeout, False
        while not ended or process.poll() is None:
            if time.monotonic() >= deadline:
                raise EnvironmentFailure(stage, f"命令在 {timeout:g} 秒内未完成（timeout）。\n" + "".join(tail))
            try:
                line = messages.get(timeout=0.1)
            except queue.Empty:
                continue
            if line is None:
                ended = True
            else:
                line = clean_text(line, 8000)
                tail.append(line)
                write_log(log, line.rstrip("\r\n"))
        code = process.wait(timeout=5)
        if code:
            raise EnvironmentFailure(stage, "".join(tail), returncode=code)
        entry.update(status="passed", returncode=0, finished_at=timestamp())
        save_report(log)
        return "".join(tail).strip()
    except BaseException as exc:
        if process is not None and process.poll() is None:
            try:
                if os.name != "nt":
                    os.killpg(process.pid, signal.SIGTERM)
                else:
                    process.terminate()
                process.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                if os.name != "nt":
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except OSError:
                        pass
                else:
                    process.kill()
                process.wait(timeout=5)
        entry.update(status="failed", error=clean_text(exc), finished_at=timestamp(), tail=clean_text("".join(tail)),
                     returncode=getattr(exc, "returncode", process.poll() if process is not None else None),
                     category=getattr(exc, "category", classify_failure(str(exc))))
        save_report(log)
        if isinstance(exc, (EnvironmentFailure, KeyboardInterrupt)):
            raise
        raise EnvironmentFailure(stage, str(exc)) from exc
    finally:
        if process is not None and process.stdout is not None:
            process.stdout.close()


_IDENTITY_CODE = r'''
import sys, json, platform, struct, sysconfig, importlib
checks = {}
for name in ("pip", "venv", "ensurepip"):
    try:
        importlib.import_module(name)
        checks[name] = {"ok": True, "detail": "实际导入成功"}
    except Exception as exc:
        checks[name] = {"ok": False, "detail": type(exc).__name__ + ": " + str(exc)}
result = {"identity": {"executable": sys.executable, "version": list(sys.version_info[:3]),
          "releaselevel": sys.version_info.releaselevel, "implementation": sys.implementation.name,
          "architecture": platform.machine(), "bits": struct.calcsize("P") * 8,
          "platform": sys.platform, "prefix": sys.prefix, "base_prefix": sys.base_prefix,
          "gil_disabled": sysconfig.get_config_var("Py_GIL_DISABLED") in (1, "1"),
          "debug": sysconfig.get_config_var("Py_DEBUG") in (1, "1")}, "checks": checks}
print("JOBSNETSCOPE_ENV_JSON=" + json.dumps(result, ensure_ascii=True), flush=True)
'''

_HEALTH_CODE = r'''
import sys, json, importlib, importlib.metadata as metadata, re
result = {"checks": {}, "versions": {}, "ok": False}
def check(name, action):
    try:
        detail = action()
        result["checks"][name] = {"ok": True, "detail": str(detail or "实际导入成功")}
    except Exception as exc:
        result["checks"][name] = {"ok": False, "detail": type(exc).__name__ + ": " + str(exc)}
def package(name, module, lower=None, upper=None, exact=None):
    value = metadata.version(name)
    result["versions"][name] = value
    if exact is not None and value != exact:
        raise RuntimeError(name + " 版本应为 " + exact + "，实际 " + value)
    if lower is not None:
        match = re.fullmatch(r"(\d+)\.(\d+)(?:\.(\d+))?", value)
        if not match:
            raise RuntimeError(name + " 不是已验证的稳定版本：" + value)
        version = tuple(int(part or 0) for part in match.groups())
        if not lower <= version < upper:
            raise RuntimeError(name + " 版本不在支持范围：" + value)
    importlib.import_module(module)
    return value + " / 导入成功"
for name in ("pip", "venv"):
    check(name, lambda n=name: importlib.import_module(n).__name__)
for name, module in (("PySide6", "PySide6.QtWidgets"), ("PySide6_Essentials", "PySide6.QtSvg"),
                     ("PySide6_Addons", "PySide6.QtSvgWidgets"), ("shiboken6", "shiboken6")):
    check(name, lambda n=name, m=module: package(n, m, exact="6.10.3"))
def scapy_probe():
    version = package("scapy", "scapy.packet", (2, 6, 0), (3, 0, 0))
    from scapy.packet import Packet
    from scapy.utils import RawPcapReader
    if not callable(Packet) or not callable(RawPcapReader):
        raise RuntimeError("Scapy 包结构异常")
    return version + "；Packet/RawPcapReader 可用，未枚举网卡；捕获驱动与权限在嗅探时另检"
check("scapy", scapy_probe)
if __BUILD__:
    check("PyInstaller", lambda: package("pyinstaller", "PyInstaller", (6, 14, 0), (7, 0, 0)))
print("JOBSNETSCOPE_ENV_JSON=" + json.dumps(result, ensure_ascii=True), flush=True)
def qt_probe():
    from PySide6 import QtCore, QtGui, QtWidgets, QtSvg
    if QtCore.qVersion() != "6.10.3":
        raise RuntimeError("Qt 动态库版本不符：" + QtCore.qVersion())
    application = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["JobsNetScoper environment check"])
    renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(b'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24"><rect width="24" height="24" fill="#4aa3aa"/></svg>'))
    if not renderer.isValid():
        raise RuntimeError("Qt SVG 解析失败")
    image = QtGui.QImage(24, 24, QtGui.QImage.Format.Format_ARGB32)
    image.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(image)
    renderer.render(painter)
    painter.end()
    if image.pixelColor(12, 12).alpha() == 0:
        raise RuntimeError("Qt SVG 渲染未产生像素")
    widget = QtWidgets.QWidget()
    widget.resize(120, 60)
    widget.ensurePolished()
    application.processEvents()
    if widget.grab().isNull():
        raise RuntimeError("Qt 窗口绘制失败")
    widget.close()
    return "QApplication / QWidget / SVG 像素渲染成功；platform=" + application.platformName()
if all(result["checks"].get(name, {}).get("ok") for name in ("PySide6", "PySide6_Essentials", "PySide6_Addons", "shiboken6")):
    check("qt_application_svg", qt_probe)
else:
    result["checks"]["qt_application_svg"] = {"ok": False, "detail": "Qt 包未通过，未尝试初始化窗口"}
result["ok"] = all(item["ok"] for item in result["checks"].values())
print("JOBSNETSCOPE_ENV_JSON=" + json.dumps(result, ensure_ascii=True), flush=True)
sys.exit(0 if result["ok"] else 1)
'''


def health_code(*, build: bool = False) -> str:
    """Expose the standalone child program for launchers and regression tests."""
    return _HEALTH_CODE.replace("__BUILD__", repr(bool(build)))


def _capture_probe(executable: Path, code: str, timeout: float) -> dict:
    """Retain partial structured results if a C++ plugin aborts after imports."""
    try:
        result = subprocess.run([str(executable), "-I", "-c", code], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=timeout, env=subprocess_environment())
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": clean_text(exc), "checks": {}}
    data = {}
    for line in result.stdout.splitlines():
        if line.startswith(MARKER):
            try:
                data = json.loads(line[len(MARKER):])
            except ValueError:
                pass
    missing = not data
    data["returncode"] = result.returncode
    if result.returncode or missing:
        data["error"] = clean_text(result.stderr or ("子进程未返回结构化结果" if missing else "检查未通过"))
        data["ok"] = False
    elif result.stderr.strip():
        data["diagnostic"] = clean_text(result.stderr)
    return data


def compatible_identity(identity: dict, host: dict) -> tuple[bool, str]:
    """Require stable, standard 64-bit CPython on the native host architecture."""
    version = tuple(identity.get("version", []))
    failures = []
    if identity.get("implementation") != "cpython" or not (3, 10) <= version < (3, 15):
        failures.append("需要 3.10 ≤ CPython < 3.15（PySide6 6.10.3 不支持 Python 3.15）")
    if identity.get("releaselevel") != "final":
        failures.append("需要稳定版解释器，不能使用预发布版本")
    if identity.get("bits") != 64:
        failures.append("需要 64 位 Python")
    if identity.get("gil_disabled") or identity.get("debug"):
        failures.append("需要标准 GIL、非调试版 CPython")
    if normalize_architecture(identity.get("architecture", "")) != host["architecture"]:
        failures.append(f"解释器架构 {identity.get('architecture')} 与本机 {host['architecture']} 不匹配")
    if identity.get("platform") != host["platform"]:
        failures.append("解释器操作系统不匹配")
    return not failures, "; ".join(failures)


def probe_identity(executable: Path, host: dict | None = None) -> dict:
    """Probe the candidate itself instead of inferring identity from its name."""
    result = _capture_probe(executable, _IDENTITY_CODE, 15)
    result["requested_executable"] = str(executable)
    if result.get("identity"):
        compatible, reason = compatible_identity(result["identity"], host or host_identity())
        result.update(compatible=compatible, compatibility_reason=reason)
    else:
        result.update(compatible=False, compatibility_reason=result.get("error", "无法读取解释器身份"))
    return result


def probe_environment(executable: Path, *, build: bool = False, host: dict | None = None,
                      identity_result: dict | None = None) -> dict:
    """Import actual libraries, initialize Qt, render SVG and check dependencies."""
    result = dict(identity_result or probe_identity(executable, host))
    if not result.get("compatible"):
        result["ok"] = False
        return result
    health = _capture_probe(executable, health_code(build=build), 60)
    result.update(health)
    if health.get("returncode", 0) < 0 or not health.get("checks"):
        result.setdefault("checks", {})["qt_application_svg"] = {
            "ok": False, "detail": "检查子进程退出或崩溃：" + str(health.get("error", "未返回结果"))}
    try:
        check = subprocess.run([str(executable), "-I", "-m", "pip", "check"], stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                               env=subprocess_environment())
        result.setdefault("checks", {})["pip_check"] = {"ok": check.returncode == 0,
            "detail": clean_text(check.stdout + check.stderr) or f"退出码 {check.returncode}"}
    except (OSError, subprocess.TimeoutExpired) as exc:
        result.setdefault("checks", {})["pip_check"] = {"ok": False, "detail": clean_text(exc)}
    result["ok"] = bool(health.get("ok") and all(item["ok"] for item in result["checks"].values()))
    return result


def probe_detail(result: dict) -> str:
    """Produce a compact explanation while the complete checks stay in JSON."""
    parts = []
    if not result.get("compatible"):
        parts.append(result.get("compatibility_reason", "解释器不兼容"))
    parts += [name + ": " + str(value.get("detail", ""))
              for name, value in result.get("checks", {}).items() if not value.get("ok")]
    if result.get("error") and result["error"] != "检查未通过":
        parts.append(result["error"])
    return clean_text("\n".join(parts) or "解释器、依赖、Qt 与 pip check 全部通过")


def resolve_uv_release(log) -> str:
    """Resolve one stable Astral release for the whole bootstrap operation."""
    try:
        request = urllib.request.Request(UV_RELEASE_API, headers={"Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read(262145)
        if len(raw) > 262144:
            raise ValueError("官方发布记录超过大小上限")
        release = json.loads(raw)
        version = release.get("tag_name", "")
        if (not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)
                or release.get("draft") is not False or release.get("prerelease") is not False):
            raise ValueError("官方发布记录没有有效稳定版本")
        write_log(log, f"uv 官方稳定发布：{version}；目录：{UV_RELEASE_API}")
        return version
    except (AttributeError, OSError, ValueError) as exc:
        raise EnvironmentFailure("uv 官方版本解析", str(exc)) from exc


def _uv_region() -> str:
    """Only an unambiguous mainland exit may enable an automatic mirror."""
    region = os.getenv("JOBS_DOWNLOAD_REGION", "").upper()
    if not region:
        try:
            with urllib.request.urlopen("https://www.cloudflare.com/cdn-cgi/trace", timeout=3) as response:
                trace = response.read(4097)
            codes = [line[4:] for line in trace.splitlines() if line.startswith(b"loc=")]
            if len(trace) <= 4096 and len(codes) == 1:
                region = codes[0].decode("ascii")
        except (OSError, UnicodeError, http.client.HTTPException):
            return "unknown"
    if region == "CN":
        return region
    return "overseas" if re.fullmatch("[A-Z]{2}|OVERSEAS", region) and region != "XX" else "unknown"


def _uv_github_asset(url: str, version: str, checksum: str) -> urllib.request.Request:
    """An alternate official endpoint must describe the exact same release asset."""
    release = UV_RELEASE_API.removesuffix("/latest") + "/tags/" + version
    with urllib.request.urlopen(release, timeout=8) as response:
        raw = response.read(1048577)
    if len(raw) > 1048576:
        raise ValueError("uv 发布记录超出上限")
    metadata = json.loads(raw)
    matches = [asset for asset in metadata["assets"] if asset.get("browser_download_url") == url
               and asset.get("state") == "uploaded" and asset.get("digest") in (None, "sha256:" + checksum)]
    if (metadata.get("tag_name") != version or len(matches) != 1
            or type(matches[0].get("id")) is not int or matches[0]["id"] <= 0):
        raise ValueError("uv 官方备用线路缺少同版本归档")
    asset_url = UV_RELEASE_API.removesuffix("/latest") + "/assets/" + str(matches[0]["id"])
    return urllib.request.Request(asset_url, headers={"Accept": "application/octet-stream"})


def _uv_mirror_probe(url: str, log) -> None:
    start = time.monotonic()
    request = urllib.request.Request(url, headers={"Range": "bytes=0-65535", "Accept-Encoding": "identity"})
    with urllib.request.urlopen(request, timeout=5) as response:
        content_range = re.fullmatch(r"bytes 0-65535/(\d+)", response.headers.get("Content-Range", ""))
        if response.status != 206 or not content_range or int(content_range[1]) <= 65536:
            raise ValueError("uv 镜像没有返回精确范围")
        sample = response.read(65537)
    elapsed = max(0.001, time.monotonic() - start)
    signature = b"PK\x03\x04" if url.endswith(".zip") else b"\x1f\x8b"
    if len(sample) != 65536 or not sample.startswith(signature) or elapsed > 8:
        raise ValueError("uv 镜像样本无效或超时")
    write_log(log, f"uv 镜像样本 64 KiB，{64 / elapsed:.1f} KiB/s")


def _uv_transfer(source, archive: Path, expected: str, log) -> None:
    """Measure the active stream in sustained windows, independently of cached files."""
    digest, total, last, measured = hashlib.sha256(), 0, 0, 0
    start = window = time.monotonic()
    with urllib.request.urlopen(source, timeout=20) as response, archive.open("wb") as stream:
        while True:
            chunk = response.read1(65536)
            if not chunk:
                break
            total += len(chunk)
            now = time.monotonic()
            if total > 128 * 1024 * 1024 or now - start > 600:
                raise ValueError("uv 下载超出 128 MiB / 600 秒上限")
            if now - window >= 20:
                if (total - measured) / (now - window) < 65536:
                    raise TimeoutError("uv 连续 20 秒低于 64 KiB/s")
                window, measured = now, total
            stream.write(chunk)
            digest.update(chunk)
            if total - last >= 4 * 1024 * 1024:
                write_log(log, f"uv 已下载 {total / 1024 / 1024:.1f} MiB")
                last = total
    if digest.hexdigest() != expected:
        raise ValueError("uv SHA-256 不一致，未执行下载内容")


def _uv_verified_archive(url: str, archive: Path, version: str, expected: str, log) -> None:
    delay = 2
    while True:
        region = _uv_region()
        routes = ("mirror", "official", "api") if region == "CN" else ("official", "api")
        for route in routes:
            try:
                source = url
                if route == "mirror":
                    source = f"https://mirrors.sdu.edu.cn/github-release/astral-sh_uv/{version}/{archive.name}"
                    _uv_mirror_probe(source, log)
                elif route == "api":
                    source = _uv_github_asset(url, version, expected)
                endpoint = source if isinstance(source, str) else source.full_url
                write_log(log, f"uv · {region} · {endpoint}")
                _uv_transfer(source, archive, expected, log)
                report = report_data(log)["uv_download"]
                save_report(log, uv_download={**report, "region": region, "selected_url": endpoint})
                return
            except (TimeoutError, ConnectionError, urllib.error.URLError, http.client.HTTPException, ValueError) as exc:
                write_log(log, f"uv 线路 {route} 失败，{type(exc).__name__}")
                if route == "mirror":
                    continue
                if isinstance(exc, ValueError) or isinstance(getattr(exc, "reason", None), ssl.SSLCertVerificationError):
                    raise
                if isinstance(exc, urllib.error.HTTPError) and exc.code < 500 and exc.code not in (408, 429):
                    raise
        write_log(log, f"uv 暂时无法下载，{delay} 秒后重测，Ctrl+C 取消。")
        time.sleep(delay)
        delay = min(delay * 2, 16)


def download_native_uv(cache: Path, host: dict, log, version: str | None = None) -> Path:
    """Bootstrap from a verified official release when pip/venv are unavailable."""
    architectures = {"arm64": "aarch64", "x86_64": "x86_64"}
    suffixes = {"darwin": "apple-darwin", "win32": "pc-windows-msvc", "linux": "unknown-linux-gnu"}
    if host["architecture"] not in architectures or host["platform"] not in suffixes:
        raise EnvironmentFailure("uv 下载", f"暂不支持自动安装 uv 的平台：{host}")
    target = architectures[host["architecture"]] + "-" + suffixes[host["platform"]]
    extension = ".zip" if host["platform"] == "win32" else ".tar.gz"
    filename = "uv-" + target + extension
    version = version or resolve_uv_release(log)
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise EnvironmentFailure("uv 下载", "发布版本不符合稳定版本格式")
    url = f"{UV_RELEASE_ROOT}/{version}/{filename}"
    parent = cache / "uv"
    parent.mkdir(parents=True, exist_ok=True)
    destination = parent / version
    if destination.exists():
        destination = parent / f"{version}-{uuid.uuid4().hex[:8]}"
    destination.mkdir()
    write_log(log, f"下载本轮 uv {version}：{url}；校验同一官方 release 的 SHA-256。")
    save_report(log, uv_download={"url": url, "checksum_url": url + ".sha256", "destination": str(destination)})
    try:
        with urllib.request.urlopen(url + ".sha256", timeout=30) as response:
            checksum_text = response.read(4097).decode("ascii")
        if len(checksum_text) > 4096 or not re.match(r"^[0-9a-fA-F]{64}(?:\s|$)", checksum_text):
            raise ValueError("官方 SHA-256 文件格式无效")
        expected = checksum_text.split()[0].lower()
        with tempfile.TemporaryDirectory(prefix="download-", dir=destination) as temporary:
            archive = Path(temporary) / filename
            _uv_verified_archive(url, archive, version, expected, log)
            executable = destination / ("uv.exe" if host["platform"] == "win32" else "uv")
            if extension == ".zip":
                with zipfile.ZipFile(archive) as bundle:
                    matches = [info for info in bundle.infolist() if Path(info.filename).name == "uv.exe" and not info.is_dir()]
                    if len(matches) != 1 or matches[0].file_size > 128 * 1024 * 1024:
                        raise ValueError("uv ZIP 中没有唯一、大小合理的 uv.exe")
                    executable.write_bytes(bundle.read(matches[0]))
            else:
                with tarfile.open(archive, "r:gz") as bundle:
                    matches = [member for member in bundle.getmembers() if Path(member.name).name == "uv" and member.isfile()]
                    if len(matches) != 1 or matches[0].size > 128 * 1024 * 1024:
                        raise ValueError("uv 归档中没有唯一、大小合理的可执行文件")
                    with bundle.extractfile(matches[0]) as source:
                        executable.write_bytes(source.read())
                executable.chmod(0o700)
        record_check(log, "uv_archive_sha256", True, expected)
        return executable
    except Exception as exc:
        raise EnvironmentFailure("uv 下载 / 校验", str(exc)) from exc
