"""Offline interface translations; observations and user data remain untouched.

The module can be imported by preferences/CLI without loading Qt. Catalog keys
are the original application-owned Chinese strings, not discovered host names.
"""
from __future__ import annotations

from functools import lru_cache
from importlib.resources import files
import json
import locale
import re
from string import Formatter
import sys


LANGUAGES = (
    ("简体中文", "zh_CN"), ("繁體中文", "zh_TW"), ("བོད་ཡིག", "bo"),
    ("English", "en"), ("日本語", "ja"), ("Français", "fr"),
    ("Español", "es"), ("Deutsch", "de"), ("Русский", "ru"), ("한국어", "ko"),
)
SUPPORTED_LANGUAGES = tuple(code for _, code in LANGUAGES)
_language = "zh_CN"
_choice = "zh_CN"
_font_id = None
_base_font = None
_qt_translator = None
_stock_translator = None


def normalize_language(value: object) -> str:
    """Accept BCP-47 / legacy preference codes while keeping one persisted form."""
    code = str(value or "system").split(".")[0].replace("-", "_").lower()
    if code in ("system", "auto"):
        return "system"
    base, *subtags = code.split("_")
    if base == "zh":
        if "hans" in subtags:
            return "zh_CN"
        return "zh_TW" if any(part in subtags for part in ("hant", "tw", "hk", "mo")) else "zh_CN"
    return base if base in SUPPORTED_LANGUAGES else "system"


def _macos_preferred_languages() -> list[str]:
    """Read the ordered macOS display-language preferences without a Qt dependency."""
    from ctypes import CDLL, c_bool, c_char_p, c_long, c_uint32, c_void_p, create_string_buffer

    try:
        framework = CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        signatures = (
            ("CFLocaleCopyPreferredLanguages", [], c_void_p),
            ("CFArrayGetCount", [c_void_p], c_long),
            ("CFArrayGetValueAtIndex", [c_void_p, c_long], c_void_p),
            ("CFStringGetCString", [c_void_p, c_char_p, c_long, c_uint32], c_bool),
            ("CFRelease", [c_void_p], None),
        )
        for name, arguments, result in signatures:
            function = getattr(framework, name)
            function.argtypes = arguments
            function.restype = result
    except (OSError, AttributeError):
        return []

    preferences = framework.CFLocaleCopyPreferredLanguages()
    if not preferences:
        return []

    languages = []
    utf8_encoding = 0x08000100  # kCFStringEncodingUTF8
    try:
        for index in range(framework.CFArrayGetCount(preferences)):
            value = framework.CFArrayGetValueAtIndex(preferences, index)
            buffer = create_string_buffer(256)
            if framework.CFStringGetCString(value, buffer, len(buffer), utf8_encoding):
                languages.append(buffer.value.decode("utf-8"))
    finally:
        framework.CFRelease(preferences)
    return languages


def system_language() -> str:
    """Prefer the operating system's UI language list to its region setting."""
    if sys.platform == "darwin":
        for value in _macos_preferred_languages():
            code = normalize_language(value)
            if code != "system":
                return code

    candidates = []
    try:
        from PySide6.QtCore import QLocale
        candidates.extend(QLocale.system().uiLanguages())
        candidates.append(QLocale.system().name())
    except ImportError:
        pass
    try:
        candidates.append(locale.getlocale()[0])
    except (ValueError, TypeError):
        pass
    for value in candidates:
        code = normalize_language(value)
        if code != "system":
            return code
    return "en"


def set_language(value: str) -> str:
    """Select a locale; GUI owners decide when and how their widgets retranslate."""
    global _language, _choice
    _choice = normalize_language(value)
    _language = system_language() if _choice == "system" else _choice
    return _language


def current_language() -> str:
    return _language


def language_options() -> list[tuple[str, str]]:
    return [(tr("跟随系统"), "system"), *LANGUAGES]


