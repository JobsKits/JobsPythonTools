"""Optional, bounded packet metadata collection; importing this module needs no Scapy.

This module neither sends packets nor writes captures.  Ethernet/IP payload bytes
exist only while a callback inspects their headers.  In particular an Ethernet
next-hop address is never assigned to a remote IP endpoint.
"""

from __future__ import annotations

import copy
import importlib
import ipaddress
import math
import struct
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .capture_permissions import CaptureAccess, check_capture_access, permission_error_access


_CAPTURE_POLL_SECONDS = 0.1
_CAPTURE_SHUTDOWN_SECONDS = 3.0


class CaptureUnavailable(RuntimeError):
    """Capture cannot start or complete; the basic scanner remains usable."""


class CapturePermissionRequired(CaptureUnavailable):
    """A distinct, actionable OS permission failure (not a missing package)."""

    code = "capture_permission_required"

    def __init__(self, access: CaptureAccess, message: str | None = None) -> None:
        self.access = access
        super().__init__(message or access.detail)


def _timestamp(value: float | None = None) -> str:
    try:
        moment = datetime.fromtimestamp(float(value), timezone.utc) if value is not None else datetime.now(timezone.utc)
    except (ValueError, OverflowError, OSError, TypeError):
        moment = datetime.now(timezone.utc)
    return moment.isoformat(timespec="seconds")


def _mac(raw: bytes) -> str | None:
    if len(raw) != 6 or raw == b"\0" * 6 or raw[0] & 1:
        return None
    return ":".join(f"{byte:02x}" for byte in raw)


def _text(raw: bytes, limit: int = 160) -> str:
    # Network names are untrusted text, not markup or terminal control sequences.
    text = raw.decode("utf-8", errors="replace")
    return "".join(char if char.isprintable() else " " for char in text).strip()[:limit]


def _identifier(raw: bytes, *, chassis: bool) -> str:
    subtype, value = raw[0], raw[1:]
    mac_type, network_type = (4, 5) if chassis else (3, 4)
    if subtype == mac_type and len(value) == 6:
        return ":".join(f"{byte:02x}" for byte in value)
    if subtype == network_type and value:
        if value[0] == 1 and len(value) == 5:
            return str(ipaddress.IPv4Address(value[1:]))
        if value[0] == 2 and len(value) == 17:
            return str(ipaddress.IPv6Address(value[1:]))
        return value.hex()[:160]
    return _text(value) or value.hex()[:160]


def parse_lldp(payload: bytes) -> dict[str, Any] | None:
    """Parse a complete LLDPDU, returning None for truncated/invalid mandatory TLVs.

    Mandatory chassis, port and TTL TLVs must occur in order, exactly once.
    Optional TLVs are not interpreted beyond the system name.  An observed LLDP
    advertisement is not by itself proof of a physical direct connection.
    """
    offset = 0
    mandatory: list[int] = []
    result: dict[str, Any] = {"chassis_id": "", "port_id": "", "system_name": "", "ttl": 0}
    while offset + 2 <= len(payload):
        header = int.from_bytes(payload[offset:offset + 2], "big")
        offset += 2
        kind, size = header >> 9, header & 0x1FF
        if offset + size > len(payload):
            return None
        value = payload[offset:offset + size]
        offset += size
        if kind == 0:
            return result if size == 0 and mandatory == [1, 2, 3] else None
        if len(mandatory) < 3 and kind != len(mandatory) + 1:
            return None
        if kind in (1, 2, 3):
            if kind in mandatory:
                return None
            mandatory.append(kind)
            if kind in (1, 2):
                if size < 2 or not 1 <= value[0] <= 7:
                    return None
                result["chassis_id" if kind == 1 else "port_id"] = _identifier(value, chassis=kind == 1)
            elif size == 2:
                result["ttl"] = int.from_bytes(value, "big")
            else:
                return None
        elif kind == 5:
            result["system_name"] = _text(value)
    return None


