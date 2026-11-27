"""Qt-independent task orchestration for the desktop GUI.

Workers emit simple dictionaries.  They never touch widgets or install process
signal handlers, and a cancelled discovery still exports the evidence obtained.
"""

from __future__ import annotations

import copy
from datetime import datetime
import importlib.util
import ipaddress
import json
import math
from pathlib import Path
import platform
import re
import shutil
import sys
import threading
import time
from typing import Any, Callable

from .. import __version__
from .. import discovery, lan, passive, report as report_writer, system, topology
from .preferences import DEVICE_TYPES, annotate_report


MAX_REPORT_BYTES = 20 * 1024 * 1024
_KINDS = {"interfaces", "doctor", "scan", "observe", "sniff", "import-pcap", "demo", "load-report", "export"}
_MODES = {"scan", "observe", "sniff", "pcap", "demo", "combined"}
_NODE_KINDS = {"local", "gateway", "device", "neighbor", "segment"}
_STATUSES = {"local", "responded", "observed", "cached", "configured", "unverified"}
_CONFIDENCES = {"configured", "observed", "cached", "inferred"}
_EDGE_KINDS = {"subnet-membership", "default-route", "lldp-advertisement", "observed-traffic"}
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


# Convert untrusted metadata into a bounded single log line.
def _text(value: Any, limit: int = 2000) -> str:
    return _CONTROL.sub(" ", str(value))[:limit]


class _Events:
    """Bound display/log traffic independently of network capture volume."""

    # Keep per-job messages for the report's own log file.
    def __init__(self, emit: Callable[[dict], None]) -> None:
        self.emit = emit
        self.lines: list[str] = []
        self.last_progress = 0.0
        self.last_progress_log = 0.0

    # UI callback failure must not cancel a successfully running network task.
    def send(self, event: dict) -> None:
        try:
            self.emit(event)
        except Exception:
            pass

    # Record one timestamped, bounded diagnostic line.
    def log(self, message: Any, level: str = "INFO") -> None:
        level = level if level in {"INFO", "WARN", "ERROR"} else "INFO"
        message = _text(message)
        stamp = datetime.now().isoformat(timespec="seconds")
        if len(self.lines) < 5000:
            self.lines.append(f"{stamp} {level} {message}")
        self.send({"type": "log", "level": level, "message": message, "timestamp": stamp})

    # Throttle worker callbacks so a large scan does not flood Qt's event queue.
    def progress(self, done: int, total: int = 0, phase: str = "scan", *, force: bool = False) -> None:
        now = time.monotonic()
        done, total = max(0, int(done)), max(0, int(total))
        finished = bool(total and done >= total)
        if force or finished or now - self.last_progress >= 0.15:
            self.last_progress = now
            self.send({"type": "progress", "done": done, "total": total, "phase": phase})
        if finished or now - self.last_progress_log >= 1.0:
            self.last_progress_log = now
            unit = "个地址" if phase == "scan" else "帧"
            self.log(f"已处理 {done}{' / ' + str(total) if total else ''} {unit}")


# Validate the small option set before any active traffic is generated.
def _options(request: dict) -> dict:
    def integer(key: str, default: int, low: int, high: int) -> int:
        value = request.get(key, default)
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"{key} 必须在 {low}–{high} 之间。")
        return value

    timeout = request.get("timeout", 0.8)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or not 0.2 <= timeout <= 5:
        raise ValueError("单次探测超时必须在 0.2–5 秒之间。")
    ports = request.get("ports", []) or []
    if not isinstance(ports, list) or len(ports) > 16 or any(
        isinstance(p, bool) or not isinstance(p, int) or not 1 <= p <= 65535 for p in ports
    ):
        raise ValueError("最多指定 16 个 1–65535 范围内的 TCP 端口。")
    cidr = request.get("cidr") or None
    if cidr is not None and not isinstance(cidr, str):
        raise ValueError("扫描范围必须是 IPv4 CIDR 文本。")
    return {"max_hosts": integer("max_hosts", 254, 1, 4096),
            "workers": integer("workers", 24, 1, 64), "timeout": float(timeout),
            "ports": sorted(set(ports)), "seconds": integer("seconds", 30, 1, 3600),
            "packet_limit": integer("packet_limit", 20000, 1, 1000000), "cidr": cidr}


