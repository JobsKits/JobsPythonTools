"""账户窗口的原生玻璃材质与辅助功能降级。Created by Jobs."""

import ctypes as C
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication


class _Rect(C.Structure):
    _fields_ = [(key, C.c_double) for key in ('x', 'y', 'width', 'height')]


class _MacMaterial:
    def __init__(self, panel):
        self.objc = C.CDLL('/usr/lib/libobjc.A.dylib')
        for function in (self.objc.objc_getClass, self.objc.sel_registerName):
            function.argtypes = [C.c_char_p]
            function.restype = C.c_void_p
        self.workspace = self.send(self.objc.objc_getClass(b'NSWorkspace'), 'sharedWorkspace')
        self.effect = None
        # 在 Qt 创建原生窗口前申请 alpha 通道，切换主题时不重建窗口。
        panel.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def send(self, receiver, selector, *args, result=C.c_void_p):
        signature = C.CFUNCTYPE(result, C.c_void_p, C.c_void_p, *(type(arg) for arg in args))
        function = signature(('objc_msgSend', self.objc))
        return function(receiver, self.objc.sel_registerName(selector.encode()), *args)

    def allowed(self):
        return bool(self.workspace) and not any(
            self.send(self.workspace, selector, result=C.c_bool) for selector in (
                'accessibilityDisplayShouldReduceTransparency',
                'accessibilityDisplayShouldIncreaseContrast',
            )
        )

    def update(self, panel, enabled, dark):
        if enabled and not self.effect:
            content = int(panel.winId())
            host = self.send(content, 'superview')
            window = self.send(content, 'window')
            if not host or not window:
                return False
            # 背景在 Qt 内容视图下方，避免拦截输入或替换 Qt 持有的 contentView。
            frame = _Rect(0, 0, panel.width(), panel.height())
            effect = self.send(self.objc.objc_getClass(b'NSVisualEffectView'), 'new')
            if not effect:
                return False
            self.send(effect, 'setFrame:', frame, result=None)
            self.send(effect, 'setAutoresizingMask:', C.c_ulong(2 | 16), result=None)
            self.send(effect, 'setBlendingMode:', C.c_long(0), result=None)  # behindWindow
            self.send(effect, 'setMaterial:', C.c_long(7), result=None)  # sidebar
            self.send(effect, 'setState:', C.c_long(1), result=None)  # active
            glass = self.send(self.objc.objc_getClass(b'NSGlassEffectView'), 'new')
            if glass:
                self.send(glass, 'setFrame:', frame, result=None)
                self.send(glass, 'setAutoresizingMask:', C.c_ulong(2 | 16), result=None)
                self.send(glass, 'setCornerRadius:', C.c_double(0), result=None)
                self.send(effect, 'addSubview:', C.c_void_p(glass), result=None)
                self.send(glass, 'release', result=None)
            # 挂载材质后，空标题的文本框仍会挡住三个原生按钮，切走主题后也要保持隐藏。
            self.send(window, 'setTitleVisibility:', C.c_long(1), result=None)  # NSWindowTitleHidden
            self.send(host, 'addSubview:positioned:relativeTo:', C.c_void_p(effect),
                      C.c_long(-1), C.c_void_p(content), result=None)
            self.send(effect, 'release', result=None)
            self.effect = effect
        if self.effect:
            self.send(self.effect, 'setHidden:', C.c_bool(not enabled), result=None)
        return enabled


class _WindowsMaterial:
    def allowed(self):
        import winreg

        class HighContrast(C.Structure):
            _fields_ = [('size', C.c_uint), ('flags', C.c_uint), ('scheme', C.c_wchar_p)]

        contrast = HighContrast(C.sizeof(HighContrast))
        if not C.windll.user32.SystemParametersInfoW(0x0042, contrast.size, C.byref(contrast), 0):
            return False
        if contrast.flags & 1:
            return False
        key = r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as prefs:
            return bool(winreg.QueryValueEx(prefs, 'EnableTransparency')[0])

    def update(self, panel, enabled, dark):
        # 保留系统标题栏，Qt 客户区使用不透明配色。
        if sys.getwindowsversion().build < 22621:
            return False
        hwnd = C.c_void_p(int(panel.winId()))
        for attribute, value in ((20, int(enabled and dark)), (38, 3 if enabled else 1)):
            data = C.c_int(value)
            C.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, C.byref(data), C.sizeof(data))
        return False


class Backdrop:
    def __init__(self, panel):
        self.panel = panel
        self.native = None
        self.decorated = False
        self.dark = False
        self.translucent = False
        platform = QApplication.platformName()
        try:
            if platform == 'cocoa' and sys.platform == 'darwin':
                self.native = _MacMaterial(panel)
            elif platform == 'windows' and sys.platform == 'win32':
                self.native = _WindowsMaterial()
        except (OSError, AttributeError):
            pass
        # Qt 6.8 没有跨平台的减少透明度通知，仅在使用材质时复查。
        self.timer = QTimer(panel, interval=1500)
        self.timer.timeout.connect(self.refresh)

    def apply(self, glass, dark):
        self.glass = glass
        if glass and self.native:
            self.timer.start()
        else:
            self.timer.stop()
        self.refresh(dark)

    def refresh(self, dark=None):
        if dark is None:
            dark = self.dark
        try:
            enabled = self.glass and (not self.native or self.native.allowed())
        except (OSError, AttributeError):
            enabled = False
        if (enabled, dark) == (self.decorated, self.dark):
            return
        if self.native and (enabled or self.decorated):
            try:
                self.translucent = self.native.update(self.panel, enabled, dark)
            except (OSError, AttributeError):
                self.translucent = False
        self.decorated, self.dark = enabled, dark
        self.panel.style_panel(enabled, dark)