class PacketSummaryCollector:
    """Aggregate only metadata with strict upper bounds on every keyed collection."""

    def __init__(
        self,
        interface: dict[str, Any],
        *,
        max_devices: int = 4096,
        max_flows: int = 8192,
        max_advertisements: int = 256,
    ) -> None:
        self.interface = dict(interface)
        try:
            self.network = ipaddress.IPv4Network(f"{interface['ipv4']}/{interface['prefixlen']}", strict=False)
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError("被动分析需要有效的所选网卡 IPv4 地址和前缀长度。") from exc
        self.max_devices = max(1, min(int(max_devices), 4096))
        self.max_flows = max(1, min(int(max_flows), 8192))
        self.max_advertisements = max(1, min(int(max_advertisements), 256))
        self.packet_count = 0
        self._devices: dict[str, dict[str, Any]] = {}
        self._flows: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._advertisements: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._warnings: dict[str, str] = {}
        self._dropped = {"devices": 0, "flows": 0, "advertisements": 0}

    def warn(self, code: str, message: str) -> None:
        if code not in self._warnings and len(self._warnings) < 32:
            self._warnings[code] = message

    def _local_source(self, address: str) -> bool:
        try:
            ip = ipaddress.IPv4Address(address)
        except ipaddress.AddressValueError:
            return False
        if ip not in self.network or ip.is_multicast or ip.is_unspecified or ip.is_loopback:
            return False
        return self.network.prefixlen >= 31 or ip not in (self.network.network_address, self.network.broadcast_address)

    def _observe_device(self, ip: str, mac: str | None, source: str, when: str, detail: str) -> None:
        if not self._local_source(ip):
            return
        device = self._devices.get(ip)
        if device is None:
            if len(self._devices) >= self.max_devices:
                self._dropped["devices"] += 1
                self.warn("device-limit", "被动设备记录达到上限；后续新地址未纳入设备表。")
                return
            device = {
                "ip": ip,
                "mac": mac,
                "status": "observed",
                "interface": str(self.interface.get("name", "")),
                "last_seen": when,
                "evidence": [],
            }
            self._devices[ip] = device
        elif mac:
            conflicts = device.get("mac_conflicts")
            if conflicts is not None:
                if mac not in conflicts and len(conflicts) < 4:
                    conflicts.append(mac)
            elif device["mac"] and mac != device["mac"]:
                device["mac_conflicts"] = [device["mac"], mac]
                device["mac"] = None
                self.warn("mac-conflict", "观察到同一 IPv4 对应多个 MAC；冲突地址不合并为确定的硬件身份。")
            elif device["mac"] is None:
                device["mac"] = mac
        device["last_seen"] = when
        evidence = {"source": source, "detail": detail, "confidence": "observed", "timestamp": when}
        for index, old in enumerate(device["evidence"]):
            if old["source"] == source:
                device["evidence"][index] = evidence
                break
        else:
            # There are only two recognized evidence sources.
            device["evidence"].append(evidence)

    def _flow(self, source: str, target: str, protocol: str, size: int) -> None:
        key = (source, target, protocol)
        flow = self._flows.get(key)
        if flow is None:
            if len(self._flows) >= self.max_flows:
                self._dropped["flows"] += 1
                self.warn("flow-limit", "通信关系记录达到上限；后续新关系未纳入统计。")
                return
            flow = {"source": source, "target": target, "protocol": protocol, "packets": 0, "bytes": 0}
            self._flows[key] = flow
        flow["packets"] += 1
        flow["bytes"] += max(0, int(size))

    def _parse_ip(self, data: bytes, source_mac: str | None, when: str, size: int) -> None:
        if not data:
            return
        version = data[0] >> 4
        if version == 4:
            if len(data) < 20:
                return
            header_size = (data[0] & 0x0F) * 4
            total_size = int.from_bytes(data[2:4], "big")
            if header_size < 20 or header_size > len(data) or total_size < header_size:
                return
            source = ipaddress.IPv4Address(data[12:16])
            target = ipaddress.IPv4Address(data[16:20])
            if source.is_multicast or source.is_unspecified or source == ipaddress.IPv4Address("255.255.255.255"):
                return
            protocol_number = data[9]
            protocol = {1: "ICMP", 6: "TCP", 17: "UDP"}.get(protocol_number, f"IPv4/{protocol_number}")
            self._observe_device(
                str(source), source_mac, "ip-source", when,
                "在所选接口观察到以此 IPv4 为源地址的报文；不据此判断设备型号或物理接线。",
            )
        elif version == 6:
            if len(data) < 40:
                return
            source = ipaddress.IPv6Address(data[8:24])
            target = ipaddress.IPv6Address(data[24:40])
            if source.is_multicast or source.is_unspecified:
                return
            protocol_number = data[6]
            protocol = {6: "TCP/IPv6", 17: "UDP/IPv6", 58: "ICMPv6"}.get(protocol_number, f"IPv6/{protocol_number}")
            # IPv6 extension headers are not guessed or decoded as transport headers.
        else:
            return
        self._flow(str(source), str(target), protocol, size)

    def feed_ip(self, data: bytes, *, timestamp: float | None = None, wire_length: int | None = None) -> None:
        """Accept an IP packet from a non-Ethernet interface; no MAC is inferred."""
        self.packet_count += 1
        self._parse_ip(data, None, _timestamp(timestamp), wire_length if wire_length is not None else len(data))

    def feed_ethernet(self, frame: bytes, *, timestamp: float | None = None, wire_length: int | None = None) -> None:
        """Inspect Ethernet headers and discard frame bytes before returning."""
        self.packet_count += 1
        if len(frame) < 14:
            return
        source_mac = _mac(frame[6:12])
        ethertype = int.from_bytes(frame[12:14], "big")
        offset = 14
        for _ in range(4):
            if ethertype not in (0x8100, 0x88A8, 0x9100):
                break
            if offset + 4 > len(frame):
                return
            ethertype = int.from_bytes(frame[offset + 2:offset + 4], "big")
            offset += 4
        else:
            if ethertype in (0x8100, 0x88A8, 0x9100):
                return
        data = frame[offset:]
        when = _timestamp(timestamp)
        size = wire_length if wire_length is not None else len(frame)
        if ethertype in (0x0800, 0x86DD):
            self._parse_ip(data, source_mac, when, size)
        elif ethertype == 0x0806:
            if len(data) < 28:
                return
            hardware, protocol, hw_size, ip_size, operation = struct.unpack("!HHBBH", data[:8])
            if (hardware, protocol, hw_size, ip_size) != (1, 0x0800, 6, 4) or operation not in (1, 2):
                return
            sender_mac = _mac(data[8:14])
            if not sender_mac:
                return
            sender_ip = str(ipaddress.IPv4Address(data[14:18]))
            if source_mac and sender_mac != source_mac:
                self.warn("arp-header-mismatch", "收到二层源地址与 ARP 声明不一致的报文；记录保留为地址声明，不能视为身份认证。")
            action = "请求" if operation == 1 else "应答"
            self._observe_device(sender_ip, sender_mac, "arp", when, f"观察到 ARP {action}的发送端地址声明；ARP 查询目标不计作已发现设备。")
        elif ethertype == 0x88CC and source_mac:
            advertisement = parse_lldp(data)
            if advertisement is None:
                self.warn("invalid-lldp", "收到无法完整解析的 LLDP 通告，已忽略该条通告。")
                return
            key = (source_mac, advertisement["chassis_id"], advertisement["port_id"])
            if key not in self._advertisements and len(self._advertisements) >= self.max_advertisements:
                self._dropped["advertisements"] += 1
                self.warn("advertisement-limit", "LLDP 通告记录达到上限；后续新通告未纳入报告。")
                return
            advertisement.update({"protocol": "LLDP", "source_mac": source_mac, "last_seen": when})
            self._advertisements[key] = advertisement

    def result(self, *, cancelled: bool = False) -> dict[str, Any]:
        return {
            "devices": copy.deepcopy(sorted(self._devices.values(), key=lambda item: int(ipaddress.IPv4Address(item["ip"])))),
            "flows": copy.deepcopy(sorted(self._flows.values(), key=lambda item: (-item["packets"], item["source"], item["target"], item["protocol"]))),
            "advertisements": copy.deepcopy(list(self._advertisements.values())),
            "packet_count": self.packet_count,
            "warnings": list(self._warnings.values()),
            "cancelled": cancelled,
            "dropped_observations": dict(self._dropped),
        }


