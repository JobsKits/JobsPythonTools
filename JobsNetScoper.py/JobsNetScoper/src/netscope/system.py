"""Local IPv4 configuration and bounded host discovery using the standard library.

Reading configuration never sends a probe.  Neighbor records are cache evidence,
not proof that a host is online.  Every active probe uses the selected source IP.
"""

from __future__ import annotations

import base64
import concurrent.futures
import ctypes
from datetime import datetime, timezone
import errno
import ipaddress
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import struct
import subprocess
import threading
from typing import Any, Callable


_WINDOWS_STATES = {
    0: "Unreachable", 1: "Incomplete", 2: "Probe", 3: "Delay",
    4: "Stale", 5: "Reachable", 6: "Permanent",
}
_DEAD_STATES = {"incomplete", "failed", "unreachable", "none"}
OS_VERSION_LIMIT = 120
_PS_HEADER = """
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
"""
_PS_NEIGHBORS = """
@(Get-NetNeighbor -AddressFamily IPv4 -ErrorAction Stop | Select-Object IPAddress,
  LinkLayerAddress,InterfaceAlias,InterfaceIndex,@{n='State';e={[int]$_.State}})
"""
_PS_SNAPSHOT = """
$warnings = @()
$adapters = @()
try { $adapters = @(Get-NetAdapter -IncludeHidden -ErrorAction Stop |
  Select-Object InterfaceIndex,MacAddress) } catch {
  $warnings += 'Cannot read adapter MAC addresses.'
}
$ips = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
  Select-Object InterfaceAlias,InterfaceIndex,IPAddress,PrefixLength,
    @{n='AddressState';e={[int]$_.AddressState}})
$ipifs = @(Get-NetIPInterface -AddressFamily IPv4 -ErrorAction Stop |
  Select-Object InterfaceIndex,InterfaceMetric,
    @{n='Connected';e={$_.ConnectionState -eq 'Connected'}})
$routes = @(Get-NetRoute -AddressFamily IPv4 -PolicyStore ActiveStore -ErrorAction Stop |
  Select-Object DestinationPrefix,NextHop,InterfaceAlias,InterfaceIndex,RouteMetric)
$neighbors = @()
try { $neighbors = """ + _PS_NEIGHBORS + """ } catch {
  $warnings += 'Cannot read IPv4 neighbor cache.'
}
@{ips=$ips;ipifs=$ipifs;adapters=$adapters;routes=$routes;
  neighbors=$neighbors;warnings=$warnings} | ConvertTo-Json -Depth 5 -Compress
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _as_list(value: Any) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _ipv4(value: Any, *, allow_zero: bool = False) -> str | None:
    try:
        address = ipaddress.IPv4Address(str(value))
        if address.is_multicast or address.is_loopback or int(address) == 0xFFFFFFFF:
            return None
        if address.is_unspecified and not allow_zero:
            return None
        return str(address)
    except (ipaddress.AddressValueError, TypeError):
        return None


def normalize_mac(value: Any) -> str | None:
    """Return a unicast MAC, allowing Darwin's unpadded octets."""
    if not isinstance(value, str):
        return None
    value = value.strip().lower().replace("-", ":")
    if re.fullmatch(r"[0-9a-f]{4}(\.[0-9a-f]{4}){2}", value):
        value = value.replace(".", "")
        value = ":".join(value[index:index + 2] for index in range(0, 12, 2))
    if not re.fullmatch(r"[0-9a-f]{1,2}(:[0-9a-f]{1,2}){5}", value):
        return None
    octets = bytes(int(part, 16) for part in value.split(":"))
    if not any(octets) or octets[0] & 1:
        return None
    return ":".join(f"{octet:02x}" for octet in octets)


def macos_interface_mac(value: Any) -> str | None:
    """Treat Apple's redacted interface address as missing instead of observed."""
    mac = normalize_mac(value)
    return None if mac == "02:00:00:00:00:00" else mac


