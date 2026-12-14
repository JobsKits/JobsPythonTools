"""GUI by default, with explicit command-line operations for automation."""

from __future__ import annotations

import argparse
import importlib.util
import ipaddress
import json
import logging
import os
from pathlib import Path
import platform
import shutil
import signal
import sys
import threading
import time
import webbrowser
from contextlib import contextmanager
from datetime import datetime

from . import __version__
from .console import confirm, number_with_back, question, safe_text
from .topology import (build_report, choose_interface, demo_report,
                       eligible_interfaces, make_scope)

LOG = logging.getLogger("netscope")


def bounded_int(low: int, high: int):
    def parse(value: str) -> int:
        try:
            number = int(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError("请输入整数。") from exc
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"必须在 {low} 到 {high} 之间。")
        return number
    return parse


def positive_timeout(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("超时必须为秒数。") from exc
    if not 0.2 <= number <= 5:
        raise argparse.ArgumentTypeError("超时必须在 0.2 到 5 秒之间。")
    return number


def parse_ports(value: str) -> list[int]:
    try:
        ports = sorted({int(part.strip()) for part in value.split(",")})
    except ValueError as exc:
        raise argparse.ArgumentTypeError("端口格式例如 22,80,443。") from exc
    if not ports or len(ports) > 16 or any(p < 1 or p > 65535 for p in ports):
        raise argparse.ArgumentTypeError("最多指定 16 个 1–65535 范围内的端口。")
    return ports


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="JobsNetScoper", description="局域网设备发现、被动嗅探与离线逻辑拓扑。无参数打开桌面 GUI。")
    result.add_argument("--version", action="version", version=f"JobsNetScoper {__version__}")
    sub = result.add_subparsers(dest="command")
    from .gui.entry import add_arguments
    add_arguments(sub.add_parser("gui", help="打开桌面 GUI，包含图标拓扑与滚动日志终端"))
    sub.add_parser("wizard", help="使用兼容命令行向导")
    for name, help_text in (("interfaces", "列出网卡（不发送探测包）"),
                            ("doctor", "运行环境诊断（不发送探测包）")):
        command = sub.add_parser(name, help=help_text)
        command.add_argument("--json", action="store_true", help="输出 JSON")
    for name, help_text in (("scan", "在所选直连网段内发现设备"),
                            ("observe", "仅读取本机路由/邻居缓存，生成报告"),
                            ("sniff", "被动嗅探本接口可见帧，需要 Scapy/抓包权限"),
                            ("demo", "生成明确标记为演示数据的报告"),
                            ("import-pcap", "离线解析已有抓包文件，仅提取元数据")):
        command = sub.add_parser(name, help=help_text)
        command.add_argument("--output", type=Path, help="输出目录，默认在用户主目录 JobsNetScoper/reports 下")
        command.add_argument("--open", action="store_true", help="完成后用默认浏览器打开离线报告")
        command.add_argument("--overwrite", action="store_true", help="允许替换指定输出目录中的同名报告")
        if name in ("scan", "observe", "sniff"):
            command.add_argument("--interface", help="网卡名称、接口索引或本机 IPv4；多地址网卡请用 IPv4")
            command.add_argument("--cidr", help="所选网卡直连范围中的 IPv4 子网，例如 192.168.1.0/24")
        if name == "scan":
            command.add_argument("--max-hosts", type=bounded_int(1, 4096), default=254,
                                 help="主动探测地址上限，默认 254，最大 4096")
            command.add_argument("--timeout", type=positive_timeout, default=0.8, help="单个探测超时秒数，默认 0.8")
            command.add_argument("--workers", type=bounded_int(1, 64), default=24, help="并发数，默认 24")
            command.add_argument("--ports", type=parse_ports, default=[],
                                 help="可选 TCP 连接检测，最多 16 个端口；默认不做端口探测")
        if name in ("sniff", "import-pcap"):
            command.add_argument("--seconds", type=bounded_int(1, 3600), default=30,
                                 help="捕获/解析时间上限（秒），默认 30")
            command.add_argument("--packet-limit", type=bounded_int(1, 1000000), default=20000,
                                 help="最多处理帧数，默认 20000；达到任一上限停止")
        if name == "import-pcap":
            command.add_argument("file", type=Path, help="已有 pcap/pcapng 文件路径")
            command.add_argument("--local-ip", required=True, help="抓包时本机 IPv4，作为离线分析上下文")
            command.add_argument("--cidr", required=True, help="抓包时网卡的真实 IPv4 网段")
            command.add_argument("--gateway", help="可选：抓包时该网卡配置的网关")
    return result


