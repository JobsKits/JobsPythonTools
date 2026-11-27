"""Native/portable build orchestration, with bounded cleanup and explicit consent."""

from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import zipapp
import zipfile

from . import __version__, bootstrap
from .console import confirm, safe_text


def project_paths() -> tuple[Path, Path]:
    source_project = Path(__file__).resolve().parents[2]
    delivery = source_project.parent
    if not (source_project / "pyproject.toml").is_file() or source_project.name != "JobsNetScoper":
        raise RuntimeError("构建必须从完整的 JobsNetScoper 源码工程启动；冻结程序/单文件 pyz 不提供构建功能。")
    return source_project, delivery


def is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        return bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)
    except FileNotFoundError:
        return False


def validate_dist(delivery: Path) -> Path:
    delivery = delivery.resolve(strict=True)
    expected = project_paths()[1].resolve(strict=True)
    if delivery != expected:
        raise RuntimeError("拒绝清理当前工程交付根目录以外的 dist。")
    dist = delivery / "dist"
    if dist.parent != delivery or dist.name != "dist" or is_link(dist):
        raise RuntimeError("拒绝清理异常输出路径或符号链接 / Windows junction。")
    if dist.exists() and not dist.is_dir():
        raise RuntimeError("dist 不是普通目录，停止构建。")
    if dist.exists():
        for root, dirs, files in os.walk(dist, followlinks=False):
            for name in dirs + files:
                if is_link(Path(root) / name):
                    # macOS bundles legitimately contain relative framework symlinks;
                    # never follow them when deleting. Reject links leaving this dist.
                    candidate = Path(root) / name
                    if not candidate.is_symlink() or not candidate.resolve().is_relative_to(dist):
                        raise RuntimeError(f"dist 包含指向外部的链接，拒绝自动清理：{candidate}")
    return dist


def _run(args: list[str], log, **kwargs) -> None:
    log.write("\n$ " + repr(args) + "\n")
    log.flush()
    subprocess.run(args, check=True, stdout=log, stderr=subprocess.STDOUT, **kwargs)


def _windows_shortcut(path: Path, *, target: Path | None = None,
                      working_directory: Path | None = None) -> str | None:
    """Only fixed literal PowerShell; values travel via environment variables."""
    powershell = shutil.which("powershell.exe") or shutil.which("pwsh.exe")
    if not powershell:
        raise RuntimeError("缺少 PowerShell，无法创建或验证 Windows 快捷方式。")
    environment = os.environ.copy()
    environment["NETSCOPE_SHORTCUT"] = str(path)
    if target is not None:
        environment["NETSCOPE_TARGET"] = str(target)
        environment["NETSCOPE_WORKDIR"] = str(working_directory or target.parent)
        script = ("$ErrorActionPreference='Stop'; "
                  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:NETSCOPE_SHORTCUT); "
                  "$s.TargetPath=$env:NETSCOPE_TARGET; $s.WorkingDirectory=$env:NETSCOPE_WORKDIR; $s.Save()")
    else:
        script = ("$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
                  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:NETSCOPE_SHORTCUT); $s.TargetPath")
    output = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-Command", script],
                            env=environment, capture_output=True, check=True, timeout=30)
    return output.stdout.decode("utf-8-sig").strip() if target is None else None


def remove_old_shortcuts(delivery: Path, dist: Path) -> None:
    names = ("JobsNetScoper.app", "JobsNetScoper.dmg") if sys.platform == "darwin" else (
        "JobsNetScoper.exe.lnk", "JobsNetScoper-Windows.zip.lnk") if os.name == "nt" else ()
    removable: list[Path] = []
    for name in names:
        path = delivery / name
        if not path.exists() and not path.is_symlink():
            continue
        if sys.platform == "darwin":
            if not path.is_symlink() or not path.resolve().is_relative_to(dist):
                raise RuntimeError(f"顶层入口被同名真实文件或无关链接占用：{path}")
        else:
            target = _windows_shortcut(path)
            if not target or not Path(target).resolve().is_relative_to(dist):
                raise RuntimeError(f"顶层入口为无关快捷方式，停止：{path}")
        removable.append(path)
    # Validate every shortcut before removing the first one.
    for path in removable:
        path.unlink()


