"""Bounded, ordinary-user LAN identity discovery (mDNS/DNS-SD and SSDP).

Only ``scan`` calls this module.  It uses source-bound UDP queries on the local
link, never a public resolver, a port sweep, a login, or a capture device.  The
DNS-SD PTR -> SRV -> A chain is resolved before attributing a service to an IP;
the multicast responder's source address is not substituted for a missing A
record.  UPnP descriptions are optional and fetched only from the exact numeric
IPv4 address that advertised them.  All records are unauthenticated evidence.

Protocol references: RFC 6762 sections 5.1/6.7, RFC 6763 sections 5/6/12, and
UPnP Device Architecture 2.0 (OCF, 2020-04-17), Discovery and Description.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import ipaddress
import math
import re
import select
import socket
import struct
import threading
import time
from typing import Any, Callable
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from .identification import clean_text


_MDNS = ("224.0.0.251", 5353)
_SSDP = ("239.255.255.250", 1900)
_MAX_PACKETS = 512
_MAX_QUERIES = 80
_MAX_RECORDS = 1024
_MAX_DEVICES = 256
_MAX_DESCRIPTION_BYTES = 32768
_SERVICE_TYPES = (
    "_services._dns-sd._udp.local.", "_device-info._tcp.local.",
    "_workstation._tcp.local.", "_ipp._tcp.local.", "_ipps._tcp.local.",
    "_printer._tcp.local.", "_pdl-datastream._tcp.local.",
    "_smb._tcp.local.", "_adisk._tcp.local.", "_airplay._tcp.local.",
    "_raop._tcp.local.", "_googlecast._tcp.local.", "_hap._tcp.local.",
    "_http._tcp.local.",
)
_TXT_KEYS = {"model", "md", "ty", "product", "usb_mdl", "usb_mfg", "fn", "manufacturer"}


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _labels(name: str | tuple[str, ...]) -> tuple[str, ...]:
    return tuple(name.rstrip(".").split(".")) if isinstance(name, str) else name


def _display(name: tuple[str, ...]) -> str:
    return clean_text(".".join(name) + ".", 255)


def _key(name: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(label.lower() for label in name)


def _dns_name(data: bytes, offset: int) -> tuple[tuple[str, ...], int]:
    """Read one DNS name with bounds, compression-cycle and length checks."""
    labels = []
    next_offset = None
    visited: set[int] = set()
    size = 1
    while True:
        if offset >= len(data) or offset in visited or len(visited) >= 128:
            raise ValueError("invalid DNS name")
        visited.add(offset)
        length = data[offset]
        if length & 0xC0 == 0xC0:
            if offset + 1 >= len(data):
                raise ValueError("truncated DNS pointer")
            if next_offset is None:
                next_offset = offset + 2
            offset = ((length & 0x3F) << 8) | data[offset + 1]
            continue
        if length & 0xC0:
            raise ValueError("invalid DNS label")
        offset += 1
        if not length:
            return tuple(labels), next_offset if next_offset is not None else offset
        size += length + 1
        if offset + length > len(data) or size > 255:
            raise ValueError("oversized DNS name")
        labels.append(data[offset:offset + length].decode("utf-8", errors="replace"))
        offset += length


def _encode_name(name: str | tuple[str, ...]) -> bytes:
    result = bytearray()
    for label in _labels(name):
        encoded = label.encode("utf-8")
        if not encoded or len(encoded) > 63:
            raise ValueError("invalid DNS question label")
        result.extend(bytes([len(encoded)]) + encoded)
    result.append(0)
    if len(result) > 255:
        raise ValueError("oversized DNS question")
    return bytes(result)


def dns_question(name: str | tuple[str, ...], record_type: int) -> bytes:
    # Ephemeral source ports request legacy unicast replies (RFC 6762 §6.7).
    return struct.pack("!HHHHHH", 0, 0, 1, 0, 0, 0) + _encode_name(name) + struct.pack("!HH", record_type, 1)


def parse_dns_response(data: bytes) -> list[dict]:
    """Extract only A/PTR/SRV/TXT metadata, ignoring malformed packets entirely."""
    if not 12 <= len(data) <= 16384:
        return []
    try:
        _, flags, questions, answers, authority, additional = struct.unpack("!HHHHHH", data[:12])
        if not flags & 0x8000 or flags & 0x780F or questions > 64 or answers + authority + additional > 128:
            return []
        offset = 12
        for _ in range(questions):
            _, offset = _dns_name(data, offset)
            offset += 4
            if offset > len(data):
                return []
        records = []
        for _ in range(answers + authority + additional):
            name, offset = _dns_name(data, offset)
            kind, cls, ttl, length = struct.unpack("!HHIH", data[offset:offset + 10])
            offset += 10
            end = offset + length
            if end > len(data):
                return []
            value: Any = None
            if cls & 0x7FFF == 1:
                if kind == 1 and length == 4:
                    value = str(ipaddress.IPv4Address(data[offset:end]))
                elif kind == 12:
                    value, consumed = _dns_name(data, offset)
                    if consumed != end:
                        return []
                elif kind == 33 and length >= 7:
                    _, _, port = struct.unpack("!HHH", data[offset:offset + 6])
                    target, consumed = _dns_name(data, offset + 6)
                    if consumed != end:
                        return []
                    value = {"port": port, "target": target}
                elif kind == 16:
                    value = {}
                    position = offset
                    count = 0
                    while position < end:
                        part_length = data[position]
                        position += 1
                        if position + part_length > end:
                            return []
                        part = data[position:position + part_length]
                        position += part_length
                        count += 1
                        if count <= 64 and b"=" in part:
                            key, text = part.split(b"=", 1)
                            key = key.decode("ascii", errors="ignore").lower()
                            if key in _TXT_KEYS and key not in value:
                                value[key] = clean_text(text.decode("utf-8", errors="replace"))
            if value is not None:
                records.append({"name": name, "type": kind, "ttl": ttl, "value": value})
            offset = end
        return records
    except (ValueError, struct.error, IndexError):
        return []


def _valid_ip(value: Any, network: ipaddress.IPv4Network) -> bool:
    try:
        address = ipaddress.IPv4Address(value)
        return (address in network and not (address.is_loopback or address.is_multicast or address.is_unspecified)
                and (network.prefixlen >= 31 or address not in (network.network_address, network.broadcast_address)))
    except (TypeError, ValueError):
        return False


def _observation(ip: str) -> dict:
    return {"ip": ip, "status": "observed", "hostname": "", "advertised_name": "",
            "services": [], "evidence": []}


def _add_evidence(device: dict, source: str, detail: str, timestamp: str) -> None:
    item = {"source": source, "detail": clean_text(detail, 900),
            "confidence": "observed", "timestamp": timestamp}
    if len(device["evidence"]) < 32 and item not in device["evidence"]:
        device["evidence"].append(item)


class MdnsRecords:
    """Small per-scan record cache; preserves DNS label boundaries internally."""

    def __init__(self, network: ipaddress.IPv4Network) -> None:
        self.network = network
        self.records: dict[tuple, dict] = {}
        self.truncated = False

    def feed(self, data: bytes, sender: str) -> list[tuple[tuple[str, ...], int]]:
        questions = []
        for record in parse_dns_response(data):
            name, kind, value = record["name"], record["type"], record["value"]
            # Only link-local DNS names / reverse IPv4 names are relevant here.
            if not name or name[-1].lower() not in {"local", "arpa"}:
                continue
            discriminant = value if kind in (1, 12) else ""
            key = (_key(name), kind, _key(discriminant) if isinstance(discriminant, tuple) else discriminant)
            if record["ttl"] == 0:
                self.records.pop(key, None)
                continue
            if key not in self.records and len(self.records) >= _MAX_RECORDS:
                self.truncated = True
                continue
            record.update(sender=sender, timestamp=_stamp())
            self.records[key] = record
            if kind == 12 and isinstance(value, tuple) and value and value[-1].lower() == "local":
                if len(value) == 3 and value[0].startswith("_") and value[1] in ("_tcp", "_udp"):
                    questions.append((value, 12))
                elif len(value) >= 4 and value[-3].startswith("_") and value[-2] in ("_tcp", "_udp"):
                    questions.extend(((value, 33), (value, 16)))
            elif kind == 33 and value["target"] and value["target"][-1].lower() == "local":
                questions.append((value["target"], 1))
        return questions

    def observations(self) -> list[dict]:
        addresses: dict[tuple, list[tuple[str, dict]]] = {}
        text_records = {}
        devices: dict[str, dict] = {}
        for record in self.records.values():
            name, kind, value = record["name"], record["type"], record["value"]
            if kind == 1 and _valid_ip(value, self.network):
                addresses.setdefault(_key(name), []).append((value, record))
                if value not in devices and len(devices) >= _MAX_DEVICES:
                    self.truncated = True
                    continue
                device = devices.setdefault(value, _observation(value))
                if not device["hostname"]:
                    device["hostname"] = _display(name).rstrip(".")
                _add_evidence(device, "mdns", f"mDNS 通告 {_display(name)} → {value}；发布者 {record['sender']}，可能由代理发布。", record["timestamp"])
            elif kind == 16:
                text_records[_key(name)] = value
            elif kind == 12 and len(name) == 6 and _key(name[-2:]) == ("in-addr", "arpa"):
                ip = ".".join(reversed(name[:4]))
                if _valid_ip(ip, self.network) and (ip in devices or len(devices) < _MAX_DEVICES):
                    device = devices.setdefault(ip, _observation(ip))
                    device["hostname"] = device["hostname"] or _display(value).rstrip(".")
                    _add_evidence(device, "mdns", f"mDNS 反向名称通告 {ip} → {_display(value)}；发布者 {record['sender']}。", record["timestamp"])
        for record in self.records.values():
            name, kind, value = record["name"], record["type"], record["value"]
            if kind != 33 or len(name) < 4 or name[-2].lower() not in ("_tcp", "_udp"):
                continue
            properties = text_records.get(_key(name), {})
            service_type = _display(name[-3:]).lower()
            instance = clean_text(".".join(name[:-3]), 160)
            for ip, _ in addresses.get(_key(value["target"]), []):
                if ip not in devices:
                    continue
                device = devices[ip]
                if len(device["services"]) >= 16:
                    self.truncated = True
                    break
                service = {"source": "mdns", "service_type": service_type, "name": instance,
                           "target": _display(value["target"]), "port": value["port"],
                           "properties": copy.deepcopy(properties)}
                if service not in device["services"]:
                    device["services"].append(service)
                device["advertised_name"] = device["advertised_name"] or properties.get("fn") or instance
                detail = f"DNS-SD {service_type}：{instance} → {_display(value['target'])}:{value['port']}；发布者 {record['sender']}"
                if properties:
                    detail += "；" + ", ".join(f"{key}={val}" for key, val in properties.items())
                _add_evidence(device, "mdns-dns-sd", detail, record["timestamp"])
        return list(devices.values())


def parse_ssdp_response(data: bytes) -> dict | None:
    if not 16 <= len(data) <= 8192:
        return None
    lines = data.decode("utf-8", errors="replace").split("\r\n")
    if not re.fullmatch(r"HTTP/1\.[01] 200(?: .*)?", lines[0], re.IGNORECASE):
        return None
    headers = {}
    for line in lines[1:65]:
        if not line:
            break
        if ":" in line:
            key, value = line.split(":", 1)
            key = key.strip().lower()
            if key in {"st", "server", "usn", "location", "cache-control"}:
                headers.setdefault(key, clean_text(value, 1024 if key == "location" else 240))
    if not headers.get("st") or not headers.get("usn"):
        return None
    if re.search(r"max-age\s*=\s*0(?:\D|$)", headers.get("cache-control", "")):
        return None
    return headers


def _description_target(location: str, sender: str) -> tuple[int, str] | None:
    """Reject DNS resolution, redirects, credentials and cross-host locations."""
    if not location or len(location) > 1024 or any(ord(char) < 33 for char in location):
        return None
    try:
        parsed = urlsplit(location)
        if (parsed.scheme.lower() != "http" or parsed.username is not None or parsed.password is not None
                or parsed.fragment or str(ipaddress.IPv4Address(parsed.hostname)) != sender):
            return None
        port = parsed.port or 80
        if not 1 <= port <= 65535:
            return None
        target = parsed.path or "/"
        if parsed.query:
            target += "?" + parsed.query
        target.encode("ascii")
        return port, target
    except (ValueError, TypeError, UnicodeError):
        return None


def parse_upnp_description(data: bytes) -> dict:
    """Read the root device's advertised fields; reject DTD/entity expansion."""
    if not data or len(data) > _MAX_DESCRIPTION_BYTES:
        return {}
    try:
        text = data.decode("utf-8-sig")
        if "\x00" in text or "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
            return {}
        root = ET.fromstring(text)
        device = next((child for child in root if child.tag.rsplit("}", 1)[-1] == "device"), None)
        if device is None:
            return {}
        wanted = {"friendlyName": "friendly_name", "manufacturer": "manufacturer",
                  "modelName": "model_name", "modelNumber": "model_number", "deviceType": "device_type"}
        return {wanted[child.tag.rsplit("}", 1)[-1]]: clean_text(child.text or "")
                for child in list(device)[:64] if child.tag.rsplit("}", 1)[-1] in wanted}
    except (ET.ParseError, ValueError, UnicodeError):
        return {}


