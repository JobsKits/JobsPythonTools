"""Native global shortcuts, capture permission and window bounds."""

import ctypes as ct
import plistlib
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QRect, QTimer
from PySide6.QtGui import QGuiApplication

MACOS = sys.platform == "darwin"
WINDOWS = sys.platform == "win32"
KEYS = {
    key: code
    for key, code in zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        (
            0,
            11,
            8,
            2,
            14,
            3,
            5,
            4,
            34,
            38,
            40,
            37,
            46,
            45,
            31,
            35,
            12,
            15,
            1,
            17,
            32,
            9,
            13,
            7,
            16,
            6,
        ),
        strict=True,
    )
}
KEYS.update(
    {str(i): code for i, code in enumerate((29, 18, 19, 20, 21, 23, 22, 26, 28, 25))}
)
MODIFIERS = {
    "Ctrl": (1 << 12, 0x0002),
    "Cmd": (1 << 8, 0x0008),
    "Alt": (1 << 11, 0x0001),
    "Shift": (1 << 9, 0x0004),
}


def parse_shortcut(text: str) -> tuple[str, int, int]:
    parts = [part.strip().capitalize() for part in text.split("+")]
    key = parts[-1].upper()
    modifiers = parts[:-1]
    allowed = MODIFIERS.keys() if MACOS else MODIFIERS.keys() - {"Cmd"}
    if (
        key not in KEYS
        or not set(modifiers) <= allowed
        or len(set(modifiers)) != len(modifiers)
        or not set(modifiers) & {"Ctrl", "Alt", "Cmd"}
    ):
        raise ValueError("请输入带 Ctrl、Alt 或 Cmd（限 MacOS）的字母或数字组合。")
    platform_index = 0 if MACOS else 1
    flags = sum(MODIFIERS[name][platform_index] for name in modifiers)
    ordered = [name for name in MODIFIERS if name in modifiers]
    return "+".join([*ordered, key]), KEYS[key] if MACOS else ord(key), flags


def _fourcc(value: str) -> int:
    return int.from_bytes(value.encode("ascii"), "big")


