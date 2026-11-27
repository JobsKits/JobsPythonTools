"""Small terminal helpers. Confirmation never treats EOF/whitespace as consent."""

from __future__ import annotations

import os
import re
import sys


def safe_text(value: object) -> str:
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(value))


def _colors() -> bool:
    if os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            kernel = ctypes.windll.kernel32
            kernel.GetStdHandle.restype = wintypes.HANDLE
            handle = kernel.GetStdHandle(-11)
            mode = wintypes.DWORD()
            if not kernel.GetConsoleMode(handle, ctypes.byref(mode)):
                return False
            return bool(kernel.SetConsoleMode(handle, mode.value | 0x0004))
        except (AttributeError, OSError):
            return False
    return True


def question(text: str) -> str:
    if not sys.stdin.isatty():
        raise RuntimeError("当前没有交互输入，已停止。请在终端运行，或使用带完整参数的命令。")
    prompt = f"\033[1;36m{text}\033[0m" if _colors() else text
    try:
        return input(prompt)
    except EOFError as exc:
        raise RuntimeError("未收到输入，已取消。") from exc


def confirm(text: str, *, action: str = "继续") -> bool:
    if not sys.stdin.isatty():
        return False
    if _colors():
        prompt = (f"\033[1;36m{text}\033[0m "
                  f"\033[1;32m直接回车{action}\033[0m；"
                  "\033[1;31m输入任意字符后回车取消\033[0m：")
    else:
        prompt = f"{text} 直接回车{action}；输入任意字符后回车取消："
    try:
        return input(prompt) == ""
    except EOFError:
        return False