def _fetch_description(location: str, sender: str, source: str, deadline: float,
                       stop_event: threading.Event) -> dict:
    target = _description_target(location, sender)
    if target is None or stop_event.is_set() or time.monotonic() >= deadline:
        return {}
    port, path = target
    wire = bytearray()
    header_end = -1
    expected = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
            connection.bind((source, 0))
            def remaining() -> float:
                if stop_event.is_set():
                    raise TimeoutError("cancelled")
                value = min(0.45, deadline - time.monotonic())
                if value <= 0:
                    raise TimeoutError("description deadline")
                return value
            connection.settimeout(remaining())
            connection.connect((sender, port))
            connection.settimeout(remaining())
            request = f"GET {path} HTTP/1.0\r\nHost: {sender}:{port}\r\nAccept: text/xml, application/xml\r\nConnection: close\r\n\r\n"
            connection.sendall(request.encode("ascii"))
            while len(wire) <= _MAX_DESCRIPTION_BYTES + 8192:
                connection.settimeout(remaining())
                chunk = connection.recv(min(4096, _MAX_DESCRIPTION_BYTES + 8193 - len(wire)))
                if not chunk:
                    break
                wire.extend(chunk)
                if header_end < 0:
                    header_end = wire.find(b"\r\n\r\n")
                    if header_end < 0:
                        if len(wire) > 8192:
                            return {}
                        continue
                    if header_end > 8192:
                        return {}
                    header = bytes(wire[:header_end]).decode("iso-8859-1")
                    if not re.match(r"HTTP/1\.[01] 200(?: |\r\n)", header):
                        return {}
                    # HTTP/1.0 is deliberate: avoid gzip/chunked decompression and
                    # never follow a redirect to another machine or to the web.
                    fields = dict((line.split(":", 1)[0].strip().lower(), line.split(":", 1)[1].strip())
                                  for line in header.split("\r\n")[1:] if ":" in line)
                    if fields.get("transfer-encoding", "identity").lower() != "identity" or fields.get("content-encoding", "identity").lower() != "identity":
                        return {}
                    if "content-length" in fields:
                        expected = int(fields["content-length"])
                        if not 0 < expected <= _MAX_DESCRIPTION_BYTES:
                            return {}
                if expected is not None and len(wire) - header_end - 4 >= expected:
                    break
        if header_end < 0:
            return {}
        body = bytes(wire[header_end + 4:])
        if expected is not None:
            if len(body) < expected:
                return {}
            body = body[:expected]
        return parse_upnp_description(body)
    except (OSError, ValueError, UnicodeError):
        return {}