def print_interfaces(snapshot: dict) -> list[dict]:
    interfaces = eligible_interfaces(snapshot)
    print("\n可用 IPv4 网卡：")
    if not interfaces:
        print("  未发现。请运行 doctor 查看诊断。")
    for index, interface in enumerate(interfaces, 1):
        print(f"  {index}. {safe_text(interface['name'])}   {interface['ipv4']}/{interface['prefixlen']}"
              f"   网关 {interface.get('gateway') or '—'}   MAC {interface.get('mac') or '—'}")
    return interfaces


def wizard() -> argparse.Namespace | None:
    print(f"\nJobsNetScoper {__version__} · 网络发现与拓扑\n")
    print("功能：读取本机网卡/路由，发现所选局域网设备，输出离线 HTML、JSON 和 CSV。")
    print("基础扫描使用 Python 标准库；不会自动安装软件。报告写入用户主目录 JobsNetScoper/reports。")
    print("仅在你有权限检查的网络使用。逻辑网段与通信记录不等于物理网线连接。\n")
    commands = {"1": "scan", "2": "observe", "3": "sniff", "4": "demo"}
    while True:
        print("  1  发现当前局域网设备（默认；发送有限 ICMP 探测）")
        print("  2  只查看已有邻居缓存（不主动探测）")
        print("  3  被动嗅探 30 秒（需要 Scapy；Windows 还需 Npcap）")
        print("  4  查看演示拓扑（虚构数据，无网络访问）")
        print("  q  退出\n")
        answer = question("选择功能 [1]：").strip().lower() or "1"
        if answer == "q":
            return None
        if answer not in commands:
            raise ValueError("无效选择，请重新运行并选择 1、2、3、4 或 q。")
        args = parser().parse_args([commands[answer], "--open"])
        if answer == "4":
            return args
        from .system import inspect_system

        snapshot = inspect_system()
        interfaces = print_interfaces(snapshot)
        if not interfaces:
            raise ValueError("没有可用 IPv4 网卡。")
        print("\n若同时开着 VPN/虚拟网卡，请选择实际连接路由器的 Wi-Fi 或以太网网卡。")
        choice = number_with_back("输入网卡序号 [1]；← 返回功能选择：")
        if choice is None:
            continue
        choice = choice.strip() or "1"
        if not choice.isdecimal() or not 1 <= int(choice) <= len(interfaces):
            raise ValueError("无效的网卡序号。")
        args.interface = interfaces[int(choice) - 1]["ipv4"]
        args._snapshot = snapshot
        return args


def output_directory(args: argparse.Namespace) -> Path:
    path = args.output or (Path.home() / "JobsNetScoper" / "reports" /
                           datetime.now().strftime("%Y.%m.%d %H-%M-%S-%f"))
    path = path.expanduser().resolve()
    if not args.overwrite:
        existing = [name for name in ("topology.html", "network.json", "devices.csv", "netscope.log")
                    if (path / name).exists()]
        if existing:
            raise ValueError(f"输出目录已有报告（{', '.join(existing)}）。请换目录，或显式加 --overwrite。")
    path.mkdir(parents=True, exist_ok=True)
    for handler in list(LOG.handlers):
        handler.close()
        LOG.removeHandler(handler)
    handler = logging.FileHandler(path / "netscope.log", mode="w", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    return path


@contextmanager
def interruptible(event: threading.Event):
    old_handler = signal.getsignal(signal.SIGINT)

    def stop(_signal, _frame):
        if event.is_set():
            raise KeyboardInterrupt
        event.set()
        print("\n收到停止请求，正在保存已获取结果；再次 Ctrl+C 将立即退出。", flush=True)

    signal.signal(signal.SIGINT, stop)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, old_handler)