def _load_scapy() -> Any:
    try:
        return importlib.import_module("scapy.all")
    except (ImportError, OSError) as exc:
        raise CaptureUnavailable(
            "被动嗅探需要可选依赖 Scapy。请先安装 Scapy；Windows 还需安装 Npcap。基础扫描不受影响。"
        ) from exc


def _resolve_interface(scapy: Any, interface: dict[str, Any]) -> Any:
    """Match the actual Scapy capture interface by IP, including Windows GUIDs."""
    wanted_ip = str(interface.get("ipv4", ""))
    matches = []
    for device in scapy.conf.ifaces.values():
        addresses = {str(getattr(device, "ip", ""))}
        for values in getattr(device, "ips", {}).values():
            if isinstance(values, str):
                values = [values]
            addresses.update(str(value).split("%", 1)[0] for value in values)
        if wanted_ip in addresses:
            matches.append(device)
    if len(matches) == 1:
        return matches[0]
    if matches:
        exact = [device for device in matches if (
            (interface.get("index") is not None and str(getattr(device, "index", "")) == str(interface["index"]))
            or str(getattr(device, "name", "")) == str(interface.get("name", ""))
        )]
        if len(exact) == 1:
            return exact[0]
        raise CaptureUnavailable(f"多个抓包接口拥有 {wanted_ip}，无法确定所选网卡；请检查重复地址或虚拟网卡。")
    raise CaptureUnavailable(
        f"抓包接口中找不到所选 IPv4 {wanted_ip}。请检查网卡地址是否变化；Windows 请确认 Npcap 已安装且可访问。"
    )