def _bind(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype = result
    function.argtypes = list(arguments)
    return function


class _HotKeyID(ct.Structure):
    _fields_ = [("signature", ct.c_uint32), ("id", ct.c_uint32)]


class _EventType(ct.Structure):
    _fields_ = [("eventClass", ct.c_uint32), ("eventKind", ct.c_uint32)]


class _MacHotkeys:
    def __init__(self, dispatch):
        carbon = ct.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        pointer = ct.c_void_p
        uint = ct.c_uint32
        callback_type = ct.CFUNCTYPE(ct.c_int32, pointer, pointer, pointer)
        self._target = _bind(carbon, "GetApplicationEventTarget", pointer)()
        self._parameter = _bind(
            carbon,
            "GetEventParameter",
            ct.c_int32,
            pointer,
            uint,
            uint,
            ct.POINTER(uint),
            ct.c_size_t,
            ct.POINTER(ct.c_size_t),
            pointer,
        )
        self._register = _bind(
            carbon,
            "RegisterEventHotKey",
            ct.c_int32,
            uint,
            uint,
            _HotKeyID,
            pointer,
            uint,
            ct.POINTER(pointer),
        )
        self._unregister = _bind(carbon, "UnregisterEventHotKey", ct.c_int32, pointer)
        self._remove = _bind(carbon, "RemoveEventHandler", ct.c_int32, pointer)
        install = _bind(
            carbon,
            "InstallEventHandler",
            ct.c_int32,
            pointer,
            callback_type,
            uint,
            ct.POINTER(_EventType),
            pointer,
            ct.POINTER(pointer),
        )
        self._signature = _fourcc("JScp")
        self._keys = {}
        self._handler = pointer()

        @callback_type
        def receive(_call, event, _context):
            identifier = _HotKeyID()
            result = self._parameter(
                event,
                _fourcc("----"),
                _fourcc("hkid"),
                None,
                ct.sizeof(identifier),
                None,
                ct.byref(identifier),
            )
            if result == 0 and identifier.signature == self._signature:
                dispatch(identifier.id)
                return 0
            return -9874  # eventNotHandledErr

        self._callback = receive
        event = _EventType(_fourcc("keyb"), 5)  # kEventHotKeyPressed
        status = install(
            self._target,
            self._callback,
            1,
            ct.byref(event),
            None,
            ct.byref(self._handler),
        )
        if status:
            raise RuntimeError(f"无法初始化 MacOS 全局快捷键（{status}）。")

    def register(self, identifier, key, flags):
        reference = ct.c_void_p()
        status = self._register(
            key,
            flags,
            _HotKeyID(self._signature, identifier),
            self._target,
            1,
            ct.byref(reference),
        )  # kEventHotKeyExclusive
        if not status:
            self._keys[identifier] = reference
        return status == 0

    def unregister(self, identifier):
        reference = self._keys.pop(identifier, None)
        if reference is not None:
            self._unregister(reference)

    def close(self):
        for identifier in tuple(self._keys):
            self.unregister(identifier)
        self._remove(self._handler)


class _WindowsHotkeys(QAbstractNativeEventFilter):
    def __init__(self, app, dispatch):
        from ctypes import wintypes as wt

        super().__init__()
        user32 = ct.WinDLL("user32", use_last_error=True)
        self._register = _bind(
            user32, "RegisterHotKey", wt.BOOL, wt.HWND, ct.c_int, wt.UINT, wt.UINT
        )
        self._unregister = _bind(user32, "UnregisterHotKey", wt.BOOL, wt.HWND, ct.c_int)
        self._message_type = wt.MSG
        self._app = app
        self._dispatch = dispatch
        self._keys = set()
        app.installNativeEventFilter(self)

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in {b"windows_dispatcher_MSG", b"windows_generic_MSG"}:
            event = self._message_type.from_address(int(message))
            if event.message == 0x0312 and event.wParam in self._keys:  # WM_HOTKEY
                self._dispatch(event.wParam)
                return True, 0
        return False, 0

    def register(self, identifier, key, flags):
        registered = bool(self._register(None, identifier, flags | 0x4000, key))
        if registered:
            self._keys.add(identifier)
        return registered

    def unregister(self, identifier):
        if identifier in self._keys:
            self._unregister(None, identifier)
            self._keys.remove(identifier)

    def close(self):
        for identifier in tuple(self._keys):
            self.unregister(identifier)
        self._app.removeNativeEventFilter(self)


class GlobalShortcuts:
    def __init__(self, app, actions):
        self._actions = actions
        if MACOS:
            self._backend = _MacHotkeys(self._dispatch)
        elif WINDOWS:
            self._backend = _WindowsHotkeys(app, self._dispatch)
        else:
            raise RuntimeError("全局快捷键仅适用于 MacOS 和 WindowsOS。")

    def _dispatch(self, identifier):
        action = self._actions.get(identifier)
        if action is not None:
            QTimer.singleShot(0, action)

    def register(self, identifier, shortcut):
        _, key, flags = parse_shortcut(shortcut)
        return self._backend.register(identifier, key, flags)

    def register_escape(self, identifier):
        return self._backend.register(identifier, 53 if MACOS else 0x1B, 0)

    def unregister(self, identifier):
        self._backend.unregister(identifier)

    def close(self):
        self._backend.close()


def screen_permission(request=False):
    if not MACOS:
        return True
    graphics = ct.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    preflight = _bind(graphics, "CGPreflightScreenCaptureAccess", ct.c_bool)
    if granted := preflight():
        return granted
    if not request:
        return False
    authorize = _bind(graphics, "CGRequestScreenCaptureAccess", ct.c_bool)
    return authorize()


def _mac_windows():
    pointer = ct.c_void_p
    graphics = ct.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    foundation = ct.CDLL(
        "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
    )
    window_list = _bind(
        graphics, "CGWindowListCopyWindowInfo", pointer, ct.c_uint32, ct.c_uint32
    )
    serialize = _bind(
        foundation,
        "CFPropertyListCreateData",
        pointer,
        pointer,
        pointer,
        ct.c_long,
        ct.c_ulong,
        pointer,
    )
    length = _bind(foundation, "CFDataGetLength", ct.c_long, pointer)
    data = _bind(foundation, "CFDataGetBytePtr", pointer, pointer)
    release = _bind(foundation, "CFRelease", None, pointer)
    records = window_list(1 | 16, 0)  # on-screen windows, excluding desktop elements
    if not records:
        return []
    try:
        encoded = serialize(
            None, records, 100, 0, None
        )  # kCFPropertyListXMLFormat_v1_0
        if not encoded:
            return []
        try:
            windows = plistlib.loads(ct.string_at(data(encoded), length(encoded)))
        finally:
            release(encoded)
    finally:
        release(records)

    result = []
    for window in windows:
        if window.get("kCGWindowLayer") != 0 or window.get("kCGWindowAlpha", 0) <= 0:
            continue
        bounds = window["kCGWindowBounds"]
        rect = QRect(*(round(bounds[key]) for key in ("X", "Y", "Width", "Height")))
        if rect.width() >= 16 and rect.height() >= 16:
            result.append(rect)
    return result


def _windows_windows():
    from ctypes import wintypes as wt

    class MonitorInfo(ct.Structure):
        _fields_ = [
            ("cbSize", wt.DWORD),
            ("rcMonitor", wt.RECT),
            ("rcWork", wt.RECT),
            ("dwFlags", wt.DWORD),
        ]

    user32 = ct.WinDLL("user32")
    dwm = ct.WinDLL("dwmapi")
    callback_type = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    enumerate_windows = _bind(user32, "EnumWindows", wt.BOOL, callback_type, wt.LPARAM)
    visible = _bind(user32, "IsWindowVisible", wt.BOOL, wt.HWND)
    minimized = _bind(user32, "IsIconic", wt.BOOL, wt.HWND)
    monitor_from_window = _bind(
        user32, "MonitorFromWindow", wt.HMONITOR, wt.HWND, wt.DWORD
    )
    monitor_info = _bind(
        user32, "GetMonitorInfoW", wt.BOOL, wt.HMONITOR, ct.POINTER(MonitorInfo)
    )
    window_attribute = _bind(
        dwm,
        "DwmGetWindowAttribute",
        ct.c_long,
        wt.HWND,
        wt.DWORD,
        ct.c_void_p,
        wt.DWORD,
    )
    geometries = [screen.geometry() for screen in QGuiApplication.screens()]
    screens = {(geometry.x(), geometry.y()): geometry for geometry in geometries}
    result = []

    @callback_type
    def collect(window, _context):
        if not visible(window) or minimized(window):
            return True
        cloaked = wt.DWORD()
        window_attribute(window, 14, ct.byref(cloaked), ct.sizeof(cloaked))
        bounds = wt.RECT()
        if cloaked.value or window_attribute(
            window, 9, ct.byref(bounds), ct.sizeof(bounds)
        ):
            return True
        monitor = MonitorInfo()
        monitor.cbSize = ct.sizeof(monitor)
        if not monitor_info(monitor_from_window(window, 2), ct.byref(monitor)):
            return True
        native = monitor.rcMonitor
        geometry = screens.get((native.left, native.top))
        if geometry is not None:
            sx = geometry.width() / (native.right - native.left)
            sy = geometry.height() / (native.bottom - native.top)
            left = native.left + round((bounds.left - native.left) * sx)
            top = native.top + round((bounds.top - native.top) * sy)
            width = round((bounds.right - bounds.left) * sx)
            height = round((bounds.bottom - bounds.top) * sy)
            if width >= 16 and height >= 16:
                result.append(QRect(left, top, width, height))
        return True

    enumerate_windows(collect, 0)
    return result


def visible_windows():
    try:
        if MACOS:
            return _mac_windows()
        if WINDOWS:
            return _windows_windows()
    except (OSError, ValueError, KeyError, AttributeError):
        return []
    return []