# Re-read local configuration and reject stale GUI interface selections.
def _live_context(request: dict) -> tuple[dict, dict]:
    snapshot = system.inspect_system()
    snapshot["hostname"] = platform.node()
    selected = request.get("interface")
    if isinstance(selected, dict):
        candidates = [item for item in topology.eligible_interfaces(snapshot)
                      if item.get("ipv4") == selected.get("ipv4")
                      and item.get("name") == selected.get("name")]
        if len(candidates) != 1:
            raise ValueError("所选网卡的名称或 IPv4 已变化。请刷新网卡列表后重新选择。")
        interface = candidates[0]
    elif isinstance(selected, str) or selected is None:
        interface = topology.choose_interface(snapshot, selected)
    else:
        raise ValueError("网卡选择无效，请刷新后重试。")
    return snapshot, interface


# Parse explicitly supplied historical capture context without consulting live NICs.
def _pcap_context(request: dict) -> tuple[dict, dict, Path]:
    try:
        if not isinstance(request.get("local_ip"), str) or not isinstance(request.get("cidr"), str):
            raise ValueError()
        address = ipaddress.IPv4Address(request.get("local_ip", ""))
        network = ipaddress.IPv4Network(request.get("cidr", ""), strict=True)
    except (TypeError, ValueError) as exc:
        raise ValueError("导入抓包需填写抓包时有效的本机 IPv4 和对齐的 CIDR 网段。") from exc
    if (address not in network or address.is_unspecified or address.is_multicast or address.is_loopback
            or int(address) == 0xffffffff
            or (network.prefixlen < 31 and address in (network.network_address, network.broadcast_address))):
        raise ValueError("抓包时本机地址必须是该网段内的有效主机地址。")
    gateway = request.get("gateway") or None
    if gateway:
        try:
            parsed = ipaddress.IPv4Address(gateway)
        except (TypeError, ValueError) as exc:
            raise ValueError("历史网关地址无效。") from exc
        if (parsed.is_unspecified or parsed.is_multicast or parsed.is_loopback or int(parsed) == 0xffffffff
                or (network.prefixlen < 31 and parsed in (network.network_address, network.broadcast_address))):
            raise ValueError("历史网关地址无效。")
        gateway = str(parsed)
    source = Path(request.get("pcap_path") or "").expanduser()
    if not source.is_file():
        raise ValueError("请选择已存在的 PCAP / PCAPNG 文件。")
    interface = {"name": "offline-capture", "ipv4": str(address), "prefixlen": network.prefixlen,
                 "gateway": gateway, "mac": None, "is_up": True, "metric": 0, "index": None}
    return {"platform": "offline", "interfaces": [interface], "routes": [], "neighbors": [],
            "warnings": ["历史抓包分析：地址和网段由用户提供，文件中的观察不能代表当前在线状态。"]}, interface, source.resolve()


# Choose a new run directory; never replace a previously generated report implicitly.
def _output_directory(requested: Any = None) -> Path:
    stamp = datetime.now().strftime("%Y.%m.%d %H-%M-%S-%f")
    if requested:
        path = Path(requested).expanduser().resolve()
        if path.exists() and not path.is_dir():
            raise ValueError("输出位置必须是文件夹。")
        if path.exists() and any(path.iterdir()):
            path = path / stamp
    else:
        path = Path.home() / "JobsNetScoper" / "reports" / stamp
    candidate = path
    index = 1
    while candidate.exists() and any(candidate.iterdir()):
        candidate = path.with_name(path.name + f"-{index}")
        index += 1
    candidate.mkdir(parents=True, exist_ok=True)
    return candidate


# Produce a concrete yet clearly fictional device scene using the existing demo data.
def gui_demo_report() -> dict:
    report = topology.demo_report()
    labels = {
        "192.168.10.23": ("工作笔记本", "laptop"),
        "192.168.10.1": ("家庭路由器", "router"),
        "192.168.10.8": ("办公工作站", "desktop"),
        "192.168.10.16": ("家庭存储 NAS", "nas"),
        "192.168.10.42": ("我的手机", "phone"),
        "192.168.10.66": ("无线打印机", "printer"),
        "192.168.10.105": ("平板电脑", "tablet"),
    }
    for item in report["devices"] + report["nodes"]:
        if item.get("ip") in labels:
            item["hostname"], item["demo_type"] = labels[item["ip"]]
        elif item.get("kind") == "neighbor":
            item["demo_type"] = "switch"
    report["demo_notice"] = "演示数据：所有设备、类型、地址、通信与日志计数均为示例。"
    return annotate_report(report)