def _run_command(args: list[str], timeout: float = 8.0) -> subprocess.CompletedProcess:
    """Run one local command without a shell; bound lifetime and normalize locale."""
    environment = os.environ.copy()
    environment.update({"LC_ALL": "C", "LANG": "C"})
    kwargs: dict[str, Any] = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    result = subprocess.run(
        args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        timeout=timeout, env=environment, **kwargs,
    )
    result.stdout = result.stdout.decode("utf-8-sig", errors="replace")
    result.stderr = result.stderr.decode("utf-8-sig", errors="replace")
    return result


def _powershell(script: str) -> Any:
    executable = shutil.which("powershell.exe") or shutil.which("pwsh.exe")
    if not executable:
        raise OSError("没有找到 PowerShell，无法读取 Windows 网络配置")
    encoded = base64.b64encode((_PS_HEADER + script).encode("utf-16le")).decode("ascii")
    result = _run_command(
        [executable, "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        timeout=20.0,
    )
    if result.returncode:
        raise OSError(f"PowerShell 网络查询失败：{result.stderr.strip()[:300]}")
    if not result.stdout.strip():
        return None
    return json.loads(result.stdout)


def _neighbor(ip: Any, mac: Any, interface: Any, state: Any, source: str,
              index: Any = None) -> dict | None:
    ip = _ipv4(ip)
    mac = normalize_mac(mac)
    if isinstance(state, int) or (isinstance(state, str) and state.isdigit()):
        state = _WINDOWS_STATES.get(int(state), "Unknown")
    if isinstance(state, list):
        state = ",".join(str(item) for item in state)
    state = str(state or "Unknown")
    if not ip or not mac or any(part.lower() in _DEAD_STATES for part in state.split(",")):
        return None
    record = {"ip": ip, "mac": mac, "interface": str(interface or ""),
              "state": state, "source": source}
    if index is not None:
        record["index"] = _int(index)
    return record


def _windows_neighbors(data: Any) -> list[dict]:
    result = []
    for item in _as_list(data):
        if not isinstance(item, dict):
            continue
        record = _neighbor(
            item.get("IPAddress"), item.get("LinkLayerAddress"),
            item.get("InterfaceAlias"), item.get("State"), "Get-NetNeighbor",
            item.get("InterfaceIndex"),
        )
        if record:
            result.append(record)
    return result


def _attach_gateways(interfaces: list[dict], routes: list[dict]) -> None:
    for interface in interfaces:
        defaults = [route for route in routes
                    if route.get("destination") == "0.0.0.0/0"
                    and route.get("gateway")
                    and route.get("interface") == interface["name"]]
        defaults.sort(key=lambda route: _int(route.get("metric")))
        interface["gateway"] = defaults[0]["gateway"] if defaults else None


def _parse_windows_snapshot(data: dict) -> dict:
    adapters = {_int(item.get("InterfaceIndex")): item
                for item in _as_list(data.get("adapters")) if isinstance(item, dict)}
    ipifs = {_int(item.get("InterfaceIndex")): item
             for item in _as_list(data.get("ipifs")) if isinstance(item, dict)}
    interfaces = []
    for item in _as_list(data.get("ips")):
        if not isinstance(item, dict):
            continue
        ip = _ipv4(item.get("IPAddress"))
        prefix = _int(item.get("PrefixLength"), -1)
        if not ip or not 0 <= prefix <= 32:
            continue
        if item.get("AddressState") is not None and _int(item["AddressState"], 4) not in (3, 4):
            continue
        index = _int(item.get("InterfaceIndex"))
        ipif = ipifs.get(index, {})
        interfaces.append({
            "name": str(item.get("InterfaceAlias", index)), "ipv4": ip,
            "prefixlen": prefix, "mac": normalize_mac(adapters.get(index, {}).get("MacAddress")),
            "gateway": None, "index": index, "is_up": bool(ipif.get("Connected", True)),
            "metric": _int(ipif.get("InterfaceMetric"), 9999),
        })
    routes = []
    for item in _as_list(data.get("routes")):
        if not isinstance(item, dict):
            continue
        try:
            destination = str(ipaddress.IPv4Network(item.get("DestinationPrefix"), strict=False))
        except (ValueError, TypeError):
            continue
        index = _int(item.get("InterfaceIndex"))
        routes.append({"destination": destination, "gateway": _ipv4(item.get("NextHop")),
                       "interface": str(item.get("InterfaceAlias", index)), "index": index,
                       "metric": _int(item.get("RouteMetric"))
                       + _int(ipifs.get(index, {}).get("InterfaceMetric")),
                       "table": "ActiveStore"})
    _attach_gateways(interfaces, routes)
    return {"interfaces": interfaces, "routes": routes,
            "neighbors": _windows_neighbors(data.get("neighbors")),
            "warnings": [str(item) for item in _as_list(data.get("warnings"))]}


def _linux_interfaces(data: Any) -> list[dict]:
    interfaces = []
    for item in _as_list(data):
        if not isinstance(item, dict):
            continue
        for address in _as_list(item.get("addr_info")):
            if not isinstance(address, dict) or address.get("family") != "inet":
                continue
            ip = _ipv4(address.get("local"))
            prefix = _int(address.get("prefixlen"), -1)
            if not ip or not 0 <= prefix <= 32:
                continue
            interfaces.append({"name": str(item.get("ifname", "")), "ipv4": ip,
                               "prefixlen": prefix, "mac": normalize_mac(item.get("address")),
                               "gateway": None, "index": item.get("ifindex"),
                               "is_up": "UP" in item.get("flags", []), "metric": 0})
    return interfaces


def _linux_routes(data: Any) -> list[dict]:
    routes = []
    for item in _as_list(data):
        if not isinstance(item, dict) or item.get("type", "unicast") != "unicast":
            continue
        destination = item.get("dst", "default")
        try:
            destination = str(ipaddress.IPv4Network(
                "0.0.0.0/0" if destination == "default" else destination, strict=False))
        except (ValueError, TypeError):
            continue
        routes.append({"destination": destination, "gateway": _ipv4(item.get("gateway")),
                       "interface": str(item.get("dev", "")),
                       "metric": _int(item.get("metric")), "table": item.get("table", "main")})
    return routes


def _linux_neighbors(data: Any) -> list[dict]:
    neighbors = []
    for item in _as_list(data):
        if not isinstance(item, dict):
            continue
        record = _neighbor(item.get("dst"), item.get("lladdr"), item.get("dev"),
                           item.get("state"), "ip-neigh")
        if record:
            neighbors.append(record)
    return neighbors


def _proc_routes(text: str) -> list[dict]:
    routes = []
    for line in text.splitlines()[1:]:
        fields = line.split()
        if len(fields) < 8:
            continue
        try:
            if not int(fields[3], 16) & 1:
                continue
            destination = socket.inet_ntoa(struct.pack("<I", int(fields[1], 16)))
            gateway = socket.inet_ntoa(struct.pack("<I", int(fields[2], 16)))
            mask = socket.inet_ntoa(struct.pack("<I", int(fields[7], 16)))
            network = str(ipaddress.IPv4Network(f"{destination}/{mask}", strict=False))
        except (ValueError, OSError, struct.error):
            continue
        routes.append({"destination": network, "gateway": _ipv4(gateway),
                       "interface": fields[0], "metric": _int(fields[6]), "table": "main"})
    return routes


def _proc_neighbors(text: str) -> list[dict]:
    neighbors = []
    for line in text.splitlines()[1:]:
        fields = line.split()
        if len(fields) < 6:
            continue
        try:
            flags = int(fields[2], 16)
        except ValueError:
            continue
        if not flags & 2:  # ATF_COM: a complete ARP entry, still not a live response.
            continue
        state = "Permanent" if flags & 4 else "Cached"
        record = _neighbor(fields[0], fields[3], fields[5], state, "/proc/net/arp")
        if record:
            neighbors.append(record)
    return neighbors


def _linux_ioctl_interfaces() -> list[dict]:
    import fcntl

    interfaces = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as handle:
        for index, name in socket.if_nameindex():
            request = struct.pack("256s", name.encode()[:15])
            try:
                ip = socket.inet_ntoa(fcntl.ioctl(handle.fileno(), 0x8915, request)[20:24])
                mask = socket.inet_ntoa(fcntl.ioctl(handle.fileno(), 0x891B, request)[20:24])
                flags = struct.unpack_from("H", fcntl.ioctl(handle.fileno(), 0x8913, request), 16)[0]
                prefix = ipaddress.IPv4Network(f"{ip}/{mask}", strict=False).prefixlen
            except (OSError, ValueError):
                continue
            if not _ipv4(ip):
                continue
            mac = None
            try:
                mac = normalize_mac((Path("/sys/class/net") / name / "address").read_text().strip())
            except OSError:
                pass
            interfaces.append({"name": name, "ipv4": ip, "prefixlen": prefix, "mac": mac,
                               "gateway": None, "index": index, "is_up": bool(flags & 1), "metric": 0})
    return interfaces


def _inspect_linux() -> dict:
    result: dict[str, Any] = {"interfaces": [], "routes": [], "neighbors": [], "warnings": []}
    ip_executable = shutil.which("ip")
    for key, arguments, parser in (
        ("interfaces", ["-j", "-4", "addr", "show"], _linux_interfaces),
        ("routes", ["-j", "-4", "route", "show", "table", "all"], _linux_routes),
        ("neighbors", ["-j", "-4", "neigh", "show"], _linux_neighbors),
    ):
        try:
            if not ip_executable:
                raise FileNotFoundError("ip")
            output = _run_command([ip_executable, *arguments])
            if output.returncode:
                raise OSError(output.stderr.strip()[:200])
            result[key] = parser(json.loads(output.stdout))
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            try:
                if key == "interfaces":
                    result[key] = _linux_ioctl_interfaces()
                    result["warnings"].append("ip 命令不可用，已读取内核接口；此方式可能遗漏同一网卡的次要 IPv4 地址。")
                elif key == "routes":
                    result[key] = _proc_routes(Path("/proc/net/route").read_text())
                    result["warnings"].append("已从 /proc/net/route 读取主路由表；策略路由/VPN 其他路由表可能未包含。")
                else:
                    result[key] = _proc_neighbors(Path("/proc/net/arp").read_text())
            except (OSError, ValueError) as fallback_error:
                result["warnings"].append(f"无法读取 {key}：{exc}；{fallback_error}")
    _attach_gateways(result["interfaces"], result["routes"])
    return result


def _mac_interfaces(text: str) -> list[dict]:
    interfaces = []
    for match in re.finditer(r"(?m)^([^\s:]+):\s+flags=([^\n]+)([\s\S]*?)(?=^\S|\Z)", text):
        name, flags, body = match.groups()
        mac_match = re.search(r"\bether\s+([0-9a-fA-F:]+)", body)
        is_up = bool(re.search(r"\bUP\b", flags)) and "status: inactive" not in body
        try:
            index = socket.if_nametoindex(name)
        except OSError:
            index = None
        for address in re.finditer(r"\binet\s+(\d+(?:\.\d+){3})\b[^\n]*?\bnetmask\s+(\S+)", body):
            ip, mask = address.groups()
            if not _ipv4(ip):
                continue
            try:
                if mask.startswith("0x"):
                    mask = str(ipaddress.IPv4Address(int(mask, 16)))
                prefix = ipaddress.IPv4Network(f"{ip}/{mask}", strict=False).prefixlen
            except ValueError:
                continue
            interfaces.append({"name": name, "ipv4": ip, "prefixlen": prefix,
                               "mac": macos_interface_mac(mac_match.group(1)) if mac_match else None,
                               "gateway": None, "index": index, "is_up": is_up, "metric": 0})
    return interfaces


def _mac_destination(destination: str, flags: str) -> str | None:
    if destination == "default":
        return "0.0.0.0/0"
    try:
        if "/" in destination:
            address, prefix = destination.split("/", 1)
            parts = address.split(".")
            address = ".".join(parts + ["0"] * (4 - len(parts)))
            return str(ipaddress.IPv4Network(f"{address}/{prefix}", strict=False))
        parts = destination.split(".")
        prefix = 32 if "H" in flags else 8 * len(parts)
        address = ".".join(parts + ["0"] * (4 - len(parts)))
        return str(ipaddress.IPv4Network(f"{address}/{prefix}", strict=False))
    except (ValueError, TypeError):
        return None


def _mac_routes(text: str) -> list[dict]:
    routes = []
    interface_column = None
    for line in text.splitlines():
        fields = line.split()
        if "Destination" in fields and "Netif" in fields:
            interface_column = fields.index("Netif")
            continue
        if interface_column is None or len(fields) <= interface_column or len(fields) < 3:
            continue
        destination = _mac_destination(fields[0], fields[2])
        if destination is not None:
            routes.append({"destination": destination, "gateway": _ipv4(fields[1]),
                           "interface": fields[interface_column], "metric": 0, "table": "inet"})
    return routes


def _mac_neighbors(text: str) -> list[dict]:
    neighbors = []
    for line in text.splitlines():
        match = re.search(r"\(([^)]+)\)\s+at\s+(\S+)\s+on\s+(\S+)", line)
        if not match:
            continue
        ip, mac, interface = match.groups()
        record = _neighbor(ip, mac, interface,
                           "Permanent" if "permanent" in line.lower() else "Cached", "arp -an")
        if record:
            neighbors.append(record)
    return neighbors


def _read_mac_neighbors() -> tuple[list[dict], list[str]]:
    output = _run_command(["/usr/sbin/arp", "-an"])
    if output.returncode:
        raise OSError(output.stderr.strip()[:200])
    if not output.stdout.strip():
        return [], ["macOS 未返回 ARP 邻居记录。缓存可能为空，系统也可能限制当前程序读取；请检查系统设置中的本地网络授权。"]
    return _mac_neighbors(output.stdout), []


def _inspect_mac() -> dict:
    result: dict[str, Any] = {"interfaces": [], "routes": [], "neighbors": [], "warnings": []}
    for key, arguments, parser in (
        ("interfaces", ["/sbin/ifconfig", "-a"], _mac_interfaces),
        ("routes", ["/usr/sbin/netstat", "-rn", "-f", "inet"], _mac_routes),
    ):
        try:
            output = _run_command(arguments)
            if output.returncode:
                raise OSError(output.stderr.strip()[:200])
            result[key] = parser(output.stdout)
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            result["warnings"].append(f"无法读取 {key}：{exc}")
    result["neighbors"], warnings = read_neighbors()
    result["warnings"].extend(warnings)
    if not any(route["destination"] == "0.0.0.0/0" for route in result["routes"]):
        try:
            output = _run_command(["/sbin/route", "-n", "get", "default"])
            gateway = re.search(r"(?m)^\s*gateway:\s*(\S+)", output.stdout)
            interface = re.search(r"(?m)^\s*interface:\s*(\S+)", output.stdout)
            if output.returncode == 0 and gateway and interface and _ipv4(gateway.group(1)):
                result["routes"].append({"destination": "0.0.0.0/0", "gateway": gateway.group(1),
                                         "interface": interface.group(1), "metric": 0, "table": "inet"})
        except (OSError, subprocess.TimeoutExpired):
            pass  # A disconnected / isolated LAN legitimately has no default route.
    _attach_gateways(result["interfaces"], result["routes"])
    return result


def _local_os_version(system: str) -> str:
    """Read only local platform-provided version information."""
    description = ""
    try:
        if system == "Darwin":
            version = platform.mac_ver()[0]
            if version:
                description = f"macOS {version}"
        elif system == "Windows":
            release, version, _service_pack, _machine_type = platform.win32_ver()
            if version:
                description = f"Windows {release} ({version})" if release else f"Windows {version}"
        elif system == "Linux":
            description = platform.freedesktop_os_release().get("PRETTY_NAME", "")
    except (OSError, ValueError):
        pass
    return "".join(char for char in description if char.isprintable()).strip()[:OS_VERSION_LIMIT]


def inspect_system() -> dict:
    """Read interfaces, routes and ARP cache. This does not contact any network host."""
    system = platform.system()
    if system == "Windows":
        try:
            raw = _powershell(_PS_SNAPSHOT)
            if not isinstance(raw, dict):
                raise ValueError("网络配置响应不是 JSON 对象")
            result = _parse_windows_snapshot(raw)
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            result = {"interfaces": [], "routes": [], "neighbors": [],
                      "warnings": [f"Windows 网络配置读取失败：{exc}"]}
    elif system == "Darwin":
        result = _inspect_mac()
    elif system == "Linux":
        result = _inspect_linux()
    else:
        result = {"interfaces": [], "routes": [], "neighbors": [],
                  "warnings": [f"暂不支持此系统：{system}"]}
    result["platform"] = system
    local_version = _local_os_version(system)
    if local_version:
        result["os_version"] = local_version
    result["interfaces"].sort(key=lambda interface: (
        not interface["is_up"], interface.get("gateway") is None,
        interface["metric"], interface["name"], int(ipaddress.IPv4Address(interface["ipv4"])),
    ))
    if not result["interfaces"]:
        result["warnings"].append("没有发现有效的非回环 IPv4 网卡；请检查网络连接和系统命令权限。")
    return result


def _filter_neighbors(neighbors: list[dict], interface: dict | None) -> list[dict]:
    if not interface:
        return neighbors
    result = []
    for item in neighbors:
        if item.get("interface") == interface.get("name"):
            result.append(item)
        elif interface.get("index") is not None and item.get("index") == interface["index"]:
            result.append(item)
    return result


def read_neighbors(interface: dict | None = None) -> tuple[list[dict], list[str]]:
    """Read the neighbor cache again, without deleting it or generating traffic."""
    warnings = []
    system = platform.system()
    neighbors = []
    try:
        if system == "Windows":
            neighbors = _windows_neighbors(_powershell(_PS_NEIGHBORS.rstrip() + " | ConvertTo-Json -Depth 3 -Compress"))
        elif system == "Darwin":
            neighbors, warnings = _read_mac_neighbors()
        elif system == "Linux":
            ip_executable = shutil.which("ip")
            try:
                if not ip_executable:
                    raise FileNotFoundError("ip")
                output = _run_command([ip_executable, "-j", "-4", "neigh", "show"])
                if output.returncode:
                    raise OSError(output.stderr.strip()[:200])
                neighbors = _linux_neighbors(json.loads(output.stdout))
            except (OSError, subprocess.TimeoutExpired, ValueError):
                neighbors = _proc_neighbors(Path("/proc/net/arp").read_text())
        else:
            warnings.append(f"暂不支持读取此系统的邻居缓存：{system}")
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        warnings.append(f"邻居缓存读取失败：{exc}")
    return _filter_neighbors(neighbors, interface), warnings


def _parse_ping_reply(text: str, returncode: int, destination: str) -> tuple[bool, float | None]:
    """A TTL-bearing reply from the actual target is required, not exit code alone."""
    if returncode != 0:
        return False, None
    escaped = re.escape(destination)
    reply = re.search(rf"(?im)^[^\n]*?(?<![\d.]){escaped}(?![\d.])[^\n]*?\bttl\s*[=:]\s*\d+[^\n]*$", text)
    if not reply:
        return False, None
    latency = re.search(r"(?i)(?:time|时间|時間)\s*([=<])\s*([\d.]+)\s*(?:ms|毫秒)", reply.group(0))
    # '< 1 ms' is an upper bound.  Do not invent a point estimate of 0 or 0.5 ms.
    if not latency or latency.group(1) != "=":
        return True, None
    try:
        return True, float(latency.group(2))
    except ValueError:
        return True, None


def _ping_command(destination: str, source: str, system: str, timeout: float) -> list[str]:
    executable = shutil.which("ping") or ("/sbin/ping" if system == "Darwin" else "ping")
    if system == "Darwin":
        return [executable, "-n", "-c", "1", "-S", source,
                "-W", str(max(1, math.ceil(timeout * 1000))), destination]
    if system == "Linux":
        return [executable, "-n", "-c", "1", "-I", source,
                "-W", str(max(1, math.ceil(timeout))), destination]
    raise OSError(f"没有为 {system} 配置源地址绑定的 ping")


def _windows_icmp(destination: str, source: str, timeout: float) -> tuple[bool, float | None]:
    """Use the Windows IPv4 source-address API, avoiding ping.exe /S ambiguities.

    ICMP_ECHO_REPLY and ICMP_ECHO_REPLY32 share their initial three uint32 fields.
    Only that fixed header is read; pointer-sized structures never cross Python.
    """
    dll = ctypes.WinDLL("iphlpapi.dll", use_last_error=True)
    dll.IcmpCreateFile.argtypes = []
    dll.IcmpCreateFile.restype = ctypes.c_void_p
    dll.IcmpCloseHandle.argtypes = [ctypes.c_void_p]
    dll.IcmpCloseHandle.restype = ctypes.c_bool
    dll.IcmpSendEcho2Ex.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint16,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
    ]
    dll.IcmpSendEcho2Ex.restype = ctypes.c_uint32
    handle = dll.IcmpCreateFile()
    if handle in (None, ctypes.c_void_p(-1).value):
        raise OSError("Windows ICMP 接口不可用，请检查系统权限")
    payload = ctypes.create_string_buffer(b"JobsNetScoper discovery")
    response = ctypes.create_string_buffer(512)
    try:
        count = dll.IcmpSendEcho2Ex(
            handle, None, None, None,
            struct.unpack("=I", socket.inet_aton(source))[0],
            struct.unpack("=I", socket.inet_aton(destination))[0],
            payload, len(payload.value), None, response, len(response),
            max(1, math.ceil(timeout * 1000)),
        )
        if count == 0:
            error = ctypes.get_last_error()
            if error in (5, 50, 87, 11050):
                raise OSError(f"Windows ICMP 请求失败（系统代码 {error}）")
            return False, None
        status, rtt = struct.unpack_from("=II", response.raw, 4)
        if status != 0 or socket.inet_ntoa(response.raw[:4]) != destination:
            return False, None
        return True, float(rtt)
    finally:
        dll.IcmpCloseHandle(handle)