def diagnose(snapshot: dict) -> dict:
    try:
        scapy_present = importlib.util.find_spec("scapy") is not None
    except (ImportError, ValueError):
        scapy_present = False
    return {"version": __version__, "python": platform.python_version(),
            "platform": platform.platform(), "frozen": bool(getattr(sys, "frozen", False)),
            "scapy_importable": scapy_present,
            "packet_capture_ready": "未实测：驱动、抓包权限和选定接口须在 sniff 时验证",
            "commands": {name: bool(shutil.which(name)) for name in
                         ("ping", "powershell", "pwsh", "ip", "ifconfig", "route", "arp")},
            "interfaces": snapshot.get("interfaces", []), "warnings": snapshot.get("warnings", []),
            "note": "Windows 基础 ICMP 使用系统 API；其他平台使用系统 ping。doctor 不发探测包。"}


def _offline_context(args: argparse.Namespace) -> tuple[dict, dict]:
    address = ipaddress.IPv4Address(args.local_ip)
    net = ipaddress.IPv4Network(args.cidr, strict=True)
    if (address not in net or address.is_multicast or address.is_unspecified or address.is_loopback
            or (net.prefixlen < 31 and address in (net.network_address, net.broadcast_address))):
        raise ValueError("--local-ip 必须是 --cidr 内有效的 IPv4 本机地址。")
    if args.gateway:
        gateway = ipaddress.IPv4Address(args.gateway)
        if (gateway.is_multicast or gateway.is_unspecified or gateway.is_loopback
                or int(gateway) == 0xffffffff
                or (net.prefixlen < 31 and gateway in (net.network_address, net.broadcast_address))):
            raise ValueError("网关地址无效。")
    if not args.file.expanduser().is_file():
        raise ValueError(f"抓包文件不存在：{args.file}")
    interface = {"name": "offline-capture", "ipv4": str(address), "prefixlen": net.prefixlen,
                 "gateway": args.gateway, "mac": None, "is_up": True, "metric": 0, "index": None}
    return {"platform": "offline", "interfaces": [interface], "routes": [], "neighbors": [],
            "warnings": ["这是已有抓包文件的离线分析，不代表当前网络；本机 IP、子网与网关由命令参数提供。"]}, interface


def run_report(args: argparse.Namespace) -> int:
    from .report import write_reports

    started = time.monotonic()
    path = output_directory(args)
    LOG.info("JobsNetScoper %s command=%s", __version__, args.command)
    if args.command == "demo":
        report = demo_report()
    else:
        from .system import inspect_system, probe_hosts, read_neighbors

        if args.command == "import-pcap":
            snapshot, interface = _offline_context(args)
        else:
            snapshot = getattr(args, "_snapshot", None) or inspect_system()
            snapshot["hostname"] = platform.node()
            interface = choose_interface(snapshot, args.interface)
        scope, targets, warnings = make_scope(interface, getattr(args, "cidr", None),
                                              getattr(args, "max_hosts", 254),
                                              active=args.command == "scan")
        if args.command != "import-pcap" and not args.interface and len(eligible_interfaces(snapshot)) > 1:
            warnings.append("检测到多张可用网卡，已按默认网关与接口 metric 自动选择；可用 --interface 指定。")
        print(f"\n网卡：{safe_text(interface['name'])}   本机：{interface['ipv4']}/{interface['prefixlen']}")
        print(f"范围：{scope['cidr']}   网关：{interface.get('gateway') or '未发现'}")
        for warning in warnings:
            print("提示：" + safe_text(warning))
        LOG.info("scope=%s", json.dumps(scope, ensure_ascii=False))
        event = threading.Event()
        probes: dict = {}
        captured: dict = {}
        neighbors = snapshot.get("neighbors", [])
        last_update = [0.0]

        def progress(done: int, total: int = 0):
            now = time.monotonic()
            if now - last_update[0] >= 1 or (total and done == total):
                suffix = f" / {total} 个地址" if total else " 个可见帧"
                print(f"  已处理 {done}{suffix}", flush=True)
                last_update[0] = now

        with interruptible(event):
            if args.command == "scan":
                print(f"开始探测 {len(targets)} 个地址；Ctrl+C 可停止并保留部分结果。")
                if args.ports:
                    print(f"附加 TCP 连接检测端口：{','.join(map(str, args.ports))}")
                probes = probe_hosts(targets, interface, timeout=args.timeout, workers=args.workers,
                                     ports=args.ports, progress=progress, stop_event=event)
                neighbors, neighbor_warnings = read_neighbors(interface)
                warnings += neighbor_warnings
            elif args.command in ("sniff", "import-pcap"):
                from .passive import capture

                print(f"提取可见报文元数据，最多 {args.seconds} 秒 / {args.packet_limit} 帧；不保存报文载荷。")
                captured = capture(interface, seconds=args.seconds, packet_limit=args.packet_limit,
                                   progress=progress, stop_event=event,
                                   pcap_path=args.file.expanduser().resolve() if args.command == "import-pcap" else None)
            else:
                print("只读取已有配置与缓存，不发送探测包。")
        mode = "pcap" if args.command == "import-pcap" else args.command
        report = build_report(snapshot, interface, scope, mode=mode, probes=probes, capture=captured,
                              neighbors=neighbors, warnings=warnings, duration_s=time.monotonic() - started)
        if args.command == "import-pcap":
            for node in report["devices"] + report["nodes"]:
                for item in node.get("evidence", []):
                    if item.get("source") in ("local-config", "route-table"):
                        item["source"] = "user-provided-context"
                        item["detail"] = "离线抓包分析上下文由命令参数提供；非当前系统配置"
                        item["timestamp"] = None
    for warning in report["warnings"]:
        LOG.warning("%s", warning)
    files = write_reports(report, path)
    LOG.info("saved=%s", {key: str(value) for key, value in files.items()})
    summary = report["summary"]
    if args.command == "scan":
        diagnostic_warnings = [w for w in report["warnings"] if "不可用" in w or "失败" in w or "诊断" in w]
        for warning in diagnostic_warnings[:4]:
            print("诊断提示：" + safe_text(warning))
    print(f"\n已生成报告：{summary['device_count']} 个地址（含本机），"
          f"其中 {summary['fresh_remote_devices']} 个远端地址有本次观测证据。")
    print(f"  拓扑：{files['html']}\n  数据：{files['json']}\n  清单：{files['csv']}\n  日志：{path / 'netscope.log'}")
    if args.open:
        try:
            if not webbrowser.open(files["html"].resolve().as_uri()):
                print("未找到可打开的浏览器，请手动打开 topology.html。")
        except (OSError, webbrowser.Error):
            print("浏览器未能打开，请手动打开 topology.html。")
    return 130 if summary.get("cancelled") else 0


