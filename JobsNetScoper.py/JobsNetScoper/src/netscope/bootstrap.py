"""Prepare an optional user-cache Qt environment, then open the desktop app.

This module is deliberately standard-library-only.  The platform launchers can
explain a missing Qt dependency before importing the graphical application.
"""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import shutil
import uuid

from .console import confirm
from . import environment as runtime

QT_VERSION = runtime.QT_VERSION
GUI_REQUIREMENTS = runtime.GUI_REQUIREMENTS
BUILD_REQUIREMENTS = runtime.BUILD_REQUIREMENTS


def say(message: str, *, error: bool = False) -> None:
    """Allow diagnostics even when a windowed Python has no standard streams."""
    stream = sys.stderr if error else sys.stdout
    if stream is not None:
        print(message, file=stream, flush=True)


def user_cache_root() -> Path:
    """Keep downloaded machine dependencies outside the delivered source tree."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        configured = os.environ.get("XDG_CACHE_HOME", "")
        base = Path(configured) if configured and Path(configured).is_absolute() else Path.home() / ".cache"
    preferred = base / "JobsNetScoper"
    legacy = base / "JobsNetScope"  # legacy identity
    # Reuse an existing healthy environment after the product rename. Fresh
    # installations use the new name; no cache directory is moved or deleted.
    return legacy if not preferred.exists() and legacy.is_dir() else preferred


def managed_environment(identity: dict | None = None) -> Path:
    """Name an environment only with the selected interpreter's measured identity."""
    identity = identity or runtime.probe_identity(Path(sys.executable)).get("identity", {})
    version = identity.get("version", [])
    if len(version) < 2:
        raise RuntimeError("无法读取所选 Python 的版本，未创建依赖环境。")
    architecture = runtime.normalize_architecture(identity.get("architecture", "unknown"))
    return user_cache_root() / "Environments" / f"python-{version[0]}.{version[1]}-{architecture}-{identity.get('bits')}bit-qt{QT_VERSION}"


def environment_python(environment: Path) -> Path:
    return environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def is_link(path: Path) -> bool:
    """Also recognise Windows reparse points; ordinary venv bin/python may link."""
    if path.is_symlink():
        return True
    try:
        return bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)
    except FileNotFoundError:
        return False


def validate_environment(environment: Path) -> None:
    """Never replace a redirected environment or an unrelated occupied folder."""
    project = Path(__file__).resolve().parents[2]
    if (project / "pyproject.toml").is_file() and project.name == "JobsNetScoper":
        if environment.resolve().is_relative_to(project.parent.resolve()):
            raise RuntimeError("依赖环境必须位于交付工程之外；请修改用户缓存位置。")
    if is_link(environment) or is_link(environment.parent):
        raise RuntimeError(f"依赖环境路径不能是符号链接或 Windows junction：{environment}")
    if environment.exists():
        if not environment.is_dir():
            raise RuntimeError(f"依赖环境路径被普通文件占用：{environment}")
        if any(environment.iterdir()) and not (environment / "pyvenv.cfg").is_file():
            raise RuntimeError(f"依赖环境目录不是本应用可复用的虚拟环境，请保留并手动检查：{environment}")


def health_code(*, build: bool = False) -> str:
    """Compatibility wrapper for the subprocess Qt/SVG/import health program."""
    return runtime.health_code(build=build)


def healthy_interpreter(executable: Path, *, build: bool = False) -> bool:
    """Keep the historical boolean helper while executing the complete probe."""
    return bool(runtime.probe_environment(executable, build=build).get("ok"))