def _capture_error(exc: Exception) -> CaptureUnavailable:
    detail = _text(str(exc).encode("utf-8", errors="replace"), 300)
    message = f"抓包未完成：{type(exc).__name__}: {detail}"
    access = permission_error_access(exc)
    if access is not None:
        return CapturePermissionRequired(access, message + " " + access.detail)
    return CaptureUnavailable(message)


def _stop_sniffer(sniffer: Any, ready: threading.Event) -> None:
    """Wake an idle capture and bound the wait for driver initialization/exit."""
    thread = getattr(sniffer, "thread", None)
    if thread is None or thread.ident is None:
        return
    deadline = time.monotonic() + _CAPTURE_SHUTDOWN_SECONDS
    stop_requested = False
    stop_error: Exception | None = None
    while thread.is_alive():
        if ready.is_set() and getattr(sniffer, "running", False) and not stop_requested:
            stop_requested = True
            try:
                # The default stop() joins without a timeout.  Its control pipe
                # can wake an idle socket; joining remains our responsibility.
                sniffer.stop(join=False)
            except Exception as exc:
                # Normal completion can race stop().  Give the worker a bounded
                # chance to exit, and use join() to surface its actual failure.
                stop_error = exc
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            message = "抓包驱动未及时停止；请关闭本程序进程后检查驱动。"
            if stop_error is not None:
                message += f" {_capture_error(stop_error)}"
            raise CaptureUnavailable(message) from stop_error
        sniffer.join(timeout=min(_CAPTURE_POLL_SECONDS, remaining))
    sniffer.join(timeout=0)  # Forward an exception even if the worker already exited.