def clean_dist(delivery: Path) -> Path:
    dist = validate_dist(delivery)
    remove_old_shortcuts(delivery, dist)
    if dist.exists():
        shutil.rmtree(dist)
    dist.mkdir()
    return dist


def portable(project: Path, destination: Path) -> Path:
    target = destination / "JobsNetScoper.pyz"
    zipapp.create_archive(project / "src", target=target, interpreter="/usr/bin/env python3",
                          compressed=True, filter=lambda p: "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo"))
    return target


def check_inputs(project: Path, delivery: Path) -> Path:
    """Missing entry points or GUI resources are rejected before cleanup."""
    from .gui.i18n import SUPPORTED_LANGUAGES
    required = [project / "src" / "__main__.py", delivery / "README.md"]
    assets = project / "src" / "netscope" / "assets"
    required.extend(assets / "icons" / name for name in ("app.svg", "desktop.svg", "phone.svg", "router.svg"))
    required.extend(assets / "flags" / (code + ".svg") for code in ("cn", "us", "jp", "fr", "es", "de", "ru", "kr"))
    required.extend(assets / "locales" / (code + ".json") for code in SUPPORTED_LANGUAGES)
    required.extend(assets / "fonts" / name for name in ("NotoSerifTibetan-Regular.ttf", "OFL-NotoSerifTibetan.txt"))
    for path in required:
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError(f"必需的源码或界面资源缺失，未清理 dist：{path}")
    return assets


