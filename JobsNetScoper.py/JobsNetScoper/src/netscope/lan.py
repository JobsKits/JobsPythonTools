"""Bounded, interface-bound ARP discovery of the selected local IPv4 link.

ARP answers are evidence observed during this run, not authenticated hardware
identities. No cache entry, requested address, or example device is promoted to
a response. The caller can continue ordinary IP discovery when layer 2 access
is unavailable.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import importlib
import ipaddress
import math
import sys
import threading
import time
from typing import Any, Callable

from .capture_permissions import check_capture_access, permission_error_access
from .system import macos_interface_mac, normalize_mac


_BATCH_SIZE = 64
_MAX_SECONDS = 12.0
_INTERVAL = 0.002


def _clean(value: Any, limit: int = 300) -> str:
    return " ".join(str(value).split())[:limit]


def _load_scapy() -> Any:
    return importlib.import_module("scapy.all")


def _source_context(interface: dict) -> tuple[str, ipaddress.IPv4Network]:
    if not isinstance(interface, dict):
        raise ValueError("ARP 发现需要有效的所选网卡。")
    if not isinstance(interface.get("ipv4"), str):
        raise ValueError("所选网卡缺少有效 IPv4 地址。")
    source = ipaddress.IPv4Address(interface.get("ipv4", ""))
    prefix = interface.get("prefixlen")
    if isinstance(prefix, bool) or not isinstance(prefix, int) or not 0 <= prefix <= 32:
        raise ValueError("所选网卡缺少有效 IPv4 前缀。")
    network = ipaddress.IPv4Network((source, prefix), strict=False)
    if (source.is_unspecified or source.is_multicast or source.is_loopback
            or int(source) == 0xffffffff or
            (prefix < 31 and source in (network.network_address, network.broadcast_address))):
        raise ValueError("所选网卡的 IPv4 不能用于 ARP 发现。")
    return str(source), network


def _device(scapy: Any, interface: dict, source: str) -> tuple[Any, str, set[str]]:
    """Resolve the *selected* device, including Windows Npcap GUID interfaces."""
    matches = []
    for candidate in scapy.conf.ifaces.values():
        addresses = {str(getattr(candidate, "ip", ""))}
        for values in getattr(candidate, "ips", {}).values():
            values = [values] if isinstance(values, str) else values
            addresses.update(str(value).split("%", 1)[0] for value in values)
        same_name = (bool(interface.get("name")) and
                     str(interface["name"]) in {str(getattr(candidate, "name", "")),
                                               str(getattr(candidate, "network_name", ""))})
        same_index = (interface.get("index") is not None and
                      str(interface["index"]) == str(getattr(candidate, "index", "")))
        if source in addresses and (same_name or same_index):
            matches.append(candidate)
    if len(matches) != 1:
        raise ValueError("Scapy 无法唯一匹配所选网卡及 IPv4；请刷新网卡，Windows 还需检查 Npcap。")
    candidate = matches[0]
    normalize_interface_address = macos_interface_mac if sys.platform == "darwin" else normalize_mac
    mac = normalize_interface_address(getattr(candidate, "mac", None))
    configured_mac = normalize_interface_address(interface.get("mac"))
    if configured_mac and mac and configured_mac != mac:
        raise ValueError("所选网卡的 MAC 与捕获接口不一致，请刷新网卡后重试。")
    mac = mac or configured_mac
    if mac is None:
        raise ValueError("所选网卡没有有效以太网 MAC；该接口不适用 ARP 发现。")
    names = {str(value) for value in (interface.get("name"), interface.get("index"),
             getattr(candidate, "name", None), getattr(candidate, "network_name", None),
             getattr(candidate, "index", None), str(candidate)) if value is not None and str(value)}
    return candidate, mac, names


def _answer(scapy: Any, sent: Any, received: Any, targets: set[str], source: str,
            source_mac: str, names: set[str]) -> tuple[str, str] | None:
    """Correlate layer-2 replies; ARP itself does not authenticate the sender."""
    try:
        request = sent.getlayer(scapy.ARP)
        reply = received.getlayer(scapy.ARP)
        sent_frame = sent.getlayer(scapy.Ether)
        frame = received.getlayer(scapy.Ether)
        if any(value is None for value in (request, reply, sent_frame, frame)):
            return None
        requested = str(request.pdst)
        if (requested not in targets or int(request.op) != 1 or str(request.psrc) != source
                or normalize_mac(request.hwsrc) != source_mac
                or normalize_mac(sent_frame.src) != source_mac
                or str(sent_frame.dst).lower() != "ff:ff:ff:ff:ff:ff"):
            return None
        if (int(reply.op) != 2 or int(reply.hwtype) != 1 or int(reply.ptype) != 0x0800
                or reply.hwlen not in (None, 6) or reply.plen not in (None, 4)
                or str(reply.psrc) != requested or str(reply.pdst) != source
                or normalize_mac(reply.hwdst) != source_mac):
            return None
        mac = normalize_mac(reply.hwsrc)
        if (mac is None or mac == source_mac or normalize_mac(frame.src) != mac
                or str(frame.dst).lower() not in (source_mac, "ff:ff:ff:ff:ff:ff")):
            return None
        observed_interface = getattr(received, "sniffed_on", None)
        # srp passes one already-bound L2 socket to AsyncSniffer; Scapy labels
        # that socket "socket0", not the physical interface name. Its binding
        # was verified above. A real, conflicting interface label is rejected.
        if observed_interface not in (None, "socket0") and str(observed_interface) not in names:
            return None
        return requested, mac
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def probe_arp(addresses: list[str], interface: dict, *, timeout: float = 0.8,
              stop_event: threading.Event | None = None,
              update: Callable[[dict], None] | None = None) -> dict:
    """Request only eligible addresses on this interface, then keep real replies.

    Input is bounded to 4096 addresses. Calls use batches of 64, a receive wait
    of at most one second, one retry, and a 12-second stage budget. Cancellation
    prevents the next batch and retains responses from the current bounded call.
    ``attempted`` counts submitted targets, not a claim that every frame reached
    the wire; ``completed`` counts targets whose send/receive call returned.
    Scapy retains at most the first matching answer per request. Any conflicting
    records returned by a backend are preserved, but this is not a comprehensive
    duplicate-address detector.
    """
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or not 0.1 <= timeout <= 10:
        raise ValueError("ARP 超时必须在 0.1–10 秒之间。")
    if not isinstance(addresses, (list, tuple)) or len(addresses) > 4096:
        raise ValueError("单次 ARP 发现最多接受 4096 个 IPv4 地址。")
    if any(not isinstance(value, str) for value in addresses):
        raise ValueError("ARP 目标必须是 IPv4 地址文本。")
    source, network = _source_context(interface)
    targets = []
    skipped = 0
    for value in dict.fromkeys(addresses):
        address = ipaddress.IPv4Address(value)
        if (str(address) == source or address not in network or address.is_unspecified
                or address.is_multicast or address.is_loopback or int(address) == 0xffffffff
                or (network.prefixlen < 31 and address in (network.network_address, network.broadcast_address))):
            skipped += 1
            continue
        targets.append(str(address))
    stop_event = stop_event or threading.Event()
    result: dict[str, Any] = {
        "method": "arp", "status": "running", "reason": "", "hosts": [], "warnings": [],
        "attempted": 0, "completed": 0, "cancelled": False, "eligible_count": len(targets),
        "skipped_count": skipped, "budget_exhausted": False,
    }
    observations: dict[str, dict] = {}

    def publish() -> None:
        result["hosts"] = sorted(observations.values(), key=lambda item: int(ipaddress.IPv4Address(item["ip"])))
        if update is not None:
            try:
                update(copy.deepcopy(result))
            except Exception:
                pass

    def finish(status: str, reason: str = "", warning: str = "") -> dict:
        result.update(status=status, reason=reason, cancelled=stop_event.is_set())
        if warning and warning not in result["warnings"]:
            result["warnings"].append(warning)
        publish()
        return result

    if stop_event.is_set():
        return finish("cancelled", "cancelled")
    if not targets:
        return finish("skipped", "no_on_link_targets", "ARP 发现跳过：本次范围没有所选网卡直连子网内的远端地址。")
    if interface.get("is_up") is False:
        return finish("skipped", "interface_down", "ARP 发现跳过：所选网卡未连接。")
    if skipped:
        result["warnings"].append(f"ARP 仅检测所选网卡直连子网 {network}，已跳过 {skipped} 个不适用地址。")
    try:
        access = check_capture_access()
    except Exception as exc:
        return finish("skipped", "preflight_unavailable",
                      "ARP 发现未执行：捕获权限检查失败：" + _clean(type(exc).__name__ + ": " + str(exc)))
    if access.status in ("permission_required", "unavailable"):
        result["capture_access"] = access.as_dict()
        return finish("skipped", access.status,
                      "ARP 发现未执行：" + access.detail + " 本次继续使用其他发现方式，不把无回应判为离线。")
    try:
        scapy = _load_scapy()
    except Exception as exc:
        denied = permission_error_access(exc)
        if denied is not None:
            result["capture_access"] = denied.as_dict()
        return finish("skipped", "permission_required" if denied else "dependency_unavailable",
                      "ARP 发现未执行：Scapy 后端无法加载：" + _clean(type(exc).__name__ + ": " + str(exc)))
    try:
        device, source_mac, names = _device(scapy, interface, source)
    except (AttributeError, TypeError, ValueError, OSError) as exc:
        return finish("skipped", "interface_unavailable", "ARP 发现未执行：" + _clean(exc))

    deadline = time.monotonic() + _MAX_SECONDS
    for offset in range(0, len(targets), _BATCH_SIZE):
        if stop_event.is_set():
            break
        batch = targets[offset:offset + _BATCH_SIZE]
        remaining = deadline - time.monotonic()
        send_allowance = 2 * len(batch) * _INTERVAL
        if remaining <= send_allowance + 0.2:
            result["budget_exhausted"] = True
            break
        wait = min(float(timeout), 1.0, (remaining - send_allowance) / 2)
        packets = [scapy.Ether(src=source_mac, dst="ff:ff:ff:ff:ff:ff") /
                   scapy.ARP(op=1, psrc=source, hwsrc=source_mac, pdst=address,
                             hwdst="00:00:00:00:00:00") for address in batch]
        result["attempted"] += len(batch)
        try:
            # Keep send errors in this worker instead of Scapy's send thread,
            # where a permission failure can otherwise look like no responses.
            answered, _ = scapy.srp(packets, iface=device, promisc=False, timeout=wait, retry=1,
                                    inter=_INTERVAL, verbose=False, multi=False,
                                    threaded=False, chainEX=True)
        except Exception as exc:
            denied = permission_error_access(exc)
            if denied is not None:
                result["capture_access"] = denied.as_dict()
            reason = "permission_required" if denied else "backend_unavailable"
            return finish("partial" if result["completed"] else "failed", reason,
                          "ARP 发送/接收失败：" + _clean(type(exc).__name__ + ": " + str(exc))
                          + "；继续使用其他发现方式，ARP 未响应不作为离线证明。")
        result["completed"] += len(batch)
        for sent, received in answered:
            match = _answer(scapy, sent, received, set(batch), source, source_mac, names)
            if match is None:
                continue
            address, mac = match
            timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            record = observations.setdefault(address, {
                "ip": address, "mac": mac, "status": "responded", "rtt_ms": None,
                "open_ports": [], "evidence": [], "last_seen": timestamp,
            })
            if record.get("mac") != mac:
                conflicts = set(record.get("mac_conflicts", []))
                if record.get("mac"):
                    conflicts.add(record["mac"])
                conflicts.add(mac)
                record.update(mac=None, mac_conflicts=sorted(conflicts))
            item = {"source": "arp-reply", "confidence": "observed", "timestamp": timestamp,
                    "detail": f"在所选网卡 {_clean(interface.get('name', ''), 80)} 收到本次请求对应的 ARP Reply：{address} → {mac}；ARP 声明未经硬件身份认证。"}
            if item not in record["evidence"]:
                record["evidence"].append(item)
            record["last_seen"] = timestamp
        publish()

    by_mac: dict[str, list[str]] = {}
    for record in observations.values():
        for mac in record.get("mac_conflicts", []) or [record.get("mac")]:
            if mac:
                by_mac.setdefault(mac, []).append(record["ip"])
        if record.get("mac_conflicts"):
            result["warnings"].append(f"{record['ip']} 收到不同 MAC 的 ARP 应答；可能是地址冲突或代理，未选定唯一 MAC。")
    for mac, values in by_mac.items():
        if len(values) > 1:
            result["warnings"].append(f"同一 MAC {mac} 对 {len(values)} 个 IPv4 地址返回 ARP 应答；可能是代理 ARP 或多地址接口，不能据此认定为多台物理设备。")
    if stop_event.is_set():
        return finish("cancelled", "cancelled")
    if result["budget_exhausted"]:
        return finish("partial", "time_budget", "ARP 发现达到 12 秒阶段上限，仅保留已取得的应答；剩余地址未完成 ARP 探测。")
    return finish("completed")