def _probe_one(destination: str, interface: dict, timeout: float, ports: list[int],
               stop_event: threading.Event) -> tuple[dict | None, list[str], bool]:
    if stop_event.is_set():
        return None, [], False
    warnings: list[str] = []
    evidence = []
    rtt = None
    timestamp = _now()
    system = platform.system()
    try:
        if system == "Windows":
            alive, rtt = _windows_icmp(destination, interface["ipv4"], timeout)
        else:
            command = _ping_command(destination, interface["ipv4"], system, timeout)
            output = _run_command(command, timeout=timeout + 0.75)
            alive, rtt = _parse_ping_reply(output.stdout, output.returncode, destination)
            if output.returncode not in (0, 1, 2):
                warnings.append(f"ICMP 工具退出异常（代码 {output.returncode}），部分设备可能漏检。")
            if output.stderr.strip() and not alive:
                # Error output is bounded. Repeated messages are deduplicated by caller.
                warnings.append(f"ICMP 诊断：{output.stderr.strip()[:200]}")
        if alive:
            evidence.append({"source": "icmp", "detail": "收到该 IPv4 地址的 ICMP Echo Reply",
                             "confidence": "observed", "timestamp": timestamp})
    except subprocess.TimeoutExpired:
        pass
    except (OSError, AttributeError) as exc:
        warnings.append(f"ICMP 探测不可用：{exc}")
    open_ports = []
    rejected_ports = []
    for port in ports:
        if stop_event.is_set():
            break
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
                connection.settimeout(timeout)
                connection.bind((interface["ipv4"], 0))
                code = connection.connect_ex((destination, port))
                if code == 0:
                    open_ports.append(port)
                elif code in (errno.ECONNREFUSED, 10061):
                    rejected_ports.append(port)
                elif code in (errno.EACCES, errno.EADDRNOTAVAIL, 10013, 10049):
                    warnings.append("TCP 探测被本机拒绝或源地址不可用，请检查网卡状态及防火墙规则。")
        except (socket.timeout, TimeoutError):
            pass
        except OSError as exc:
            if exc.errno not in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ECONNREFUSED):
                warnings.append(f"TCP 探测失败：{exc}")
    if open_ports:
        evidence.append({"source": "tcp-connect", "detail": "TCP 连接成功：" + ", ".join(map(str, open_ports)),
                         "confidence": "observed", "timestamp": timestamp})
    if rejected_ports:
        # A rejecting middlebox may send RST, so this is evidence of a response,
        # not a certified live endpoint or a physical host identity.
        evidence.append({"source": "tcp-rejected", "detail": "连接被拒绝（可能由目标或防火墙回应）："
                         + ", ".join(map(str, rejected_ports)), "confidence": "observed", "timestamp": timestamp})
    if not evidence:
        return None, warnings, True
    return {"ip": destination, "status": "responded", "rtt_ms": rtt,
            "open_ports": open_ports, "evidence": evidence}, warnings, True