def launch_gui(argv: list[str] | None = None) -> int:
    """Import Qt only for GUI requests, retaining a stdlib-only CLI path."""
    from .gui.entry import main as gui_main
    return gui_main(argv)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    is_wizard = bool(argv and argv[0] == "wizard")
    try:
        if sys.version_info < (3, 10):
            raise RuntimeError("需要 Python 3.10 或更高版本。")
        if not argv or argv[0] == "gui":
            return launch_gui(argv[1:] if argv else [])
        if is_wizard:
            if not sys.stdin.isatty():
                parser().print_help()
                return 2
            args = wizard()
            if args is None:
                return 0
        else:
            args = parser().parse_args(argv)
        if args.command in ("interfaces", "doctor"):
            from .system import inspect_system

            snapshot = inspect_system()
            if args.command == "doctor":
                data = diagnose(snapshot)
                print(json.dumps(data, ensure_ascii=False, indent=2))
            elif args.json:
                print(json.dumps(snapshot, ensure_ascii=False, indent=2))
            else:
                print_interfaces(snapshot)
                for warning in snapshot.get("warnings", []):
                    print("提示：" + safe_text(warning))
            return 0
        return run_report(args)
    except KeyboardInterrupt:
        print("\n已退出。", file=sys.stderr)
        return 130
    except Exception as exc:
        if LOG.handlers:
            LOG.exception("Task failed")
        print(f"\n错误：{safe_text(exc)}", file=sys.stderr)
        if type(exc).__name__ == "CaptureUnavailable":
            print("基础扫描不需要 Scapy：可先运行 scan。被动嗅探环境配置见 README。", file=sys.stderr)
        if is_wizard and sys.stdin.isatty():
            try:
                question("按回车关闭此窗口：")
            except (RuntimeError, KeyboardInterrupt):
                pass
        return 1
    finally:
        for handler in list(LOG.handlers):
            handler.flush()
            handler.close()
            LOG.removeHandler(handler)


if __name__ == "__main__":
    raise SystemExit(main())
