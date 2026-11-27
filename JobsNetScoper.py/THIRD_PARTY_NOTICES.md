# Third-party components and original assets

The supplied source ZIP and JobsNetScoper.pyz contain JobsNetScoper's Python source, its original SVG icons, offline interface translation catalogs, documentation, and the Noto Serif Tibetan font described below. They do not embed third-party Python packages or a Python/Qt runtime. JobsNetScoper's original code and icons are provided under the MIT license in LICENSE. The bundled Tibetan text font is a separately licensed third-party asset; no commercial icon pack, emoji font, or downloaded raster icon is redistributed.

## Runtime and build dependencies

| Component | Use | Version tested | Upstream |
| --- | --- | --- | --- |
| Python | Interpreter / bootstrap | GUI: 3.12.14, 3.13.5, 3.13.18; incompatible-parent repair: 3.15.2 | https://www.python.org/ |
| PySide6 / shiboken6 / Qt | Native Widgets, graphics view, SVG | 6.10.3 | https://doc.qt.io/qtforpython-6.10/ |
| Scapy | Capture / PCAP metadata parsing; prepared with the GUI | 2.8.0 | https://github.com/secdev/scapy |
| PyInstaller | Native build tooling | 6.22.3 | https://pyinstaller.org/ |
| uv | Private Python / virtual environment preparation, when needed | Compatible local release or official stable release resolved at acquisition | https://docs.astral.sh/uv/ |

PySide6's upstream distribution provides open-source and commercial licensing choices; the installed wheel metadata identifies LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only. See the applicable version's upstream terms and Qt component notices. The unmodified GNU license texts in LICENSES are supplied for reference; they do not relicense JobsNetScoper's MIT source or replace third-party notices.

Scapy's upstream LICENSE identifies GPL version 2. PyInstaller supplies its own license and bootloader exception. Python and Qt's bundled third-party components have their own notices. Npcap is not included or installed by this package; obtain it separately from https://npcap.com/ when needed.

uv is not embedded in this source archive. When no suitable environment is available, the bootstrap resolves the current stable uv release from Astral’s upstream distribution; standalone archives are verified before extraction. uv is dual-licensed under MIT or Apache-2.0 (https://github.com/astral-sh/uv). Managed CPython distributions come from Astral's python-build-standalone project (https://github.com/astral-sh/python-build-standalone), with Python and bundled dependency notices retained in the installed distribution. These are not Python.org installer builds. Dependencies are kept in the user's JobsNetScoper cache rather than the source ZIP.

Native builds include Python, Qt/PySide6, Scapy, offline interface translation catalogs, and the bundled Tibetan font. The builder copies this file, LICENSES and available installed distribution license files into the resulting runtime, and records actual dependency versions in THIRD_PARTY_RUNTIME. If an installed wheel provides no license body, the manifest says so explicitly; it does not fabricate missing texts. Keep the exact runtime component notices and corresponding upstream source availability when redistributing your built binary.

## Bundled Noto Serif Tibetan font

| Item | Attribution |
| --- | --- |
| Font | Noto Serif Tibetan Regular |
| Version | 2.001, unmodified |
| Copyright | Copyright 2018 Google LLC. All Rights Reserved. |
| License | SIL Open Font License, Version 1.1 |
| Font file | `JobsNetScoper/src/netscope/assets/fonts/NotoSerifTibetan-Regular.ttf` |
| License beside the font | `JobsNetScoper/src/netscope/assets/fonts/OFL-NotoSerifTibetan.txt` |
| Top-level license copy | `LICENSES/OFL-NotoSerifTibetan.txt` |
| Source distribution used | `fonts-noto-core` system package |
| Upstream source collection | https://github.com/notofonts/noto-fonts |
| Current Tibetan project | https://github.com/notofonts/tibetan |

This font is redistributed with the source archive and portable PYZ, and is included as an application resource in native builds. It supports offline Tibetan text shaping and fallback without requiring the user to download a font. The application loads the original font data; the font is not renamed or modified.

The unmodified copyright and OFL 1.1 text accompany the font in both paths listed above. Retain the font's notice and license when redistributing it. The font remains under OFL 1.1 and is not relicensed under JobsNetScoper's MIT license. For the full conditions, use the supplied license text.

## Original SVG assets

All files under JobsNetScoper/src/netscope/assets/icons were authored for this application. They use simple device geometry with consistent outlines and are not copied from a branded icon library. They share the project's MIT license. Qt control arrow/check glyphs are also authored in the application source.

The eight SVG files under `JobsNetScoper/src/netscope/assets/flags` are original geometric flag constructions, distributed under the project's MIT license. They are rendered as offline language-selector badges, without redistributing an emoji font or third-party SVG code. Their construction references and language mapping are documented in `assets/flags/FLAG_ASSETS.md`. The Spanish badge uses the plain red/yellow/red variant without a coat of arms.

## Source and license references

- Qt for Python source: https://code.qt.io/pyside/pyside-setup.git/
- Qt source: https://code.qt.io/qt/
- Qt for Python licenses: https://doc.qt.io/qtforpython-6.10/licenses.html
- Qt licensing overview: https://doc.qt.io/qt-6.10/licensing.html
- GNU LGPLv3: https://www.gnu.org/licenses/lgpl-3.0.html
- GNU GPLv3: https://www.gnu.org/licenses/gpl-3.0.html
- GNU GPLv2: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
- Scapy license: https://github.com/secdev/scapy/blob/master/LICENSE
- PyInstaller license: https://pyinstaller.org/en/stable/license.html
- Noto Serif Tibetan source: https://github.com/notofonts/tibetan
- Bundled Noto font collection: https://github.com/notofonts/noto-fonts