@lru_cache(maxsize=10)
def catalog(code: str) -> dict[str, str]:
    """Load bundled UTF-8 data through resources, including inside a .pyz."""
    path = files("netscope").joinpath("assets", "locales", code + ".json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {key: value for key, value in data.items() if isinstance(key, str) and isinstance(value, str)}


def format_number(value: int | float, decimals: int | None = None) -> str:
    """Localize visible counts without changing numeric model/sort values."""
    try:
        from PySide6.QtCore import QLocale
        loc = QLocale(_language)
        return loc.toString(value) if isinstance(value, int) else loc.toString(float(value), "f", 1 if decimals is None else decimals)
    except ImportError:
        return f"{value:,}" if isinstance(value, int) else str(value)


def format_timestamp(value: object) -> str:
    """Render a display timestamp locally; callers keep original ISO evidence."""
    raw = str(value or "")
    try:
        from PySide6.QtCore import QDateTime, QLocale, Qt
        date = QDateTime.fromString(raw, Qt.DateFormat.ISODateWithMs)
        if not date.isValid():
            date = QDateTime.fromString(raw, Qt.DateFormat.ISODate)
        if date.isValid():
            return QLocale(_language).toString(date.toLocalTime(), QLocale.FormatType.ShortFormat)
    except ImportError:
        pass
    return raw


def tr(source: str, **values) -> str:
    """Translate only a known app-owned string and interpolate named values."""
    text = source if _language == "zh_CN" else catalog(_language).get(source, catalog("en").get(source, source))
    if values:
        rendered = {key: format_number(value) if isinstance(value, (int, float)) and not isinstance(value, bool)
                    else str(value) for key, value in values.items()}
        try:
            text = text.format_map(rendered)
        except (KeyError, ValueError):
            # A damaged translation must not lose the original diagnostic.
            text = source.format_map(rendered)
    return text


@lru_cache(maxsize=1)
def _template_patterns():
    result = []
    for source in catalog("en"):
        if "{" not in source:
            continue
        # Generic composition templates are only safe at explicit tr() call
        # sites. Reverse matching them would claim arbitrary paths/diagnostics.
        if source in {"{description}…", "{phase}  {done}", "{phase}  {done} / {total}"}:
            continue
        pattern, names = "", []
        try:
            for literal, field, spec, conversion in Formatter().parse(source):
                pattern += re.escape(literal)
                if field:
                    if not field.isidentifier() or field in names:
                        raise ValueError("unsupported pattern")
                    names.append(field)
                    pattern += f"(?P<{field}>.+?)"
            if names:
                result.append((re.compile("^" + pattern + "$", re.DOTALL), source))
        except ValueError:
            continue
    return result


def translate_text(text: object, *, _depth: int = 0) -> str:
    """Translate cached UI notices; unknown backend text stays verbatim.

    Do not apply this helper to hostnames, paths, user annotations or evidence.
    """
    source = str(text or "")
    if _language == "zh_CN":
        return source
    if source in catalog(_language) or source in catalog("en"):
        return tr(source)
    # Prefixes have stronger provenance than a generic rendered template.
    for prefix in sorted((key for key in catalog("en") if key.endswith("：")), key=len, reverse=True):
        if source.startswith(prefix):
            return tr(prefix) + source[len(prefix):]
    for pattern, template in _template_patterns():
        match = pattern.fullmatch(source)
        if match:
            values = match.groupdict()
            # These fields are app-owned labels or nested app diagnostics,
            # unlike host names, URLs, MAC addresses and driver error payloads.
            if template == "ARP 发现：{state} · 已处理 {completed} / {eligible} 个直连地址 · 收到 {responses} 个地址回应。":
                if values["state"] in {"已完成", "未执行", "部分完成", "已停止", "执行失败"}:
                    values["state"] = tr(values["state"])
                for field in ("completed", "eligible", "responses"):
                    if re.fullmatch(r"[0-9]{1,5}", values[field]):
                        values[field] = int(values[field])
            nested_fields = {
                "ARP 发现未执行：{detail} 本次继续使用其他发现方式，不把无回应判为离线。": "detail",
                "ARP 发现未执行：{reason}": "reason",
                "连接请求失败：{reason}": "reason",
            }
            if template in nested_fields and _depth < 3:
                field = nested_fields[template]
                values[field] = translate_text(values[field], _depth=_depth + 1)
            return tr(template, **values)
    return source


def localized_device_name(node: dict, report_mode: str = "") -> str:
    """Translate generated roles/demo names, never observed or user names."""
    value = str(node.get("display_name") or node.get("hostname") or node.get("label") or "")
    origin = node.get("name_source")
    if origin == "manual" or (origin is None and node.get("type_source") == "manual" and node.get("display_name")):
        return value
    if node.get("kind") == "segment":
        return tr("逻辑网段")
    if origin == "demo" or ((report_mode == "demo" or node.get("demo_type")) and origin != "observed"):
        return tr(value) if value else tr("未知设备")
    if origin == "generated":
        return tr(value) if value else tr("未知设备")
    # An imported/raw name that happens to equal a UI label is still data.
    return value or tr("未命名设备")


def apply_language_font(application, language: str | None = None) -> None:
    """Register the bundled Tibetan font and apply Qt's native UI translations."""
    global _font_id, _base_font, _qt_translator, _stock_translator
    from PySide6.QtCore import QByteArray, QLibraryInfo, QLocale, QTranslator
    from PySide6.QtGui import QFont, QFontDatabase
    code = language or _language
    if _font_id is None:
        data = files("netscope").joinpath("assets", "fonts", "NotoSerifTibetan-Regular.ttf").read_bytes()
        _font_id = QFontDatabase.addApplicationFontFromData(QByteArray(data))
    if _base_font is None:
        _base_font = QFont(application.font())
    font = QFont(_base_font)
    available = set(QFontDatabase.families())
    preferred = {
        "zh_CN": ["PingFang SC", "Microsoft YaHei UI", "Noto Sans CJK SC"],
        "zh_TW": ["PingFang TC", "Microsoft JhengHei UI", "Noto Sans CJK TC"],
        "ja": ["Hiragino Sans", "Yu Gothic UI", "Noto Sans CJK JP"],
        "ko": ["Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans CJK KR"],
        "bo": ["Noto Serif Tibetan"],
    }.get(code, ["Segoe UI", "Helvetica Neue", "Noto Sans", "DejaVu Sans"])
    families = [family for family in preferred if family in available]
    families += [family for family in _base_font.families() if family not in families]
    if "Noto Serif Tibetan" not in families:
        families.append("Noto Serif Tibetan")
    font.setFamilies(families)
    # Tibetan stacks need slightly more vertical room than Latin text.
    font.setPointSizeF(max(10.5, _base_font.pointSizeF()) + (1.0 if code == "bo" else 0.0))
    application.setFont(font)
    QLocale.setDefault(QLocale(code))
    if _qt_translator is not None:
        application.removeTranslator(_qt_translator)
        _qt_translator.deleteLater()
    translator = QTranslator(application)
    if translator.load(QLocale(code), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        application.installTranslator(translator)
        _qt_translator = translator
    else:
        translator.deleteLater()
        _qt_translator = None
    if _stock_translator is None:
        class StockTranslator(QTranslator):
            """Translate common Qt dialog controls when no upstream .qm exists."""
            def isEmpty(self):
                return False

            def translate(self, context, sourceText, disambiguation=None, n=-1):
                sources = {
                    "OK": "确定", "Yes": "是", "No": "否", "Cancel": "取消",
                    "Open": "打开", "Save": "保存", "Close": "关闭", "Choose": "选择目录",
                    "File name:": "文件名", "Files of type:": "文件类型", "Look in:": "位置",
                    "Save in:": "位置", "Back": "返回", "Forward": "前进",
                    "Parent Directory": "上一级", "Create New Folder": "新建文件夹",
                    "List View": "列表视图", "Detail View": "详细视图",
                    "Name": "名称", "Size": "大小", "Type": "类型", "Date Modified": "修改时间",
                    "Computer": "计算机", "My Computer": "计算机", "Home": "主目录",
                    "Show hidden files": "显示隐藏文件", "All Files (*)": "所有文件 (*)",
                    "All files (*)": "所有文件 (*)", "Folder": "文件夹",
                    "Copy": "复制", "Select All": "全选",
                }
                source = sources.get(sourceText.replace("&", ""))
                # A Python empty string is a non-null QString: Qt treats it as
                # a successful, blank translation and stops looking. None is
                # the null QString required to reach Qt's translator or source
                # text (including menu labels and native shortcut modifiers).
                return tr(source) if source else None
        _stock_translator = StockTranslator(application)
    else:
        application.removeTranslator(_stock_translator)
    application.installTranslator(_stock_translator)