# Reject non-JSON values, overly deep trees and huge embedded strings before rendering.
def _validate_tree(value: Any) -> None:
    stack = [(value, 0)]
    count = 0
    while stack:
        item, depth = stack.pop()
        count += 1
        if depth > 18 or count > 350000:
            raise ValueError("报告结构过深或记录过多。")
        if isinstance(item, dict):
            if len(item) > 256 or any(not isinstance(k, str) or len(k) > 128 for k in item):
                raise ValueError("报告字段名称或数量无效。")
            stack.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            if len(item) > 20000:
                raise ValueError("报告列表过长。")
            stack.extend((v, depth + 1) for v in item)
        elif isinstance(item, str):
            if len(item) > 16384:
                raise ValueError("报告包含过长的文本字段。")
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise ValueError("报告包含非有限数值。")
        elif item is not None and not isinstance(item, (bool, int)):
            raise ValueError("报告包含不支持的数据类型。")


# Validate the graph/report contract before accepting a saved JSON file.
def validate_report(report: Any) -> dict:
    if not isinstance(report, dict):
        raise ValueError("报告根节点必须是 JSON 对象。")
    _validate_tree(report)
    if (report.get("schema_version") != "1.0" or not isinstance(report.get("mode"), str)
            or report["mode"] not in _MODES):
        raise ValueError("不是受支持的 JobsNetScoper 报告（schema_version 1.0）。")
    if not isinstance(report.get("generated_at"), str) or len(report["generated_at"]) > 64:
        raise ValueError("报告生成时间必须是有限长度文本。")
    for field in ("historical", "loaded_from_file"):
        if field in report and not isinstance(report[field], bool):
            raise ValueError(f"报告字段 {field} 必须是布尔值。")
    limits = {"devices": 5000, "nodes": 5300, "edges": 10000, "flows": 8192,
              "advertisements": 256, "interfaces": 256, "routes": 16384, "warnings": 512}
    for field, maximum in limits.items():
        items = report.get(field, [])
        if not isinstance(items, list) or len(items) > maximum:
            raise ValueError(f"报告中的 {field} 格式不符或超过 {maximum} 条。")
        if field != "warnings" and any(not isinstance(item, dict) for item in items):
            raise ValueError(f"报告中的 {field} 条目必须是对象。")
    if any(not isinstance(w, str) for w in report.get("warnings", [])):
        raise ValueError("报告提示必须是文本。")
    scope = report.get("scope")
    if not isinstance(scope, dict):
        raise ValueError("报告缺少有效探测范围。")
    try:
        if any(not isinstance(scope.get(key), str) for key in ("cidr", "source_ip")):
            raise ValueError()
        if "original_cidr" in scope and not isinstance(scope["original_cidr"], str):
            raise ValueError()
        selected = ipaddress.IPv4Network(scope["cidr"], strict=True)
        original = ipaddress.IPv4Network(scope.get("original_cidr", scope["cidr"]), strict=True)
        source = ipaddress.IPv4Address(scope["source_ip"])
        if not selected.subnet_of(original) or source not in original:
            raise ValueError()
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("报告中的 IPv4 探测范围无效。") from exc
    for field in ("requested_hosts", "probed_hosts", "omitted_hosts", "max_hosts"):
        value = scope.get(field, 0)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"报告范围字段 {field} 必须是非负整数。")
    for field in ("active", "partial"):
        if field in scope and not isinstance(scope[field], bool):
            raise ValueError(f"报告范围字段 {field} 必须是布尔值。")
    for field in ("interface", "gateway"):
        if scope.get(field) is not None and (not isinstance(scope[field], str) or len(scope[field]) > 512):
            raise ValueError(f"报告范围字段 {field} 必须是有限长度文本。")
    ids = set()
    for node in report.get("nodes", []):
        identifier = node.get("id")
        if (not isinstance(identifier, str) or not identifier or len(identifier) > 256
                or _CONTROL.search(identifier) or identifier in ids):
            raise ValueError("图中存在无效或重复节点 ID。")
        ids.add(identifier)
        if (not isinstance(node.get("kind"), str) or node["kind"] not in _NODE_KINDS
                or not isinstance(node.get("status"), str) or node["status"] not in _STATUSES):
            raise ValueError("图中的节点类别或状态无效。")
    device_ids = set()
    for device in report.get("devices", []):
        identifier = device.get("id")
        if not isinstance(identifier, str) or identifier not in ids or identifier in device_ids:
            raise ValueError("设备记录未对应图节点，或设备 ID 重复。")
        device_ids.add(identifier)
        if (not isinstance(device.get("kind"), str) or device["kind"] not in _NODE_KINDS
                or not isinstance(device.get("status"), str) or device["status"] not in _STATUSES):
            raise ValueError("设备类别或状态无效。")
        try:
            if not isinstance(device.get("ip"), str):
                raise ValueError()
            ipaddress.IPv4Address(device.get("ip"))
        except (ValueError, TypeError) as exc:
            raise ValueError("设备 IPv4 地址无效。") from exc
        ports = device.get("open_ports", [])
        if not isinstance(ports, list) or len(ports) > 16 or any(
            isinstance(p, bool) or not isinstance(p, int) or not 1 <= p <= 65535 for p in ports
        ):
            raise ValueError("设备端口字段无效。")
        rtt = device.get("rtt_ms")
        if rtt is not None and (isinstance(rtt, bool) or not isinstance(rtt, (int, float)) or not math.isfinite(rtt) or rtt < 0):
            raise ValueError("设备 RTT 字段无效。")
    for record in report.get("devices", []) + report.get("nodes", []):
        for field in ("label", "hostname", "display_name", "mac", "ip", "interface", "type_reason"):
            value = record.get(field)
            if value is not None and (not isinstance(value, str) or len(value) > 2048):
                raise ValueError(f"设备字段 {field} 必须是有限长度文本。")
        if "advertised_name" in record and (not isinstance(record["advertised_name"], str)
                                            or len(record["advertised_name"]) > 240):
            raise ValueError("设备通告名称必须是有限长度文本。")
        if "os_version" in record or "os_version_source" in record:
            version, source = record.get("os_version"), record.get("os_version_source")
            if (not isinstance(version, str) or not version.strip()
                    or len(version) > system.OS_VERSION_LIMIT or not version.isprintable()
                    or source not in ("local-system", "manual")
                    or (source == "local-system" and record["kind"] != "local")
                    or record["kind"] == "segment"):
                raise ValueError("设备字段 os_version / os_version_source 格式无效。")
        services = record.get("services", [])
        if not isinstance(services, list) or len(services) > 32:
            raise ValueError("设备服务字段必须是最多 32 条记录的列表。")
        for service in services:
            if (not isinstance(service, dict) or not isinstance(service.get("source"), str)
                    or service["source"] not in {"mdns", "ssdp"}):
                raise ValueError("设备服务来源无效。")
            if not isinstance(service.get("service_type"), str) or not service["service_type"] or len(service["service_type"]) > 240:
                raise ValueError("设备服务类别必须是有限长度文本。")
            for field, limit in (("name", 240), ("target", 255)):
                if field in service and (not isinstance(service[field], str) or len(service[field]) > limit):
                    raise ValueError("设备服务名称或目标格式无效。")
            if "port" in service and (isinstance(service["port"], bool) or not isinstance(service["port"], int)
                                       or not 0 <= service["port"] <= 65535):
                raise ValueError("设备服务端口无效。")
            properties = service.get("properties", {})
            if (not isinstance(properties, dict) or len(properties) > 16
                    or any(not isinstance(key, str) or not 1 <= len(key) <= 64
                           or not isinstance(value, str) or len(value) > 240
                           for key, value in properties.items())):
                raise ValueError("设备服务属性格式无效或超过长度上限。")
        if record.get("display_type") is not None and record["display_type"] not in (*DEVICE_TYPES, "segment"):
            raise ValueError("设备图标类别不受支持。")
        evidence = record.get("evidence", [])
        if not isinstance(evidence, list) or len(evidence) > 64:
            raise ValueError("设备证据格式不符或条目过多。")
        for item in evidence:
            if (not isinstance(item, dict) or not isinstance(item.get("confidence"), str)
                    or item["confidence"] not in _CONFIDENCES):
                raise ValueError("设备证据置信度无效。")
            if any(not isinstance(item.get(field, ""), str) for field in ("source", "detail")):
                raise ValueError("设备证据内容必须是文本。")
    for edge in report.get("edges", []):
        if (any(not isinstance(edge.get(field), str) for field in ("source", "target", "kind", "confidence"))
                or edge["source"] not in ids or edge["target"] not in ids
                or edge["kind"] not in _EDGE_KINDS or edge["confidence"] not in _CONFIDENCES):
            raise ValueError("拓扑连线包含不存在的端点或不支持的关系。")
        if "label" in edge and (not isinstance(edge["label"], str) or len(edge["label"]) > 2048):
            raise ValueError("拓扑连线标签必须是有限长度文本。")
    for flow in report.get("flows", []):
        try:
            if any(not isinstance(flow.get(field), str) for field in ("source", "target")):
                raise ValueError()
            ipaddress.ip_address(flow.get("source"))
            ipaddress.ip_address(flow.get("target"))
        except (TypeError, ValueError) as exc:
            raise ValueError("通信记录地址无效。") from exc
        for field in ("packets", "bytes"):
            value = flow.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 2**64:
                raise ValueError("通信记录计数无效。")
        if not isinstance(flow.get("protocol"), str) or len(flow["protocol"]) > 32:
            raise ValueError("通信协议字段无效。")
    result = copy.deepcopy(report)
    result.setdefault("summary", {})
    if not isinstance(result["summary"], dict):
        raise ValueError("报告摘要格式无效。")
    packets = result["summary"].get("packet_count", 0)
    if isinstance(packets, bool) or not isinstance(packets, int) or not 0 <= packets <= 2**64:
        raise ValueError("报告报文计数无效。")
    if "cancelled" in result["summary"] and not isinstance(result["summary"]["cancelled"], bool):
        raise ValueError("报告取消标志必须是布尔值。")
    arp = result["summary"].get("arp_discovery")
    if arp is not None:
        if (not isinstance(arp, dict) or arp.get("method") != "arp" or not isinstance(arp.get("status"), str)
                or arp.get("status") not in {"pending", "running", "completed", "skipped", "partial", "cancelled", "failed"}):
            raise ValueError("报告中的 ARP 发现状态无效。")
        for field in ("eligible_count", "skipped_count", "attempted", "completed", "responses"):
            value = arp.get(field, 0)
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 4096:
                raise ValueError("报告中的 ARP 发现计数无效。")
        if (not isinstance(arp.get("reason", ""), str) or len(arp.get("reason", "")) > 1000
                or not isinstance(arp.get("budget_exhausted", False), bool)):
            raise ValueError("报告中的 ARP 发现诊断格式无效。")
    devices = result.get("devices", [])
    result["summary"].update(device_count=len(devices),
                             fresh_remote_devices=sum(d.get("kind") != "local" and d.get("status") in ("responded", "observed") for d in devices),
                             cached_devices=sum(d.get("status") == "cached" for d in devices),
                             configured_only_devices=sum(d.get("status") == "configured" for d in devices))
    return result


