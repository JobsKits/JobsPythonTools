# -*- mode: python ; coding: utf-8 -*-
import os
import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_delvewheel_libs_directory,
    collect_submodules,
)

project = Path(SPECPATH).resolve()
with (project / "pyproject.toml").open("rb") as file:
    version = tomllib.load(file)["project"]["version"]

name = "JobsScreenCapture"
signing_identity = None
if sys.platform == "darwin":
    signing_identity = os.environ.get("JOBS_SCREEN_CAPTURE_MAC_SIGNING_IDENTITY", "").strip() or None
av_data, av_binaries = collect_delvewheel_libs_directory("av")
audio_imports = {
    "darwin": ["ScreenCaptureKit", "CoreMedia", "Foundation", "objc"],
    "win32": ["_portaudiowpatch"],
}
analysis = Analysis(
    [str(project / "scripts" / "launch.py" / "launch.py")],
    pathex=[str(project / "src")],
    binaries=av_binaries,
    datas=av_data,
    hiddenimports=[
        "PySide6.QtMultimedia",
        "PySide6.QtNetwork",
        *audio_imports.get(sys.platform, ()),
        *collect_submodules("av", on_error="raise"),
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
python_archive = PYZ(analysis.pure)
executable = EXE(
    python_archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name=name,
    console=False,
    strip=False,
    upx=False,
    argv_emulation=False,
    codesign_identity=signing_identity,
)
app_files = COLLECT(
    executable, analysis.binaries, analysis.datas, strip=False, upx=False, name=name
)
if sys.platform == "darwin":
    app = BUNDLE(
        app_files,
        name=f"{name}.app",
        bundle_identifier="com.jobskits.screencapture",
        info_plist={
            "CFBundleDisplayName": "Jobs Screen Capture",
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "LSUIElement": True,
            "NSHighResolutionCapable": True,
            "NSAudioCaptureUsageDescription": "录制所选屏幕区域时，保存系统正在播放的声音。",
        },
    )