def capture(
    interface: dict[str, Any],
    *,
    seconds: int = 30,
    packet_limit: int = 20_000,
    stop_event: threading.Event | None = None,
    progress: Callable[[int], None] | None = None,
    pcap_path: Path | None = None,
) -> dict[str, Any]:
    """Capture or stream-read metadata with time/packet/memory bounds.

    Live capture uses ordinary non-promiscuous reception, not monitor mode.  A
    stop event or elapsed deadline ends an idle live capture through
    AsyncSniffer's control pipe, without marking a timed completion as cancelled.
    Offline files are read a packet at a time, without requiring capture rights.
    """
    if isinstance(seconds, bool) or not math.isfinite(float(seconds)) or not 1 <= float(seconds) <= 3600:
        raise ValueError("嗅探时长必须在 1–3600 秒之间。")
    if isinstance(packet_limit, bool) or not isinstance(packet_limit, int) or not 1 <= packet_limit <= 1_000_000:
        raise ValueError("报文数量上限必须在 1–1000000 之间。")
    collector = PacketSummaryCollector(interface)
    cancellation = stop_event if stop_event is not None else threading.Event()
    if cancellation.is_set():
        return collector.result(cancelled=True)
    if pcap_path is None:
        access = check_capture_access()
        if access.status == "permission_required":
            raise CapturePermissionRequired(access)
        if access.status == "unavailable":
            raise CaptureUnavailable(access.detail)
    scapy = _load_scapy()
    last_progress = time.monotonic()

    def update_progress(force: bool = False) -> None:
        nonlocal last_progress
        now = time.monotonic()
        if progress is not None and (force or now - last_progress >= 0.25):
            last_progress = now
            try:
                progress(collector.packet_count)
            except Exception:
                collector.warn("progress-callback", "进度显示回调失败；已继续收集报文元数据。")

    def receive(packet: Any) -> None:
        if cancellation.is_set() or collector.packet_count >= packet_limit:
            return
        previous_count = collector.packet_count
        try:
            stamp = float(packet.time) if hasattr(packet, "time") else None
            wire_length = getattr(packet, "wirelen", None)
            ethernet = packet.getlayer(scapy.Ether)
            if ethernet is not None:
                collector.feed_ethernet(bytes(ethernet), timestamp=stamp, wire_length=wire_length)
            else:
                ip_layer = packet.getlayer(scapy.IP)
                if ip_layer is None:
                    ip_layer = packet.getlayer(scapy.IPv6)
                if ip_layer is not None:
                    collector.feed_ip(bytes(ip_layer), timestamp=stamp, wire_length=wire_length)
                else:
                    collector.packet_count += 1
        except (ValueError, TypeError, AttributeError, OverflowError):
            collector.warn("packet-decode", "部分报文格式无法解析；其内容未保存。")
        finally:
            # A malformed packet still consumes the processing budget.  Without
            # this, a malformed offline capture could evade the packet limit.
            if collector.packet_count == previous_count:
                collector.packet_count += 1

    started_at = time.monotonic()
    if pcap_path is not None:
        source = Path(pcap_path).expanduser()
        if not source.is_file():
            raise CaptureUnavailable(f"找不到抓包文件：{source}")
        collector.warn("offline", "这些是导入文件中记录的历史报文，不代表设备当前在线。")
        try:
            with scapy.PcapReader(str(source)) as reader:
                for packet in reader:
                    if cancellation.is_set() or collector.packet_count >= packet_limit:
                        break
                    if time.monotonic() - started_at >= seconds:
                        collector.warn("offline-time-limit", "读取达到时长上限，抓包文件可能尚未处理完。")
                        break
                    receive(packet)
                    update_progress()
        except KeyboardInterrupt:
            cancellation.set()
        except Exception as exc:
            raise CaptureUnavailable(f"无法读取抓包文件：{_text(str(exc).encode('utf-8'), 300)}") from exc
    else:
        ready = threading.Event()
        sniffer = None
        try:
            device = _resolve_interface(scapy, interface)
            sniffer = scapy.AsyncSniffer(
                iface=device,
                count=packet_limit,
                store=False,
                promisc=False,
                prn=receive,
                started_callback=ready.set,
            )
            try:
                sniffer.start()
                deadline = started_at + float(seconds)
                while sniffer.thread.is_alive():
                    now = time.monotonic()
                    if cancellation.is_set() or now >= deadline:
                        break
                    if not ready.is_set() and now - started_at > 10.0:
                        raise CaptureUnavailable("抓包接口初始化超过 10 秒；请检查捕获驱动和权限。")
                    # Scapy 2.8 rejects timeout in AsyncSniffer's constructor.
                    # Public join() also forwards worker errors while we wait.
                    sniffer.join(timeout=min(_CAPTURE_POLL_SECONDS, deadline - now))
                    update_progress()
                sniffer.join(timeout=0)
            except KeyboardInterrupt:
                cancellation.set()
            finally:
                _stop_sniffer(sniffer, ready)
        except CaptureUnavailable:
            raise
        except Exception as exc:
            raise _capture_error(exc) from exc
    if collector.packet_count >= packet_limit:
        collector.warn("packet-limit", "达到报文数量上限，收集已停止；结果可能仅覆盖部分时间。")
    update_progress(force=True)
    result = collector.result(cancelled=cancellation.is_set())
    result["duration_s"] = round(time.monotonic() - started_at, 3)
    result["source"] = "pcap" if pcap_path is not None else "live"
    result["truncated"] = (collector.packet_count >= packet_limit
                           or "offline-time-limit" in collector._warnings
                           or any(collector._dropped.values()))
    return result
