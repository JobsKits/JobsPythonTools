"""Small terminal helpers. Confirmation never treats EOF/whitespace as consent."""

from __future__ import annotations

import os
import re
import sys


def safe_text(value: object) -> str:
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(value))


def _colors() -> bool:
    if (not sys.stdin.isatty() or not sys.stdout.isatty() or "NO_COLOR" in os.environ
            or os.environ.get("PLAIN_OUTPUT") == "1" or os.environ.get("IS_SOURCETREE_RUNTIME") == "1"
            or any(key.upper().startswith(("SOURCETREE", "SOURCE_TREE")) for key in os.environ)
            or os.environ.get("TERM") == "dumb" or (os.name != "nt" and not os.environ.get("TERM"))):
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
    prompt = f"\033[1;31m{text}\033[0m" if _colors() else text
    try:
        return input(prompt)
    except EOFError as exc:
        raise RuntimeError("未收到输入，已取消。") from exc


def _posix_number_key(fd: int) -> str:
    import select

    key = os.read(fd, 1)
    if key != b"\x1b":
        if not key:
            raise KeyboardInterrupt
        return key.decode("ascii", errors="replace")
    sequence = bytearray()
    while len(sequence) < 8 and select.select([fd], [], [], 0.15)[0]:
        byte = os.read(fd, 1)
        if not byte:
            break
        sequence.extend(byte)
        if len(sequence) > 1 and b"@" <= byte <= b"~":
            if re.fullmatch(rb"\[D|OD|\[1;[2-8]D", sequence):
                return "left"
            break
    raise KeyboardInterrupt


def _windows_number_key() -> str:
    import msvcrt

    key = msvcrt.getwch()
    if key in ("\x00", "\xe0"):
        return "left" if msvcrt.getwch() == "K" else ""
    return key


def _discard_number_keys(fd: int | None) -> None:
    import time

    deadline = time.monotonic() + 2
    if fd is not None:
        import select

        while select.select([fd], [], [], 0.15)[0]:
            pending = os.read(fd, 256)
            if not pending or b"\x04" in pending or time.monotonic() >= deadline:
                raise KeyboardInterrupt
        return

    import msvcrt

    quiet_until = time.monotonic() + 0.15
    while time.monotonic() < quiet_until:
        if not msvcrt.kbhit():
            time.sleep(0.01)
            continue
        if _windows_number_key() in ("\x03", "\x04", "\x1a") or time.monotonic() >= deadline:
            raise KeyboardInterrupt
        quiet_until = time.monotonic() + 0.15


def number_with_back(text: str) -> str | None:
    """Read a numeric menu answer. None is the explicit Left action."""
    if not sys.stdin.isatty():
        raise RuntimeError("当前没有交互输入，已停止。")
    fd = None
    if os.name != "nt":
        import termios
        import tty

        fd = sys.stdin.fileno()
        settings = termios.tcgetattr(fd)
        tty.setcbreak(fd, termios.TCSANOW)

    answer = []
    try:
        print(f"\033[1;31m{text}\033[0m" if _colors() else text, end="", flush=True)
        while True:
            key = _windows_number_key() if fd is None else _posix_number_key(fd)
            if key == "left":
                _discard_number_keys(fd)
                return None
            if key in ("\r", "\n"):
                return "".join(answer)
            if key in ("\x03", "\x04", "\x1a", "\x1b"):
                raise KeyboardInterrupt
            if key in ("\b", "\x7f"):
                if answer:
                    answer.pop()
                    print("\b \b", end="", flush=True)
            elif key and key.isprintable():
                answer.append(key)
                print(key, end="", flush=True)
    finally:
        if fd is not None:
            termios.tcsetattr(fd, termios.TCSANOW, settings)
        print()


def confirm(text: str, *, action: str = "继续") -> bool:
    if not sys.stdin.isatty():
        return False
    prompt = f"{text} 直接回车{action}；输入任意字符后回车取消："
    if _colors():
        prompt = f"\033[1;31m{prompt}\033[0m"
    try:
        return input(prompt) == ""
    except EOFError:
        return False