def jobs_package_source(official, mirror, sample, marker):
    """仅读取出口地区，测公共索引后再安装一次，保持原有版本锁和校验。"""
    import time

    def fetch(url, limit):
        try:
            response = subprocess.run(
                ["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                 "--connect-timeout", "2", "--max-time", "4", "--max-filesize", str(limit), url],
                capture_output=True, timeout=6,
            )
        except (OSError, subprocess.TimeoutExpired):
            return b""
        if response.returncode in (130, -2):
            raise KeyboardInterrupt
        return response.stdout if not response.returncode else b""

    region = os.getenv("JOBS_DOWNLOAD_REGION", "").upper()
    if not region:
        trace = fetch("https://www.cloudflare.com/cdn-cgi/trace", 4096)
        codes = [row[4:] for row in trace.splitlines() if row.startswith(b"loc=")]
        region = codes[0].decode("ascii", "replace") if len(codes) == 1 else ""
    if region != "OVERSEAS" and (len(region) != 2 or not region.isascii() or not region.isalpha() or region in ("XX", "T1")):
        region = "unknown"
    best, fastest = "", 0
    for origin in ((mirror, official) if region == "CN" else (official,)):
        start = time.monotonic()
        payload = fetch(origin + sample, 1048576)
        elapsed = max(time.monotonic() - start, 0.001)
        if marker not in payload:
            continue
        speed = len(payload) / elapsed
        if speed > fastest:
            best, fastest = origin, speed
        if speed >= 32768 or (len(payload) < 16384 and elapsed < 1):
            break
    display_source = best or "未取得有效样本，沿用原配置"
    if (best.startswith(("https://", "http://")) and sys.stderr and sys.stderr.isatty()
            and "NO_COLOR" not in os.environ and os.getenv("TERM") not in (None, "", "dumb")
            and os.getenv("PLAIN_OUTPUT") != "1" and os.getenv("IS_SOURCETREE_RUNTIME") != "1"
            and not any(key.upper().startswith(("SOURCETREE", "SOURCE_TREE")) for key in os.environ)):
        display_source = f"\033[34;4m{best}\033[0m"
    print(f"下载出口 {region} · {display_source}", file=sys.stderr)
    return best


def jobs_isolated_index():
    # 维持此引导器的隔离边界，不向安装命令透传环境中的源或凭据。
    official = "https://pypi.org/simple"
    return jobs_package_source(official, "https://pypi.tuna.tsinghua.edu.cn/simple", "/pip/", b".whl") or official


def install_dependencies(executable: Path, requirements: tuple[str, ...], log) -> None:
    """No upgrade of a healthy environment, global install, driver or sudo."""
    command = [str(executable), "-m", "pip", "--isolated", "install", "--only-binary=:all:",
               "--disable-pip-version-check", "--no-input", "--index-url", jobs_isolated_index(), *requirements]
    runtime.run_command(command, log, stage="依赖安装", timeout=1200)


def environment_report_path(log) -> Path | None:
    """Build and launcher callers can locate reports after success or failure."""
    return runtime.report_path(log)


def record_environment_check(log, name: str, ok: bool, detail: str = "") -> None:
    """Append later source-window/resource/tool checks to the same report."""
    runtime.record_check(log, name, ok, detail)


def _pointer(cache: Path, build: bool) -> Path:
    """Keep runtime and build selections separate because requirements differ."""
    return cache / ("current-build.json" if build else "current-gui.json")


def _cached_python(cache: Path, build: bool) -> Path | None:
    """Accept only bounded pointers into this application's environment directory."""
    path = _pointer(cache, build)
    if not path.is_file() or is_link(path):
        return None
    try:
        with path.open("rb") as stream:
            content = stream.read(65537)
        if len(content) > 65536:
            return None
        data = json.loads(content)
        environment = Path(data["environment"])
        if (data.get("schema_version") != "1.0" or not environment.is_absolute()
                or not environment.resolve().is_relative_to((cache / "Environments").resolve())
                or is_link(environment)):
            return None
        return environment_python(environment)
    except (OSError, ValueError, TypeError, KeyError):
        return None


def candidate_interpreters(cache: Path, *, build: bool = False) -> list[Path]:
    """Inspect a bounded list of current, cached and installed system candidates."""
    candidates: list[Path] = [Path(sys.executable)]
    explicit = os.environ.get("JOBSNETSCOPE_PYTHON")
    if explicit:
        resolved = explicit if Path(explicit).is_absolute() else shutil.which(explicit)
        if resolved:
            candidates.insert(0, Path(resolved))
    for mode in (build, not build):
        cached = _cached_python(cache, mode)
        if cached is not None:
            candidates.append(cached)
    root = cache / "Environments"
    if root.is_dir() and not is_link(root):
        entries = sorted((entry for entry in root.iterdir() if entry.is_dir() and not is_link(entry)),
                         key=lambda path: path.stat().st_mtime, reverse=True)
        candidates += [environment_python(entry) for entry in entries[:20] if (entry / "pyvenv.cfg").is_file()]
    for minor in (13, 12, 14, 11, 10):
        for name in (f"python3.{minor}", f"python3.{minor}.exe"):
            found = shutil.which(name)
            if found:
                candidates.append(Path(found))
        if sys.platform == "darwin":
            candidates += [Path(f"/Library/Frameworks/Python.framework/Versions/3.{minor}/bin/python3.{minor}"),
                           Path(f"/opt/homebrew/bin/python3.{minor}"), Path(f"/usr/local/bin/python3.{minor}")]
        elif sys.platform == "win32":
            for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")):
                if base:
                    candidates += [Path(base) / "Programs" / "Python" / f"Python3{minor}" / "python.exe",
                                   Path(base) / f"Python3{minor}" / "python.exe"]
    for name in ("python3", "python"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    result, seen = [], set()
    for path in candidates:
        # Do not resolve venv/bin/python symlinks: that would discard the venv.
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen and path.is_file():
            seen.add(key)
            result.append(Path(key))
    return result[:40]


def _usable_uv(cache: Path, log) -> Path | None:
    """Reuse an explicit or installed uv that exposes the required safe flags."""
    name = "uv.exe" if sys.platform == "win32" else "uv"
    candidates = []
    explicit = os.environ.get("JOBSNETSCOPE_UV")
    if explicit and Path(explicit).is_absolute():
        candidates.append(Path(explicit))
    local = []
    for executable in (cache / "uv").glob(f"*/{name}"):
        match = re.fullmatch(r"([0-9]+)\.([0-9]+)\.([0-9]+)(?:-[a-f0-9]+)?", executable.parent.name)
        if match and not is_link(executable.parent) and not is_link(executable):
            local.append((tuple(map(int, match.groups())), executable))
    candidates += [item[1] for item in sorted(local, reverse=True)[:10]]
    found = shutil.which("uv")
    if found:
        candidates.append(Path(found))
    for executable in candidates:
        if not executable.is_file():
            continue
        try:
            version = subprocess.run([str(executable), "--version"], capture_output=True, text=True,
                                     timeout=10, env=runtime.subprocess_environment(cache=cache))
            help_result = subprocess.run([str(executable), "python", "install", "--help"],
                                         capture_output=True, text=True, timeout=10,
                                         env=runtime.subprocess_environment(cache=cache))
            required = ("--no-bin", "--no-registry") if sys.platform == "win32" else ("--no-bin",)
            if (version.returncode == help_result.returncode == 0
                    and re.match(r"^uv [0-9]+\.[0-9]+\.[0-9]+(?:\s|$)", version.stdout)
                    and all(option in help_result.stdout for option in required)):
                runtime.record_check(log, "uv_reuse", True, version.stdout.strip() + " · " + str(executable))
                return executable
            runtime.write_log(log, f"uv 候选未通过必要参数检查：{executable}\n" +
                              (version.stderr or help_result.stderr or "需要支持本应用安全安装参数的稳定 uv。"))
        except (OSError, subprocess.TimeoutExpired) as exc:
            runtime.write_log(log, f"uv 候选不可用：{executable} · {exc}")
    return None


def _acquire_uv(cache: Path, host: dict, log, current_probe: dict | None = None) -> Path:
    """Try an isolated PyPI-wheel bootstrap, then a verified standalone release."""
    existing = _usable_uv(cache, log)
    if existing is not None:
        return existing
    release = runtime.resolve_uv_release(log)
    current_probe = current_probe or runtime.probe_identity(Path(sys.executable), host)
    capabilities = current_probe.get("checks", {})
    if capabilities.get("venv", {}).get("ok") and capabilities.get("ensurepip", {}).get("ok"):
        directory = cache / "bootstrap" / f"uv-{release}-{uuid.uuid4().hex[:8]}"
        validate_environment(directory)
        directory.parent.mkdir(parents=True, exist_ok=True)
        try:
            runtime.run_command([sys.executable, "-m", "venv", str(directory)], log,
                                stage="uv 自举虚拟环境", timeout=120)
            install_dependencies(environment_python(directory), (f"uv=={release}",), log)
            executable = directory / ("Scripts/uv.exe" if sys.platform == "win32" else "bin/uv")
            verify_uv_release(executable, release, log)
            return executable
        except runtime.EnvironmentFailure as exc:
            runtime.write_log(log, str(exc) + "\n保留失败的自举目录，改为下载同版本官方独立 uv。")
    else:
        runtime.write_log(log, "当前 Python 的 venv/ensurepip 不完整，改用官方独立 uv，不修改此 Python。")
    executable = runtime.download_native_uv(cache, host, log, version=release)
    verify_uv_release(executable, release, log)
    return executable


def verify_uv_release(executable: Path, release: str, log) -> None:
    version = runtime.run_command([str(executable), "--version"], log, stage="uv 发布复检", timeout=15)
    if not re.match(rf"^uv {re.escape(release)}(?:\s|$)", version):
        raise runtime.EnvironmentFailure("uv 发布复检", "实际版本与当次官方发布不一致")
    help_result = runtime.run_command([str(executable), "python", "install", "--help"], log,
                                      stage="uv 安全参数复检", timeout=15)
    required = ("--no-bin", "--no-registry") if sys.platform == "win32" else ("--no-bin",)
    if any(option not in help_result for option in required):
        raise runtime.EnvironmentFailure("uv 安全参数复检", "官方工具未提供本应用所需的安全安装参数")


def _managed_python(uv: Path, cache: Path, host: dict, log) -> tuple[Path, dict]:
    """Install a private standard CPython 3.13 without bin/PATH/registry changes."""
    architectures = {"arm64": "aarch64", "x86_64": "x86_64"}
    systems = {"darwin": ("macos", "none"), "win32": ("windows", "none"), "linux": ("linux", "gnu")}
    system_name, libc = systems.get(host["platform"], ("", ""))
    architecture = architectures.get(host["architecture"])
    if not system_name or not architecture:
        raise runtime.EnvironmentFailure("Python 安装", f"不支持自动补装的系统/架构：{host}")
    request = f"cpython-3.13-{system_name}-{architecture}-{libc}"
    env = runtime.subprocess_environment(cache=cache)
    command = [str(uv), "--no-config", "python", "install", request, "--no-bin", "--install-dir", str(cache / "Python")]
    if host["platform"] == "win32":
        command.append("--no-registry")
    runtime.run_command(command, log, stage="私有 CPython 3.13 下载", timeout=900, env=env)
    found = runtime.run_command([str(uv), "--no-config", "python", "find", "--managed-python", "--no-python-downloads",
                                 "--no-project", "--system", request], log, stage="定位私有 Python", timeout=20, env=env)
    candidates = [Path(line.strip()) for line in found.splitlines() if Path(line.strip()).is_absolute()]
    if not candidates:
        raise runtime.EnvironmentFailure("定位私有 Python", "uv 没有返回绝对解释器路径：" + found)
    executable = candidates[-1]
    identity = runtime.probe_identity(executable, host)
    if not identity.get("compatible"):
        raise runtime.EnvironmentFailure("私有 Python 复检", runtime.probe_detail(identity))
    runtime.record_check(log, "managed_python", True, str(executable) + " · " + str(identity["identity"]["version"]))
    return executable, identity


def _new_generation(identity: dict) -> Path:
    """Create only a final unique path; virtualenvs must not be renamed later."""
    family = managed_environment(identity)
    directory = family.with_name(family.name + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    validate_environment(directory)
    directory.parent.mkdir(parents=True, exist_ok=True)
    return directory


def _publish_pointer(cache: Path, directory: Path, probe: dict, *, build: bool) -> None:
    """Publish an already verified generation without moving its absolute scripts."""
    destination = _pointer(cache, build)
    if is_link(destination):
        raise RuntimeError(f"环境选择文件不能是符号链接：{destination}")
    data = {"schema_version": "1.0", "environment": str(directory), "python": str(environment_python(directory)),
            "identity": probe["identity"], "requirements": list(BUILD_REQUIREMENTS if build else GUI_REQUIREMENTS),
            "build": build, "verified_at": runtime.timestamp()}
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=cache,
                                         prefix=".current-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def prepare_environment(log, *, build: bool = False) -> Path:
    """Inspect first, repair with one confirmation, then publish only healthy state."""
    previously_approved = os.environ.pop("JOBSNETSCOPE_INSTALL_APPROVED", "") == "1"
    dependencies = BUILD_REQUIREMENTS if build else GUI_REQUIREMENTS
    cache, host = user_cache_root(), runtime.host_identity()
    runtime.save_report(log, operation="build" if build else "gui", host=host, cache=str(cache),
                        requirements=list(dependencies), status="checking", parent_python=sys.executable)
    runtime.write_log(log, "环境体检：目标 Python 身份 / pip 与 venv / 实际包版本和导入 / Qt 应用与 SVG 渲染 / pip check。")
    base = None
    current_probe = None
    try:
        if host["platform"] == "darwin":
            try:
                major = int(host["macos"].split(".")[0])
            except (TypeError, ValueError):
                major = 0
            if major < 13:
                raise runtime.EnvironmentFailure("系统版本检查", "PySide6 6.10.3 的 Mac 官方 wheel 要求 macOS 13 或更新版本；更换 Python 无法修复此系统版本限制。")
        for executable in candidate_interpreters(cache, build=build):
            identity = runtime.probe_identity(executable, host)
            if executable == Path(sys.executable):
                current_probe = identity
            if identity.get("compatible"):
                if base is None:
                    base = (executable, identity)
                result = runtime.probe_environment(executable, build=build, host=host, identity_result=identity)
            else:
                result = identity
            runtime.report_data(log)["candidates"].append(result)
            runtime.record_check(log, "python_candidate", bool(result.get("ok")),
                                 str(executable) + "\n" + runtime.probe_detail(result))
            if result.get("ok"):
                runtime.save_report(log, status="ready", selected_python=str(executable), selected=result, repaired=False)
                runtime.write_log(log, f"复用已通过体检的解释器：{executable}（未安装或升级依赖）。")
                return executable
        validate_environment(cache / "Environments" / "validation-only")
        if is_link(cache) or (cache.exists() and not cache.is_dir()):
            raise RuntimeError(f"应用缓存根目录必须是普通文件夹：{cache}")
        plan = ["保留现有环境与旧产物，在最终唯一目录创建本应用的新虚拟环境。",
                "安装完整 GUI 依赖：" + ", ".join(dependencies),
                "安装后重做真实导入、Qt 初始化 / SVG 像素渲染及 pip check，通过后才更新缓存指针。"]
        if base is None:
            plan.insert(0, "没有兼容的 CPython：准备 uv，下载标准 CPython 3.13 到 " + str(cache / "Python"))
        else:
            plan.insert(0, "使用已测量的基础解释器：" + str(base[0]) + " · " + str(base[1]["identity"]["version"]))
            if not all(base[1].get("checks", {}).get(name, {}).get("ok") for name in ("venv", "ensurepip")):
                plan.insert(1, "该 Python 的 venv / ensurepip 不完整；使用私有 uv 创建环境并安装 pip。")
        runtime.save_report(log, status="repair-planned", plan=plan)
        runtime.write_log(log, "必要修复计划（只写用户缓存 " + str(cache) + "）：\n" + "\n".join(f"{index}. {item}" for index, item in enumerate(plan, 1)))
        if not previously_approved and (sys.stdin is None or not confirm("需要下载 / 安装上述必要环境。", action="安装")):
            runtime.save_report(log, status="cancelled")
            raise RuntimeError("环境安装已取消；空格、任意非空输入、EOF 或非交互运行均不会开始安装。")
        runtime.record_check(log, "installation_authorized", True,
                             "已消费本次外层入口确认" if previously_approved else "用户回车同意上述修复计划")
        cache.mkdir(parents=True, exist_ok=True)
        uv = None
        if base is None:
            uv = _acquire_uv(cache, host, log, current_probe)
            base = _managed_python(uv, cache, host, log)
        executable, base_probe = base
        directory = _new_generation(base_probe["identity"])
        capabilities = base_probe.get("checks", {})
        standard_venv = all(capabilities.get(name, {}).get("ok") for name in ("venv", "ensurepip"))
        if standard_venv:
            try:
                runtime.run_command([str(executable), "-m", "venv", str(directory)], log,
                                    stage="创建应用虚拟环境", timeout=180)
            except runtime.EnvironmentFailure as exc:
                runtime.write_log(log, str(exc) + "\n保留该半成品环境，改用 uv 在另一最终目录创建环境。")
                runtime.report_data(log).setdefault("retained_failed_environments", []).append(str(directory))
                directory = _new_generation(base_probe["identity"])
                standard_venv = False
        python = environment_python(directory)
        if not standard_venv:
            uv = uv or _acquire_uv(cache, host, log, current_probe)
            env = runtime.subprocess_environment(cache=cache)
            runtime.run_command([str(uv), "--no-config", "venv", "--python", str(executable), "--no-project",
                                 "--no-python-downloads", str(directory)], log, stage="uv 创建应用环境", timeout=180, env=env)
            runtime.run_command([str(uv), "--no-config", "pip", "install", "--python", str(python),
                                 "--no-python-downloads", "--only-binary=:all:", "--default-index", jobs_isolated_index(),
                                 "pip", *dependencies], log, stage="uv 安装 pip 与应用依赖", timeout=1200, env=env)
        else:
            install_dependencies(python, dependencies, log)
        result = runtime.probe_environment(python, build=build, host=host)
        runtime.report_data(log)["candidates"].append(result)
        runtime.record_check(log, "post_install_health", bool(result.get("ok")), str(python) + "\n" + runtime.probe_detail(result))
        if not result.get("ok"):
            raise runtime.EnvironmentFailure("安装后环境复检", runtime.probe_detail(result), returncode=result.get("returncode"))
        _publish_pointer(cache, directory, result, build=build)
        runtime.save_report(log, status="ready", selected_python=str(python), selected=result, repaired=True,
                            environment=str(directory), pointer=str(_pointer(cache, build)))
        runtime.write_log(log, f"依赖复检通过，已选择新的用户环境：{python}")
        return python
    except BaseException as exc:
        state = "cancelled" if runtime.report_data(log).get("status") == "cancelled" else "failed"
        runtime.save_report(log, status=state, failure=runtime.clean_text(exc),
                            failure_type=getattr(exc, "category", type(exc).__name__))
        runtime.write_log(log, "环境准备未完成：" + runtime.clean_text(exc))
        raise


def application_command(executable: Path, arguments: list[str]) -> list[str]:
    """Find an installed package or a relocated pyz without remembering a cwd."""
    if getattr(sys, "frozen", False):
        return [sys.executable, *arguments]
    # zipimport sets __file__ to <archive>.pyz/netscope/bootstrap.py.
    archive = Path(__file__).parents[1]
    if archive.is_file() and archive.suffix.lower() == ".pyz":
        return [str(executable), str(archive), *arguments]
    return [str(executable), "-m", "netscope", *arguments]


def launch_environment() -> dict[str, str]:
    """A child needs only the current source root, never an old installation path."""
    environment = os.environ.copy()
    source = Path(__file__).resolve().parents[1]
    if source.is_dir():
        old = environment.get("PYTHONPATH", "")
        environment["PYTHONPATH"] = str(source) + (os.pathsep + old if old else "")
    environment.pop("PYTHONHOME", None)
    environment.pop("JOBSNETSCOPE_INSTALL_APPROVED", None)
    environment["JOBSNETSCOPE_ENV_READY"] = "1"
    return environment


def log_directory() -> Path:
    directory = Path.home() / "JobsNetScoper" / "logs"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def launch_gui(executable: Path, arguments: list[str], log_path: Path, *, foreground: bool = False) -> int:
    """Detach the GUI and require a fresh ready file from its shown main window."""
    environment = launch_environment()
    if foreground:
        return subprocess.call(application_command(executable, arguments), env=environment)
    if sys.platform == "win32":
        pythonw = executable.with_name("pythonw.exe")
        if pythonw.is_file():
            executable = pythonw
    command = application_command(executable, arguments)
    with tempfile.TemporaryDirectory(prefix="startup-", dir=log_path.parent) as temporary:
        ready = Path(temporary) / "ready.txt"
        environment["JOBSNETSCOPE_READY_FILE"] = str(ready)
        options: dict = {"start_new_session": True} if sys.platform != "win32" else {
            "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
        }
        with log_path.open("a", encoding="utf-8") as log:
            log.write("\nLaunching: " + repr(command) + "\n")
            log.flush()
            child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log,
                                     stderr=subprocess.STDOUT, env=environment, **options)
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if ready.is_file() and ready.read_text(encoding="utf-8").strip() == "ready":
                    say(f"JobsNetScoper 图形界面已打开。启动日志：{log_path}")
                    return 0
                code = child.poll()
                if code is not None:
                    raise RuntimeError(f"图形界面在就绪前退出（代码 {code}）。启动日志：{log_path}")
                time.sleep(0.1)
            # This is the child just created here, before it has signalled readiness.
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)
            raise RuntimeError(f"图形界面未在 20 秒内就绪，已停止本次启动。请查看：{log_path}")


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if getattr(sys, "frozen", False):
        from .cli import main as cli_main
        return cli_main(arguments)
    foreground = False
    if arguments and arguments[0] == "--foreground":
        foreground = True
        arguments.pop(0)
    # CLI users retain the console and do not need Qt for their subcommands.
    graphical = not arguments or arguments[0] == "gui"
    if not graphical:
        from .cli import main as cli_main
        return cli_main(arguments)
    if not arguments:
        arguments = ["gui"]
    path: Path | None = None
    try:
        path = log_directory() / f"launcher-{datetime.now():%Y%m%d-%H%M%S}-{os.getpid()}.log"
        with path.open("w", encoding="utf-8") as log:
            executable = prepare_environment(log)
        return launch_gui(executable, arguments, path, foreground=foreground)
    except (Exception, KeyboardInterrupt) as exc:
        say("JobsNetScoper 启动未完成：" + runtime.clean_text(exc), error=True)
        if path:
            say(f"启动日志：{path}", error=True)
            say(f"环境报告：{path.with_suffix('.environment.json')}", error=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