def write_asset_manifest(assets: Path, target: Path) -> None:
    entries = [{"path": str(path.relative_to(assets)).replace("\\", "/"),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
               for path in sorted(assets.rglob("*")) if path.is_file() and "__pycache__" not in path.parts]
    target.write_text(json.dumps({"application": "JobsNetScoper", "version": __version__,
                                  "resource_root": "netscope/assets", "files": entries},
                                 ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def native_icon(python: Path, source: Path, target: Path, log) -> Path:
    """Render the bundled vector as a platform icon; no third-party image tool."""
    code = r"""
from pathlib import Path
import struct, sys
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
svg = QSvgRenderer(sys.argv[1])
assert svg.isValid(), 'Invalid application SVG'
def png(size):
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    svg.render(painter, QRectF(0, 0, size, size))
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, 'PNG')
    return bytes(data)
target = Path(sys.argv[2])
if target.suffix == '.ico':
    data = png(256)
    target.write_bytes(struct.pack('<HHH', 0, 1, 1) + struct.pack('<BBBBHHII', 0, 0, 0, 0, 1, 32, len(data), 22) + data)
else:
    parts = []
    for kind, size in [(b'ic07',128), (b'ic08',256), (b'ic09',512), (b'ic10',1024)]:
        data = png(size)
        parts.append(kind + struct.pack('>I',len(data)+8) + data)
    data = b''.join(parts)
    target.write_bytes(b'icns' + struct.pack('>I',len(data)+8) + data)
"""
    _run([str(python), "-c", code, str(source), str(target)], log, timeout=60)
    if not target.is_file() or target.stat().st_size < 32:
        raise RuntimeError("应用图标生成失败，未清理 dist。")
    return target


def collect_runtime_licenses(python: Path, target: Path, log) -> None:
    """Record the exact bundled wheels and copy license files that they provide.

    Some Qt wheels contain license expressions but no license body.  The manifest
    reports that literally; the delivery's LICENSES and notices are copied too.
    """
    code = r"""
from importlib import metadata
import json
from pathlib import Path
import shutil, sys
root = Path(sys.argv[1])
root.mkdir(parents=True)
packages = []
for name in ('PySide6', 'PySide6_Essentials', 'PySide6_Addons', 'shiboken6', 'scapy', 'pyinstaller'):
    distribution = metadata.distribution(name)
    copied = []
    for item in distribution.files or []:
        if not any(term in str(item).lower() for term in ('license', 'licence', 'copying')):
            continue
        source = Path(distribution.locate_file(item))
        if not source.is_file():
            continue
        folder = root / name
        folder.mkdir(exist_ok=True)
        destination = folder / (str(len(copied)).zfill(3) + '-' + source.name)
        shutil.copy2(source, destination)
        copied.append(destination.relative_to(root).as_posix())
    packages.append({'name': name, 'version': distribution.version,
                     'license_expression': distribution.metadata.get('License-Expression') or distribution.metadata.get('License'),
                     'project_urls': distribution.metadata.get_all('Project-URL') or [],
                     'license_files_from_wheel': copied})
(root / 'dependencies.json').write_text(json.dumps({'packages': packages,
    'note': 'Empty license_files_from_wheel means this wheel supplied no license body. Also read the delivery LICENSES and THIRD_PARTY_NOTICES.md.'},
    ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
"""
    _run([str(python), "-c", code, str(target)], log, timeout=60)
    if not (target / "dependencies.json").is_file():
        raise RuntimeError("原生依赖版本 / 许可清单生成失败，未清理 dist。")


def pyinstaller_command(python: Path, project: Path, root: Path, target: str,
                        icon: Path, manifest: Path) -> list[str]:
    """All resource paths are absolute and copied into the frozen package."""
    command = [str(python), "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
               "--name", "JobsNetScoper", "--icon", str(icon), "--collect-all", "scapy",
               "--hidden-import", "PySide6.QtSvg", "--hidden-import", "PySide6.QtWidgets",
               "--copy-metadata", "PySide6", "--copy-metadata", "PySide6_Essentials",
               "--copy-metadata", "PySide6_Addons", "--copy-metadata", "shiboken6",
               "--add-data", f"{project / 'src' / 'netscope' / 'assets'}:netscope/assets",
               "--add-data", f"{manifest}:netscope/assets",
               "--paths", str(project / "src"), "--distpath", str(root / "output"),
               "--workpath", str(root / "work"), "--specpath", str(root)]
    if target == "macos":
        command += ["--osx-bundle-identifier", "local.jobsnetscope.app"]
    command += [str(project / "src" / "__main__.py")]
    return command


def mac_app(built_app: Path, destination: Path) -> tuple[Path, Path]:
    """Copy PyInstaller's genuine Qt application; never open an external Terminal."""
    from .gui.i18n import SUPPORTED_LANGUAGES, catalog

    if not (built_app / "Contents" / "MacOS" / "JobsNetScoper").is_file():
        raise RuntimeError("PyInstaller 未生成完整的原生 APP。")
    app = destination / "JobsNetScoper.app"
    shutil.copytree(built_app, app, symlinks=True)
    plist = app / "Contents" / "Info.plist"
    with plist.open("rb") as stream:
        metadata = plistlib.load(stream)
    usage_key = "NSLocalNetworkUsageDescription"
    usage_text = "JobsNetScoper 需要访问局域网，以发现所选网段中的设备并显示网络拓扑。"
    bundle_languages = {"zh_CN": "zh-Hans", "zh_TW": "zh-Hant"}
    localizations = {code: bundle_languages.get(code, code) for code in SUPPORTED_LANGUAGES}
    metadata.update({"CFBundleIdentifier": "local.jobsnetscope.app", "CFBundleName": "JobsNetScoper",
                     "CFBundleDisplayName": "JobsNetScoper", "CFBundleVersion": __version__,
                     "CFBundleShortVersionString": __version__, "LSMinimumSystemVersion": "13.0",
                     "CFBundleDevelopmentRegion": "en", "CFBundleLocalizations": list(localizations.values()),
                     usage_key: catalog("en")[usage_text],
                     "NSHighResolutionCapable": True})
    with plist.open("wb") as stream:
        plistlib.dump(metadata, stream)
    resources = app / "Contents" / "Resources"
    for code, localization in localizations.items():
        directory = resources / f"{localization}.lproj"
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / "InfoPlist.strings").open("wb") as stream:
            plistlib.dump({usage_key: catalog(code)[usage_text]}, stream)
    return app, app / "Contents" / "MacOS" / "JobsNetScoper"


def verify_gui(command: list[str], directory: Path, log) -> None:
    """A real widget screenshot proves a windowed binary initialized Qt and icons."""
    screenshot = directory / "gui-smoke.png"
    result = directory / "gui-self-test.json"
    screenshot.unlink(missing_ok=True)
    result.unlink(missing_ok=True)
    environment = os.environ.copy()
    for name in ("PYTHONPATH", "PYTHONHOME", "JOBSNETSCOPE_READY_FILE"):
        environment.pop(name, None)
    # prepare_environment already checked this chosen interpreter. Source and
    # pyz entry points must route this child straight to CLI/GUI, not bootstrap
    # another environment or repeat an installation prompt.
    environment["JOBSNETSCOPE_ENV_READY"] = "1"
    _run([*command, "gui", "--demo", "--screenshot", str(screenshot), "--self-test", str(result),
          "--quit-after", "1"], log, cwd=directory, env=environment, timeout=90)
    if not screenshot.is_file() or screenshot.stat().st_size < 1024 or screenshot.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError("GUI 冒烟验证失败：没有生成有效窗口截图。")
    if not result.is_file():
        raise RuntimeError("GUI 冒烟验证失败：没有返回自检结果。")
    data = json.loads(result.read_text(encoding="utf-8"))
    if data.get("ok") is not True:
        raise RuntimeError("GUI 自检没有通过：" + safe_text(data))


def copy_readme(delivery: Path, destination: Path) -> None:
    for name in ("README.md", "LICENSE", "THIRD_PARTY_NOTICES.md"):
        path = delivery / name
        if path.is_file():
            shutil.copy2(path, destination / name)
    for name in ("LICENSES", "licenses"):
        if (delivery / name).is_dir():
            shutil.copytree(delivery / name, destination / name, dirs_exist_ok=True)


def publish_shortcuts(delivery: Path, app: Path | None, executable: Path, package: Path) -> None:
    """Publish only validated fresh artifacts; roll back a partial publication."""
    created: list[Path] = []
    try:
        if app is not None:
            for item in (app, package):
                link = delivery / item.name
                if link.exists() or link.is_symlink():
                    raise RuntimeError(f"入口被占用，拒绝覆盖：{link}")
                link.symlink_to(item.relative_to(delivery), target_is_directory=item.is_dir())
                created.append(link)
        else:
            for name, item in (("JobsNetScoper.exe.lnk", executable), ("JobsNetScoper-Windows.zip.lnk", package)):
                link = delivery / name
                if link.exists() or link.is_symlink():
                    raise RuntimeError(f"入口被占用，拒绝覆盖：{link}")
                created.append(link)
                _windows_shortcut(link, target=item)
    except Exception:
        for link in created:
            link.unlink(missing_ok=True)
        raise


def check_build_tools(target: str) -> None:
    """Check platform tools without installing system packages or touching dist."""
    if target == "macos":
        for command in ("hdiutil", "codesign", "open"):
            if not shutil.which(command):
                raise RuntimeError(f"缺少 macOS 系统工具：{command}")
    elif target == "windows" and not (shutil.which("powershell.exe") or shutil.which("pwsh.exe")):
        raise RuntimeError("缺少 PowerShell，无法安全验证和生成快捷方式。")


def show_failure_diagnostic(exc: BaseException) -> None:
    """Keep concrete pip / Qt diagnostics readable instead of flattening lines."""
    lines = str(exc).splitlines() or [type(exc).__name__]
    bootstrap.say("\n构建未完成：" + safe_text(lines[0]), error=True)
    for line in lines[1:]:
        bootstrap.say(safe_text(line), error=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JobsNetScoper GUI 本机打包：先完成环境体检，再确认清理并构建。")
    parser.add_argument("target", choices=("portable", "windows", "macos"))
    args = parser.parse_args(argv)
    log_path: Path | None = None
    report_path: Path | None = None
    try:
        if args.target == "windows" and os.name != "nt":
            raise RuntimeError("Windows EXE 必须在 Windows 本机生成。")
        if args.target == "macos" and sys.platform != "darwin":
            raise RuntimeError("macOS APP/DMG 必须在 macOS 本机生成。")
        project, delivery = project_paths()
        # Read-only boundary validation may reject an unsafe output path, but no
        # old output or shortcut is removed during environment preparation.
        validate_dist(delivery)
        stamp = datetime.now().strftime("%Y.%m.%d %H-%M-%S")
        logs = delivery / "build-logs"
        logs.mkdir(exist_ok=True)
        log_path = logs / f"build-{stamp}-{os.getpid()}.log"
        bootstrap.say(f"\nJobsNetScoper {__version__} · 环境体检 · {args.target}")
        bootstrap.say(f"源码：{project}\n体检日志：{log_path}")
        bootstrap.say("先检查并准备兼容的 Python、Qt、Scapy 和构建依赖；环境通过后再确认本次构建。")
        with log_path.open("w", encoding="utf-8") as log, tempfile.TemporaryDirectory(prefix="jobsnetscope-build-") as temporary:
            root = Path(temporary)
            # A single environment provider chooses and repairs the interpreter.
            # The build layer neither creates a venv nor invokes pip itself.
            try:
                python = bootstrap.prepare_environment(log, build=args.target != "portable")
            finally:
                report_path = bootstrap.environment_report_path(log)
            if report_path:
                bootstrap.say(f"环境报告：{report_path}")
            try:
                assets = check_inputs(project, delivery)
            except Exception as exc:
                bootstrap.record_environment_check(log, "build_resources", False, str(exc))
                raise
            bootstrap.record_environment_check(log, "build_resources", True, "源码入口、README 与内置 SVG 图标完整。")
            bootstrap.say("正在验证源码 GUI（演示数据，不访问网络）……")
            try:
                verify_gui([str(python), str(project / "src")], root, log)
            except Exception as exc:
                bootstrap.record_environment_check(log, "source_gui", False, str(exc))
                raise
            # Keep the actual preflight evidence even if the build is cancelled.
            evidence = []
            for source_name, suffix in (("gui-smoke.png", ".png"), ("gui-self-test.json", ".json")):
                target = logs / (log_path.stem + "-source-gui" + suffix)
                shutil.copy2(root / source_name, target)
                evidence.append(str(target))
                (root / source_name).unlink()
            bootstrap.record_environment_check(log, "source_gui", True, "演示 GUI 自检通过；证据：" + "; ".join(evidence))
            try:
                check_build_tools(args.target)
            except Exception as exc:
                bootstrap.record_environment_check(log, "native_tools", False, str(exc))
                raise
            bootstrap.record_environment_check(log, "native_tools", True,
                                              "可移动包无需原生构建工具。" if args.target == "portable" else "原生构建系统工具可用。")
            manifest = root / "asset-manifest.json"
            write_asset_manifest(assets, manifest)
            icon = None
            if args.target != "portable":
                try:
                    collect_runtime_licenses(python, root / "THIRD_PARTY_RUNTIME", log)
                    icon = native_icon(python, assets / "icons" / "app.svg",
                                       root / ("JobsNetScoper.ico" if args.target == "windows" else "JobsNetScoper.icns"), log)
                except Exception as exc:
                    bootstrap.record_environment_check(log, "native_assets", False, str(exc))
                    raise
                bootstrap.record_environment_check(log, "native_assets", True, "应用图标与依赖许可清单已验证。")
            bootstrap.say("\n环境体检通过：兼容解释器、依赖、源码 GUI 和本次构建资源均已就绪。")
            bootstrap.say(f"构建解释器：{python}\n输出：{delivery / 'dist'}")
            bootstrap.say("现在确认后，才删除本应用 dist 中全部旧产物和指向它们的旧入口；源码、报告及构建日志保留。")
            bootstrap.say("构建成功并通过 GUI 验证后创建顶层入口、打开产物目录并启动本次生成的软件。")
            if sys.stdin is None or not confirm("环境已通过，确认清理旧产物并执行本次构建？"):
                raise RuntimeError("构建已取消；没有清理旧产物。已准备的环境、体检报告和日志已保留。")
            # Dependencies, the source GUI, tools and resources have all passed;
            # only the final build confirmation grants this bounded cleanup.
            dist = clean_dist(delivery)
            destination = dist / stamp
            destination.mkdir()
            archive = portable(project, destination)
            shutil.copy2(manifest, destination / manifest.name)
            verify_gui([str(python), str(archive)], root, log)
            # The native self-test must create its own evidence, not reuse pyz files.
            for name in ("gui-smoke.png", "gui-self-test.json"):
                shutil.copy2(root / name, destination / ("portable-" + name))
                (root / name).unlink()
            if args.target == "portable":
                bootstrap.say(f"已生成并完成 GUI 冒烟验证：{archive}\n运行：python \"{archive}\"\n日志：{log_path}")
                return 0
            _run(pyinstaller_command(python, project, root, args.target, icon, manifest), log, cwd=project)
            app: Path | None = None
            if args.target == "windows":
                runtime = destination / "JobsNetScoper-Windows"
                shutil.copytree(root / "output" / "JobsNetScoper", runtime)
                executable = runtime / "JobsNetScoper.exe"
                package = destination / "JobsNetScoper-Windows.zip"
                copy_readme(delivery, runtime)
                shutil.copytree(root / "THIRD_PARTY_RUNTIME", runtime / "THIRD_PARTY_RUNTIME")
                verify_gui([str(executable)], root, log)
                with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as bundle:
                    for file in runtime.rglob("*"):
                        if file.is_file():
                            bundle.write(file, file.relative_to(destination))
            else:
                app, executable = mac_app(root / "output" / "JobsNetScoper.app", destination)
                copy_readme(delivery, app / "Contents" / "Resources")
                shutil.copytree(root / "THIRD_PARTY_RUNTIME", app / "Contents" / "Resources" / "THIRD_PARTY_RUNTIME")
                _run(["/usr/bin/codesign", "--force", "--deep", "--sign", "-", str(app)], log)
                _run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)], log)
                verify_gui([str(executable)], root, log)
                dmg_source = root / "dmg-source"
                dmg_source.mkdir()
                shutil.copytree(app, dmg_source / app.name, symlinks=True)
                (dmg_source / "Applications").symlink_to("/Applications", target_is_directory=True)
                copy_readme(delivery, dmg_source)
                package = destination / "JobsNetScoper.dmg"
                _run(["/usr/bin/hdiutil", "create", "-volname", "JobsNetScoper", "-srcfolder", str(dmg_source),
                      "-ov", "-format", "UDZO", str(package)], log)
                _run(["/usr/bin/hdiutil", "verify", str(package)], log)
            if not package.is_file() or package.stat().st_size == 0 or not executable.is_file():
                raise RuntimeError("最终产物验证失败；不会创建新入口或启动旧包。")
            for name in ("gui-smoke.png", "gui-self-test.json"):
                shutil.copy2(root / name, destination / ("native-" + name))
            publish_shortcuts(delivery, app, executable, package)
            bootstrap.say(f"\n已生成并通过本机 GUI 冒烟验证：{package}\n日志：{log_path}")
            if args.target == "windows":
                os.startfile(str(destination))
                subprocess.Popen([str(executable)], cwd=executable.parent,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
            else:
                subprocess.run(["/usr/bin/open", str(destination)], check=True)
                subprocess.run(["/usr/bin/open", str(app)], check=True)
            return 0
    except (Exception, KeyboardInterrupt) as exc:
        show_failure_diagnostic(exc)
        if report_path:
            bootstrap.say(f"环境报告：{report_path}", error=True)
        if log_path:
            bootstrap.say(f"日志：{log_path}", error=True)
        # Direct CLI users already have a terminal. Platform entry scripts own
        # the one optional failure pause for a double-click launch.
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
