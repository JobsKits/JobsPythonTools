"""由 Windows 入口在用户确认安装之后调用。沿用所选 Python 及项目依赖。"""

import os
from pathlib import Path
import re
import subprocess
import sys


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
    if region != "OVERSEAS" and (len(region) != 2 or not region.isascii() or not region.isalpha() or not region.isupper() or region in ("XX", "T1")):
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
    print(f"下载出口 {region} · {best or '未取得有效样本，沿用原配置'}", file=sys.stderr)
    return best


def jobs_pip_args(python):
    if any(key in os.environ for key in (
        "PIP_CONFIG_FILE", "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL", "PIP_FIND_LINKS", "PIP_NO_INDEX",
        "PIP_PROXY", "PIP_TRUSTED_HOST", "UV_INDEX", "UV_DEFAULT_INDEX", "UV_INDEX_URL", "UV_OFFLINE",
    )):
        return []
    try:
        config = subprocess.run([str(python), "-I", "-B", "-m", "pip", "config", "list"],
                                capture_output=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if config.returncode in (130, -2):
        raise KeyboardInterrupt
    if config.returncode or any(key in config.stdout.lower() for key in (
        b"index-url", b"no-index", b"find-links", b"trusted-host", b"proxy",
    )):
        return []
    index = jobs_package_source("https://pypi.org/simple", "https://pypi.tuna.tsinghua.edu.cn/simple",
                                "/pip/", b".whl")
    return ["--index-url", index + "/"] if index else []


def requirements_use_default(args, seen=None):
    """显式索引、离线安装、私有 URL 及无法核对的嵌套清单不改源。"""
    if not args or args[0] != "-r":
        return args == ["PySide6", "pyinstaller"]
    seen = set() if seen is None else seen
    try:
        path = Path(args[1]).resolve(strict=True)
        if path in seen:
            return False
        seen.add(path)
        for row in path.read_text(encoding="utf-8-sig").splitlines():
            item = row.split("#", 1)[0].strip()
            if item.startswith("-r "):
                if not requirements_use_default(["-r", path.parent / item[3:].strip()], seen):
                    return False
            elif item.startswith("-") or "://" in item or "@" in item:
                return False
    except (OSError, UnicodeError, RuntimeError, IndexError):
        return False
    return True


def display_status(code):
    color = sys.stderr.isatty() and "NO_COLOR" not in os.environ and os.getenv("TERM") != "dumb"
    if os.name == "nt" and color:
        import ctypes
        import msvcrt

        mode = ctypes.c_uint()
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stderr.fileno()))
        color = ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)) and mode.value & 4
    digits = str(code)
    if color and os.getenv("PLAIN_OUTPUT") != "1":
        digits = f"\033[1;{32 if code == 0 else 31}m{code}\033[0m"
    print(f"pip 退出码 {digits}", file=sys.stderr)


def install(args):
    options = jobs_pip_args(sys.executable) if requirements_use_default(args) else []
    command = [sys.executable, "-m", "pip", "install"]
    if not options:
        return subprocess.call(command + args)

    # 只在下载阶段网络错误时换源，避免安装和构建脚本被重复执行。
    retry = blocked = False
    with subprocess.Popen(
        command + options + ["--timeout", "20", "--retries", "1"] + args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    ) as child:
        for line in child.stdout:
            print(line, end="", flush=True)
            if re.search(r"timed? out|timeout|connection (?:reset|aborted)|name resolution|newconnectionerror|readtimeouterror|HTTP (?:408|429|50[0234])", line, re.I):
                retry = True
            if re.search(r"installing collected packages|building wheel|hashes|checksum|certificate|access denied|permission denied|401|403", line, re.I):
                blocked = True
        code = child.wait()
    if code != 1 or blocked or not retry:
        return code
    # 只有本次自动选中的大陆镜像可回退到官方，官方失败不引入其它源。
    if options[1] != "https://pypi.tuna.tsinghua.edu.cn/simple/":
        return code
    alternate = "https://pypi.org/simple/"
    print(f"pip 下载中断，改用 {alternate} 再试一次。", file=sys.stderr)
    return subprocess.call(command + ["--index-url", alternate] + args)


if __name__ == "__main__":
    if sys.argv[1:2] != ["--confirmed"] or not sys.argv[2:]:
        sys.exit("请从同包 Windows 入口确认安装依赖。")
    try:
        result = install(sys.argv[2:])
    except KeyboardInterrupt:
        result = 130
    display_status(result)
    sys.exit(result)