def discover_identities(interface: dict, scope: dict, *, seconds: float = 2.0,
                        stop_event: threading.Event | None = None,
                        known_addresses: list[str] | None = None,
                        update: Callable[[dict], None] | None = None) -> dict:
    """Collect local advertised identities with fixed traffic/time/memory bounds.

    UDP collection lasts at most ``seconds`` (default 2); optional descriptions
    share a further 1.5-second budget and are capped at four unique local URLs.
    A complete result or a cancelled partial result is always returned.  Socket
    failures are warnings and do not invalidate ordinary host discovery.
    """
    if isinstance(seconds, bool) or not math.isfinite(seconds) or not 0.1 <= seconds <= 5:
        raise ValueError("服务发现时限必须在 0.1 到 5 秒之间。")
    source = str(ipaddress.IPv4Address(interface["ipv4"]))
    original = ipaddress.IPv4Network(f"{source}/{int(interface['prefixlen'])}", strict=False)
    network = ipaddress.IPv4Network(scope["cidr"], strict=True)
    if not _valid_ip(source, original) or not network.subnet_of(original):
        raise ValueError("服务发现范围必须位于所选网卡的直连网段。")
    stop_event = stop_event or threading.Event()
    result = {"devices": [], "warnings": [], "cancelled": stop_event.is_set(),
              "truncated": False, "packet_count": 0, "query_count": 0}
    if stop_event.is_set():
        return result
    mdns = MdnsRecords(network)
    ssdp: dict[tuple[str, str], dict] = {}
    sockets = {}
    asked: set[tuple] = set()
    deadline = time.monotonic() + seconds
    last_update = 0.0

    def observations() -> list[dict]:
        devices = {item["ip"]: item for item in mdns.observations()}
        for (ip, _), record in ssdp.items():
            if ip not in devices and len(devices) >= _MAX_DEVICES:
                result["truncated"] = True
                continue
            device = devices.setdefault(ip, _observation(ip))
            properties = record.get("description", {})
            role = record["st"]
            service = {"source": "ssdp", "service_type": role,
                       "name": properties.get("friendly_name", ""),
                       "properties": {**properties, "server": record.get("server", "")}}
            if service not in device["services"] and len(device["services"]) < 16:
                device["services"].append(service)
            if properties.get("friendly_name"):
                device["advertised_name"] = properties["friendly_name"]
            detail = f"SSDP 自报角色 {record['st']}；SERVER={record.get('server', '')}；USN={record['usn']}"
            if properties:
                detail += "；" + ", ".join(f"{key}={value}" for key, value in properties.items())
            _add_evidence(device, "ssdp", detail, record["timestamp"])
        return list(devices.values())

    def send_question(name: str | tuple[str, ...], kind: int) -> None:
        sock = next((s for s, protocol in sockets.items() if protocol == "mdns"), None)
        key = (_key(_labels(name)), kind)
        if sock is None or key in asked or len(asked) >= _MAX_QUERIES or stop_event.is_set():
            return
        asked.add(key)
        try:
            sock.sendto(dns_question(name, kind), _MDNS)
            result["query_count"] += 1
        except OSError as exc:
            warning = f"MDNS 服务发现不可用：{clean_text(exc)}"
            if warning not in result["warnings"] and len(result["warnings"]) < 8:
                result["warnings"].append(warning)
        except ValueError:
            pass

    try:
        for protocol in ("mdns", "ssdp"):
            sock = None
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.bind((source, 0))
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(source))
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255 if protocol == "mdns" else 1)
                sock.setblocking(False)
                sockets[sock] = protocol
            except OSError as exc:
                if sock is not None:
                    sock.close()
                result["warnings"].append(f"{protocol.upper()} 服务发现不可用：{clean_text(exc)}")
        for name in _SERVICE_TYPES:
            send_question(name, 12)
        # Reverse queries use only already known in-scope addresses.  They do
        # not contact a configured/public DNS resolver or enumerate a subnet.
        reverse_count = 0
        for address in dict.fromkeys((known_addresses or [])[:256]):
            if _valid_ip(address, network):
                send_question(ipaddress.IPv4Address(address).reverse_pointer, 12)
                reverse_count += 1
                if reverse_count >= 32:
                    break
        for sock, protocol in sockets.items():
            if protocol == "ssdp":
                try:
                    sock.sendto(b'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: ssdp:all\r\n\r\n', _SSDP)
                    result["query_count"] += 1
                except OSError as exc:
                    result["warnings"].append(f"SSDP 服务发现不可用：{clean_text(exc)}")
        while sockets and not stop_event.is_set() and result["packet_count"] < _MAX_PACKETS:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            readable, _, _ = select.select(list(sockets), [], [], min(0.1, remaining))
            for sock in readable:
                try:
                    data, address = sock.recvfrom(16385)
                except BlockingIOError:
                    continue
                result["packet_count"] += 1
                sender = address[0]
                if not _valid_ip(sender, original):
                    continue
                if sockets[sock] == "mdns" and address[1] == 5353:
                    for name, kind in mdns.feed(data, sender):
                        send_question(name, kind)
                elif sockets[sock] == "ssdp" and _valid_ip(sender, network):
                    record = parse_ssdp_response(data)
                    if record and len(ssdp) < 512:
                        ssdp[(sender, record["usn"])] = {**record, "timestamp": _stamp()}
            if update and time.monotonic() - last_update >= 0.75:
                last_update = time.monotonic()
                partial = {**result, "devices": observations()}
                try:
                    update(partial)
                except Exception:
                    pass
    except OSError as exc:
        result["warnings"].append(f"服务发现未完成：{clean_text(exc)}")
    finally:
        for sock in sockets:
            sock.close()
    # All descriptions together share one deadline, including connect/read.
    description_deadline = time.monotonic() + 1.5
    fetched = {}
    for (sender, _), record in ssdp.items():
        if stop_event.is_set() or time.monotonic() >= description_deadline:
            break
        location = record.get("location", "")
        key = (sender, location)
        if _description_target(location, sender) is None:
            continue
        if key not in fetched and len(fetched) < 4:
            fetched[key] = _fetch_description(location, sender, source, description_deadline, stop_event)
        if fetched.get(key):
            record["description"] = fetched[key]
    result.update(devices=observations(), cancelled=stop_event.is_set(),
                  truncated=result["truncated"] or mdns.truncated or result["packet_count"] >= _MAX_PACKETS)
    if result["truncated"]:
        result["warnings"].append("服务发现达到记录或报文上限；设备识别信息可能不完整。")
    return result