# Reject duplicate JSON object keys rather than silently accepting ambiguous data.
def _unique_object(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("报告包含重复 JSON 字段。")
        result[key] = value
    return result


# Read a bounded, validated historical report without interpreting executable content.
def load_report(path: Path) -> dict:
    path = Path(path).expanduser()
    if not path.is_file():
        raise ValueError("请选择已有的 network.json 报告。")
    try:
        with path.open("rb") as stream:
            content = stream.read(MAX_REPORT_BYTES + 1)
        if len(content) > MAX_REPORT_BYTES:
            raise ValueError("报告超过 20 MiB，无法载入。")
        parsed = json.loads(content.decode("utf-8-sig"), object_pairs_hook=_unique_object,
                            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
        result = validate_report(parsed)
    except (OSError, UnicodeError, ValueError, RecursionError, TypeError) as exc:
        raise ValueError(f"无法载入报告：{_text(exc)}") from exc
    result["historical"] = True
    result["loaded_from_file"] = True
    result["source_file"] = path.name
    notice = "已打开保存的报告：生成时间和观察证据保持原样，不代表当前网络在线状态。"
    result.setdefault("warnings", [])
    if notice not in result["warnings"]:
        result["warnings"].append(notice)
    return result


# Gather environment facts without claiming that drivers or capture permissions work.
def _diagnostics(snapshot: dict) -> dict:
    from ..capture_permissions import check_capture_access
    packages = {}
    for name in ("PySide6", "scapy"):
        try:
            packages[name] = importlib.util.find_spec(name) is not None
        except (ValueError, ImportError):
            packages[name] = False
    frozen = bool(getattr(sys, "frozen", False))
    return {"version": __version__, "python": platform.python_version(), "platform": platform.platform(),
            "python_executable": sys.executable, "frozen": frozen,
            "scapy_install_command": None if frozen else [sys.executable, "-m", "pip", "install", "scapy>=2.6,<3"],
            "packages": packages, "interfaces": snapshot.get("interfaces", []),
            "commands": {name: bool(shutil.which(name)) for name in ("ping", "ip", "arp", "powershell", "ifconfig")},
            "capture_ready": "未实测：需运行被动嗅探验证驱动、网卡与捕获权限。",
            "capture_access": check_capture_access().as_dict(),
            "warnings": snapshot.get("warnings", [])}


# Save one report and its actual task log in a fresh directory.
def _save(report: dict, request: dict, events: _Events) -> tuple[dict, Path]:
    destination = _output_directory(request.get("output_dir"))
    events.log(f"正在导出报告到 {destination}")
    paths = report_writer.write_reports(report, destination)
    events.log(f"已保存 topology.html、network.json、devices.csv；共 {len(report.get('devices', []))} 条地址记录。")
    (destination / "netscope.log").write_text("\n".join(events.lines) + "\n", encoding="utf-8")
    return {key: str(value) for key, value in paths.items()}, destination


def _combined_probes(arp: dict, ip_probes: dict) -> dict:
    """Retain each observed source; topology merges evidence for equal addresses.

    The two methods walk the same requested list, so their counts must not be
    added and presented as distinct addresses. A cache entry is never placed
    here: cache observations retain their separate, weaker status.
    """
    return {"hosts": list(arp.get("hosts", [])) + list(ip_probes.get("hosts", [])),
            "attempted": max(arp.get("attempted", 0), ip_probes.get("attempted", 0)),
            "completed": max(arp.get("completed", 0), ip_probes.get("completed", 0)),
            "cancelled": bool(arp.get("cancelled") or ip_probes.get("cancelled")),
            "warnings": list(dict.fromkeys(list(arp.get("warnings", [])) + list(ip_probes.get("warnings", []))))}


def _arp_summary(report: dict, result: dict) -> dict:
    """Attach method coverage to live previews and saved reports, not just logs."""
    summary = {"method": "arp", "status": result.get("status", "pending"),
               "reason": _text(result.get("reason", ""), 1000),
               "eligible_count": result.get("eligible_count", 0),
               "skipped_count": result.get("skipped_count", 0),
               "attempted": result.get("attempted", 0),
               "completed": result.get("completed", 0),
               "responses": len({host["ip"] for host in result.get("hosts", [])}),
               "budget_exhausted": bool(result.get("budget_exhausted", False))}
    report["summary"]["arp_discovery"] = summary
    if (summary["status"] in {"skipped", "failed", "partial", "cancelled"}
            and result.get("reason") != "no_on_link_targets"):
        report["scope"]["partial"] = True
    return summary


# Run a validated task on the caller's worker thread and return UI-independent data.
def run_job(request: dict, emit: Callable[[dict], None], stop_event: threading.Event) -> dict:
    if not isinstance(request, dict) or request.get("kind") not in _KINDS:
        raise ValueError("不支持的 GUI 操作。")
    kind = request["kind"]
    events = _Events(emit)
    if stop_event.is_set():
        return {"kind": kind, "cancelled": True}
    started = time.monotonic()
    events.log({"scan": "开始局域网发现", "sniff": "开始被动嗅探", "observe": "读取已有配置与缓存",
                "interfaces": "正在刷新网卡列表", "doctor": "正在检查运行环境", "demo": "正在载入演示拓扑（虚构数据）",
                "import-pcap": "开始解析历史抓包", "load-report": "正在打开历史报告", "export": "正在导出当前报告"}[kind])
    try:
        if kind in {"interfaces", "doctor"}:
            from ..capture_permissions import check_capture_access
            snapshot = system.inspect_system()
            for warning in snapshot.get("warnings", []):
                events.log(warning, "WARN")
            events.log(f"发现 {len(topology.eligible_interfaces(snapshot))} 个可用 IPv4 接口。")
            result = {"kind": kind, "snapshot": snapshot, "cancelled": stop_event.is_set(),
                      "diagnostics": {"capture_access": check_capture_access().as_dict()}}
            if kind == "doctor":
                result["diagnostics"] = _diagnostics(snapshot)
                diagnostics = result["diagnostics"]
                events.log(f"Python {diagnostics['python']} · {diagnostics['platform']}")
                events.log(f"当前解释器：{diagnostics['python_executable']} · 独立打包运行：{diagnostics['frozen']}")
                for name, installed in diagnostics["packages"].items():
                    events.log(f"{name}：{'已发现安装项（未加载验证）' if installed else '未安装'}", "INFO" if installed else "WARN")
                events.log(diagnostics["capture_ready"], "WARN")
                if not diagnostics["packages"]["scapy"] and diagnostics["scapy_install_command"]:
                    events.log("该解释器的 Scapy 安装参数（需自行执行）：" + json.dumps(
                        diagnostics["scapy_install_command"], ensure_ascii=False), "WARN")
            return result
        if kind == "load-report":
            path = Path(request.get("report_path") or "").expanduser()
            report = annotate_report(load_report(path), request.get("overrides"))
            events.log(f"已载入 {path.name}；保存时间 {report.get('generated_at', '未记录')}。")
            return {"kind": kind, "report": report, "paths": {"json": str(path.resolve())},
                    "output_dir": str(path.resolve().parent), "cancelled": stop_event.is_set()}
        if kind == "demo":
            report = annotate_report(gui_demo_report(), request.get("overrides"))
            events.log("电脑、手机、NAS 和打印机均为演示设备，没有读取或扫描当前网络。", "WARN")
            snapshot = {"interfaces": [], "routes": [], "neighbors": [], "warnings": []}
        elif kind == "export":
            report = annotate_report(validate_report(request.get("report")), request.get("overrides"))
            snapshot = {}
        else:
            options = _options(request)
            pcap_path = None
            if kind == "import-pcap":
                snapshot, interface, pcap_path = _pcap_context(request)
            else:
                snapshot, interface = _live_context(request)
            scope, addresses, warnings = topology.make_scope(interface, options["cidr"], options["max_hosts"], active=kind == "scan")
            events.log(f"网卡 {interface['name']} · 本机 {interface['ipv4']}/{interface['prefixlen']} · 范围 {scope['cidr']}")
            for warning in snapshot.get("warnings", []) + warnings:
                events.log(warning, "WARN")
            probes, captured, identities = {}, {}, {}
            arp_probes, ip_probes = {}, {}
            neighbors = snapshot.get("neighbors", [])
            last_preview = 0.0

            def preview(*, force: bool = False, phase: str = "discovery") -> None:
                nonlocal last_preview
                now = time.monotonic()
                if not force and now - last_preview < 0.75:
                    return
                last_preview = now
                partial = topology.build_report(snapshot, interface, scope, mode=kind,
                    probes=probes, capture=captured, identities=identities,
                    neighbors=neighbors, warnings=warnings, duration_s=now - started)
                if kind == "scan":
                    _arp_summary(partial, arp_probes)
                partial["summary"]["in_progress"] = True
                partial["scope"]["partial"] = True
                events.send({"type": "preview", "kind": kind, "phase": phase,
                             "snapshot": copy.deepcopy(snapshot),
                             "report": annotate_report(partial, request.get("overrides"))})

            # Configuration is direct evidence for our own address.  Do not wait
            # for a remote reply or leave a previous demo on screen while probing.
            if kind in {"scan", "sniff", "observe"}:
                preview(force=True)
            if kind == "scan":
                events.log("正在进行局域网 ARP 发现：只查询所选网卡的直连 IPv4，不依赖设备响应 Ping。")

                def arp_update(partial: dict) -> None:
                    nonlocal arp_probes, probes
                    arp_probes = partial
                    probes = _combined_probes(arp_probes, ip_probes)
                    preview(phase="arp")

                arp_probes = lan.probe_arp(addresses, interface, timeout=options["timeout"],
                    stop_event=stop_event, update=arp_update)
                probes = _combined_probes(arp_probes, ip_probes)
                arp_state = arp_probes.get("status", "failed")
                arp_not_applicable = arp_probes.get("reason") == "no_on_link_targets"
                arp_labels = {"completed": "已完成", "skipped": "未执行", "partial": "部分完成",
                              "cancelled": "已停止", "failed": "执行失败"}
                events.log(f"ARP 发现：{arp_labels.get(arp_state, arp_state)} · 已处理 {arp_probes.get('completed', 0)}"
                           f" / {arp_probes.get('eligible_count', 0)} 个直连地址 · 收到 "
                           f"{len({host['ip'] for host in arp_probes.get('hosts', [])})} 个地址回应。",
                           "INFO" if arp_state == "completed" or arp_not_applicable else "WARN")
                capture_access = arp_probes.get("capture_access")
                if capture_access:
                    events.send({"type": "capture_access", "access": copy.deepcopy(capture_access)})
                    if capture_access.get("can_repair"):
                        events.log("如需恢复 macOS 的 ARP 发现，请点击“嗅探”，在权限提示中选择“修复抓包权限”。", "WARN")
                for message in arp_probes.get("warnings", []):
                    events.log(message, "WARN")
                if arp_state in {"skipped", "failed", "partial"} and not arp_not_applicable:
                    notice = "ARP 未执行或未完整执行，当前设备发现可能不完整；这不表示未发现的设备离线。"
                    warnings.append(notice)
                    events.log(notice, "WARN")
                    if arp_probes.get("reason") and not arp_probes.get("warnings"):
                        events.log(arp_probes["reason"], "WARN")
                preview(force=True, phase="arp")

                if not stop_event.is_set():
                    events.log("正在发现本地 mDNS / DNS-SD 与 SSDP 服务，补充设备名称、型号和类别线索。")

                def identity_update(partial: dict) -> None:
                    nonlocal identities
                    identities = partial
                    preview(phase="identification")

                known_addresses = [interface["ipv4"]]
                if interface.get("gateway"):
                    known_addresses.append(interface["gateway"])
                known_addresses.extend(item.get("ip") for item in neighbors if item.get("ip"))
                known_addresses.extend(item["ip"] for item in arp_probes.get("hosts", []))
                if not stop_event.is_set():
                    identities = discovery.discover_identities(interface, scope, stop_event=stop_event,
                        known_addresses=known_addresses, update=identity_update)
                    events.log(f"服务发现获得 {len(identities.get('devices', []))} 个地址的身份线索；通告内容不作为硬件认证。")
                    preview(force=True, phase="identification")
                    events.log(f"计划处理 {len(addresses)} 个远端地址，并发 {options['workers']}，超时 {options['timeout']} 秒。")
                    if options["ports"]:
                        events.log("显式 TCP 检测端口：" + ", ".join(map(str, options["ports"])))
                def probe_update(partial: dict) -> None:
                    nonlocal ip_probes, probes
                    ip_probes = partial
                    probes = _combined_probes(arp_probes, ip_probes)
                    preview(phase="scan")

                if not stop_event.is_set():
                    ip_probes = system.probe_hosts(addresses, interface, timeout=options["timeout"], workers=options["workers"],
                                                ports=options["ports"], stop_event=stop_event,
                                                progress=lambda done, total: events.progress(done, total, "scan"),
                                                update=probe_update)
                    probes = _combined_probes(arp_probes, ip_probes)
                events.log("正在读取探测后的邻居缓存。")
                refreshed_neighbors, more_warnings = system.read_neighbors(interface)
                # A failed or empty follow-up read does not invalidate the
                # cached evidence collected earlier in this same scan.
                if refreshed_neighbors:
                    neighbors = refreshed_neighbors
                warnings += more_warnings
                unique_responses = {item["ip"]: item for item in probes.get("hosts", [])}
                for item in list(unique_responses.values())[:128]:
                    events.log(f"收到地址回应：{item.get('ip')}" + (f" · RTT {item.get('rtt_ms')} ms" if item.get("rtt_ms") is not None else ""))
                if len(unique_responses) > 128:
                    events.log("其余响应地址可在设备清单中查看。")
            elif kind in {"sniff", "import-pcap"}:
                events.log(f"处理上限 {options['seconds']} 秒 / {options['packet_limit']} 帧，仅保留通信元数据。")
                captured = passive.capture(interface, seconds=options["seconds"], packet_limit=options["packet_limit"],
                                           stop_event=stop_event, pcap_path=pcap_path,
                                           progress=lambda done: events.progress(done, 0, "capture"))
                events.log(f"已处理 {captured.get('packet_count', 0)} 帧，得到 {len(captured.get('flows', []))} 条聚合通信记录。")
            else:
                events.log("只读取已有记录，未发送主动探测报文。")
            if stop_event.is_set():
                probes["cancelled"] = True
            report = topology.build_report(snapshot, interface, scope, mode="pcap" if kind == "import-pcap" else kind,
                                            probes=probes, capture=captured, identities=identities,
                                            neighbors=neighbors, warnings=warnings,
                                            duration_s=time.monotonic() - started)
            if kind == "scan":
                _arp_summary(report, arp_probes)
            if kind == "import-pcap":
                report["historical"] = True
                for record in report["devices"] + report["nodes"]:
                    for item in record.get("evidence", []):
                        if item.get("source") in {"local-config", "route-table"}:
                            item.update(source="user-provided-context", detail="离线分析上下文由用户提供，非当前系统配置。", timestamp=None)
            report = annotate_report(report, request.get("overrides"))
        cancelled = bool(report.get("summary", {}).get("cancelled") or stop_event.is_set())
        if cancelled:
            report.setdefault("summary", {})["cancelled"] = True
            report.setdefault("scope", {})["partial"] = True
            events.log("任务已停止，正在保留已有观察结果。", "WARN")
        for warning in dict.fromkeys(report.get("warnings", [])):
            events.log(warning, "WARN")
        paths, destination = _save(report, request, events)
        events.send({"type": "progress", "done": 1, "total": 1, "phase": "complete"})
        return {"kind": kind, "snapshot": snapshot, "report": report, "paths": paths,
                "output_dir": str(destination), "cancelled": cancelled}
    except Exception as exc:
        events.log(f"操作未完成：{exc}", "ERROR")
        if isinstance(exc, passive.CaptureUnavailable) and getattr(exc, "code", None) != "capture_permission_required":
            events.log("请先查看上方的具体失败原因；可点“环境诊断”检查程序实际使用的解释器和依赖版本，也可使用“开始扫描”或“读取缓存”。", "WARN")
        raise