def probe_hosts(addresses: list[str], interface: dict, *, timeout: float = 0.8,
                workers: int = 24, progress: Callable[[int, int], None] | None = None,
                stop_event: threading.Event | None = None, ports: list[int] | None = None,
                update: Callable[[dict], None] | None = None) -> dict:
    """Probe a bounded, validated IPv4 list. No reverse DNS, login or payload reads.

    At most ``workers`` jobs are submitted at once. Cancellation prevents new
    probes, waits for already running bounded calls, and preserves their results.
    """
    if not math.isfinite(timeout) or not 0.1 <= timeout <= 10:
        raise ValueError("timeout 必须在 0.1 到 10 秒之间")
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= 64:
        raise ValueError("workers 必须在 1 到 64 之间")
    ports = list(dict.fromkeys(ports or []))
    if len(ports) > 16 or any(isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535 for port in ports):
        raise ValueError("最多指定 16 个有效 TCP 端口")
    if len(addresses) > 4096:
        raise ValueError("单次最多探测 4096 个 IPv4 地址")
    source = _ipv4(interface.get("ipv4"))
    if not source:
        raise ValueError("所选网卡缺少有效 IPv4 地址")
    normalized = []
    for value in addresses:
        parsed = _ipv4(value)
        if not parsed:
            raise ValueError(f"无效或不可探测的 IPv4 地址：{value}")
        normalized.append(parsed)
    normalized = list(dict.fromkeys(normalized))
    stop_event = stop_event or threading.Event()
    result: dict[str, Any] = {"hosts": [], "attempted": 0, "completed": 0,
                              "warnings": [], "cancelled": stop_event.is_set()}
    iterator = iter(normalized)
    pending: dict[concurrent.futures.Future, str] = {}
    warnings: set[str] = set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers, thread_name_prefix="netscope") as executor:
        def submit_next() -> bool:
            if stop_event.is_set():
                return False
            try:
                address = next(iterator)
            except StopIteration:
                return False
            pending[executor.submit(_probe_one, address, interface, timeout, ports, stop_event)] = address
            return True

        for _ in range(min(workers, len(normalized))):
            submit_next()
        while pending:
            try:
                done, _ = concurrent.futures.wait(pending, timeout=0.1,
                                                  return_when=concurrent.futures.FIRST_COMPLETED)
            except KeyboardInterrupt:
                stop_event.set()
                continue
            for future in done:
                pending.pop(future)
                host, diagnostics, attempted = future.result()
                if attempted:
                    result["attempted"] += 1
                    result["completed"] += 1
                if host:
                    result["hosts"].append(host)
                warnings.update(diagnostics)
                # UI orchestration throttles these snapshots before building a
                # topology.  The callback must not mutate this working result.
                if update:
                    try:
                        update(result)
                    except KeyboardInterrupt:
                        stop_event.set()
                    except Exception:
                        pass
                if progress:
                    try:
                        progress(result["completed"], len(normalized))
                    except KeyboardInterrupt:
                        stop_event.set()
                submit_next()
    result["cancelled"] = stop_event.is_set()
    result["hosts"].sort(key=lambda host: int(ipaddress.IPv4Address(host["ip"])))
    result["warnings"] = sorted(warnings)
    return result
