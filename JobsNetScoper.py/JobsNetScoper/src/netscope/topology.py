"""Construct a logical, evidence-labelled topology, never imaginary cabling."""

from __future__ import annotations

import copy
import ipaddress
from datetime import datetime, timezone
from typing import Any

from . import __version__


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def evidence(source: str, detail: str, confidence: str = "observed") -> dict:
    return {"source": source, "detail": detail, "confidence": confidence,
            "timestamp": now_iso()}


def latest_time(old: str | None, new: str | None) -> str | None:
    """Merge valid observation times without turning historical evidence into now."""
    if not new:
        return old
    try:
        new_time = datetime.fromisoformat(new.replace("Z", "+00:00"))
        if new_time.tzinfo is None:
            new_time = new_time.replace(tzinfo=timezone.utc)
        if old:
            old_time = datetime.fromisoformat(old.replace("Z", "+00:00"))
            if old_time.tzinfo is None:
                old_time = old_time.replace(tzinfo=timezone.utc)
            return new if new_time > old_time else old
        return new
    except (TypeError, ValueError):
        return old


def eligible_interfaces(snapshot: dict) -> list[dict]:
    result = []
    for interface in snapshot.get("interfaces", []):
        try:
            ip = ipaddress.IPv4Address(interface["ipv4"])
            ipaddress.IPv4Network(f"{ip}/{int(interface['prefixlen'])}", strict=False)
        except (ValueError, KeyError, TypeError):
            continue
        if interface.get("is_up", True) and not (ip.is_loopback or ip.is_unspecified
                                                  or ip.is_multicast):
            result.append(interface)
    def rank(interface: dict) -> tuple:
        route_metrics = [route.get("metric") or 0 for route in snapshot.get("routes", [])
                         if route.get("interface") == interface["name"]
                         and route.get("destination") == "0.0.0.0/0" and route.get("gateway")]
        metric = min(route_metrics) if route_metrics else interface.get("metric") or 0
        address = ipaddress.IPv4Address(interface["ipv4"])
        # Initial selection follows the configured default route.  Link-local
        # adapters without a route must not displace a normal LAN interface.
        return (not bool(route_metrics), not bool(interface.get("gateway")),
                address.is_link_local, not address.is_private, metric,
                str(interface["name"]), interface["ipv4"])
    return sorted(result, key=rank)


def choose_interface(snapshot: dict, selector: str | None = None) -> dict:
    interfaces = eligible_interfaces(snapshot)
    if selector is not None:
        exact_ip = [i for i in interfaces if i["ipv4"] == selector]
        matching = exact_ip or [i for i in interfaces if str(i["name"]) == selector
                               or str(i.get("index", "")) == selector]
        if not matching:
            raise ValueError(f"找不到已启用的 IPv4 网卡：{selector}。请先运行 interfaces。")
        if len(matching) > 1:
            raise ValueError(f"网卡 {selector} 有多个 IPv4 地址，请用 --interface 本机IPv4 精确选择。")
        return matching[0]
    if not interfaces:
        raise ValueError("没有检测到可用的 IPv4 网卡。请检查网络连接，或运行 doctor 查看诊断。")
    return interfaces[0]


def usable_count(net: ipaddress.IPv4Network) -> int:
    return net.num_addresses if net.prefixlen >= 31 else net.num_addresses - 2


def make_scope(interface: dict, cidr: str | None, max_hosts: int = 254,
               *, active: bool = True) -> tuple[dict, list[str], list[str]]:
    """Validate on-link scope; narrow automatic large networks explicitly."""
    if not 1 <= max_hosts <= 4096:
        raise ValueError("--max-hosts 必须在 1 到 4096 之间。")
    local_ip = ipaddress.IPv4Address(interface["ipv4"])
    original = ipaddress.IPv4Network(f"{local_ip}/{interface['prefixlen']}", strict=False)
    warnings: list[str] = []
    if cidr:
        try:
            selected = ipaddress.IPv4Network(cidr, strict=True)
        except ValueError as exc:
            raise ValueError("--cidr 必须为对齐的 IPv4 网段，例如 192.168.1.0/24。") from exc
        if not selected.subnet_of(original):
            raise ValueError(f"指定网段 {selected} 不在所选网卡的直连网段 {original} 内。")
    else:
        selected = original
        if active:
            prefix = max(original.prefixlen, 24)
            selected = ipaddress.IPv4Network(f"{local_ip}/{prefix}", strict=False)
            while usable_count(selected) - int(local_ip in selected.hosts()) > max_hosts:
                prefix += 1
                selected = ipaddress.IPv4Network(f"{local_ip}/{prefix}", strict=False)
    count = usable_count(selected)
    self_is_host = (local_ip in selected and
                   (selected.prefixlen >= 31 or local_ip not in
                    (selected.network_address, selected.broadcast_address)))
    requested = count - int(self_is_host)
    if active and requested > max_hosts:
        raise ValueError(f"网段包含 {requested} 个待探测地址，超过 --max-hosts {max_hosts}；"
                         "请缩小 --cidr，或显式调整上限（最大 4096）。")
    if selected != original:
        warnings.append(f"本次范围为 {selected}；网卡真实网段是 {original}。图中只反映本次范围，"
                        "未覆盖的地址不能据此判定离线。")
    if not original.is_private or local_ip.is_link_local:
        warnings.append("该网卡不是常见 RFC1918 局域网地址，可能属于专用链路、VPN 或公网接口；请核对所选网卡。")
    if local_ip.is_link_local and not interface.get("gateway"):
        warnings.append("所选网卡使用 169.254 链路本地地址且没有默认网关；可能尚未获得 DHCP 地址，"
                        "只能查看该链路可见设备。若要发现家庭或办公局域网，请选择已联网的 Wi-Fi / 以太网接口。")
    targets = [str(ip) for ip in selected.hosts() if ip != local_ip] if active else []
    scope = {"interface": interface["name"], "source_ip": str(local_ip),
             "cidr": str(selected), "original_cidr": str(original),
             "gateway": interface.get("gateway"), "requested_hosts": requested if active else 0,
             "probed_hosts": 0, "max_hosts": max_hosts,
             "omitted_hosts": max(0, usable_count(original) - count),
             "partial": selected != original, "active": active}
    return scope, targets, warnings


def _valid_host_ip(ip: Any, network: ipaddress.IPv4Network) -> bool:
    try:
        address = ipaddress.IPv4Address(ip)
    except (ValueError, TypeError):
        return False
    return (address in network and not address.is_multicast and not address.is_unspecified
            and not address.is_loopback and (network.prefixlen >= 31 or address not in
                                            (network.network_address, network.broadcast_address)))


def build_report(snapshot: dict, interface: dict, scope: dict, *, mode: str,
                 probes: dict | None = None, capture: dict | None = None,
                 identities: dict | None = None,
                 neighbors: list[dict] | None = None, warnings: list[str] | None = None,
                 duration_s: float = 0.0) -> dict:
    probes = probes or {}
    capture = capture or {}
    identities = identities or {}
    scope = copy.deepcopy(scope)
    network = ipaddress.IPv4Network(scope["cidr"])
    local_ip = interface["ipv4"]
    gateway = interface.get("gateway")
    stamp = now_iso()
    warning_list = list(snapshot.get("warnings", [])) + list(warnings or [])
    warning_list += probes.get("warnings", []) + capture.get("warnings", []) + identities.get("warnings", [])
    devices: dict[str, dict] = {}
    priority = {"configured": 0, "cached": 1, "observed": 2, "responded": 3, "local": 4}

    def merge(observation: dict) -> None:
        ip = observation.get("ip")
        if not _valid_host_ip(ip, network) and ip not in (local_ip, gateway):
            return
        try:
            ipaddress.IPv4Address(ip)
        except (ValueError, TypeError):
            return
        device = devices.setdefault(ip, {
            "id": f"host:{ip}", "ip": ip, "mac": None, "hostname": "",
            "kind": "device", "interface": interface["name"], "status": "configured",
            "evidence": [], "services": [], "rtt_ms": None, "open_ports": [], "last_seen": None})
        old_mac = device.get("mac")
        new_mac = observation.get("mac")
        if old_mac and new_mac and old_mac.lower() != new_mac.lower():
            warning_list.append(f"{ip} 出现多个 MAC 地址（{old_mac} / {new_mac}）；可能是地址复用、"
                                "代理 ARP 或冲突，请结合时间核对。")
        new_status = observation.get("status", "cached")
        if priority.get(new_status, 0) >= priority.get(device["status"], 0):
            device["status"] = new_status
        # A subsequently read cache must not overwrite stronger live evidence.
        configured_local_mac = device["status"] == "local" and bool(interface.get("mac"))
        if observation.get("mac_conflicts"):
            device["mac_conflicts"] = list(observation["mac_conflicts"])
            if not configured_local_mac:
                device["mac"] = None
        if new_mac and not configured_local_mac and not device.get("mac_conflicts") and (not old_mac or new_status in ("local", "observed", "responded")):
            device["mac"] = new_mac
        if new_status == "local" and interface.get("mac"):
            device["mac"] = interface["mac"]
        for key in ("hostname", "rtt_ms"):
            if observation.get(key) is not None and observation.get(key) != "":
                if key == "hostname" and device["status"] == "local" and device.get("hostname"):
                    continue
                device[key] = observation[key]
        if observation.get("advertised_name") and device["status"] != "local":
            device["advertised_name"] = str(observation["advertised_name"])[:240]
        for service in observation.get("services", [])[:32]:
            if isinstance(service, dict) and service not in device["services"] and len(device["services"]) < 32:
                device["services"].append(copy.deepcopy(service))
        device["last_seen"] = latest_time(device["last_seen"], observation.get("last_seen"))
        device["open_ports"] = sorted(set(device["open_ports"] + observation.get("open_ports", [])))
        for item in observation.get("evidence", []):
            if not isinstance(item, dict):
                item = evidence("unknown", str(item), "inferred")
            if item not in device["evidence"]:
                device["evidence"].append(copy.deepcopy(item))
            if item.get("confidence") == "observed":
                device["last_seen"] = latest_time(device["last_seen"], item.get("timestamp"))

    merge({"ip": local_ip, "mac": interface.get("mac"), "status": "local",
           "hostname": snapshot.get("hostname", ""),
           "evidence": [evidence("local-config", "所选网卡的本机 IPv4 地址", "configured")]})
    if mode in {"scan", "observe", "sniff", "combined"} and snapshot.get("os_version"):
        devices[local_ip].update(os_version=snapshot["os_version"], os_version_source="local-system")
    if gateway:
        merge({"ip": gateway, "status": "configured", "evidence": [
            evidence("route-table", "系统路由表为该接口配置的默认网关；单凭配置不能确认网关在线", "configured")]})
    for neighbor in (neighbors if neighbors is not None else snapshot.get("neighbors", [])):
        nic = neighbor.get("interface")
        allowed_nics = {interface["name"], str(interface.get("index", "")), interface["ipv4"]}
        if nic is not None and str(nic) not in allowed_nics:
            continue
        if not neighbor.get("mac"):
            continue
        merge({"ip": neighbor.get("ip"), "mac": neighbor["mac"], "status": "cached",
               "evidence": [evidence(neighbor.get("source", "neighbor-cache"),
                                     f"邻居缓存：{neighbor.get('state', 'unknown')}；不作为本次在线证明", "cached")]})
    for observation in capture.get("devices", []):
        merge(observation)
    for observation in identities.get("devices", []):
        merge(observation)
    for observation in probes.get("hosts", []):
        merge(observation)
    devices[local_ip]["kind"] = "local"
    if gateway in devices and gateway != local_ip:
        devices[gateway]["kind"] = "gateway"
    ordered = sorted(devices.values(), key=lambda d: int(ipaddress.IPv4Address(d["ip"])))
    segment_id = f"segment:{network}"
    nodes = [{"id": segment_id, "label": f"逻辑网段 {network}", "kind": "segment",
              "status": "configured", "evidence": [evidence("scope", "用于表达地址所属网段；不代表一台交换机", "configured")]}]
    edges: list[dict] = []
    for device in ordered:
        node = copy.deepcopy(device)
        node["label"] = device.get("hostname") or device["ip"]
        nodes.append(node)
        if _valid_host_ip(device["ip"], network) or (device["ip"] == local_ip and ipaddress.IPv4Address(local_ip) in network):
            confidence = "configured" if device["kind"] == "local" else "inferred"
            edges.append({"source": device["id"], "target": segment_id,
                          "kind": "subnet-membership", "confidence": confidence,
                          "label": "地址属于该网段；未验证物理接线"})
    if gateway and gateway in devices and gateway != local_ip:
        edges.append({"source": f"host:{local_ip}", "target": f"host:{gateway}",
                      "kind": "default-route", "confidence": "configured",
                      "label": "该接口配置的默认路由（可能受更具体路由/VPN影响）"})
        if not _valid_host_ip(gateway, network):
            warning_list.append(f"网关 {gateway} 在本次 {network} 探测范围之外，仅根据系统路由配置展示。")
    advertisements = capture.get("advertisements", [])
    for index, advertisement in enumerate(advertisements):
        if advertisement.get("ttl") == 0:
            warning_list.append(f"收到 {advertisement.get('system_name') or advertisement.get('source_mac', '未知设备')} "
                                "的 LLDP TTL=0 撤销通告，未把它作为现存邻居绘图。")
            continue
        # Distinct port advertisements remain distinct, since one MAC can have many ports.
        neighbor_id = f"lldp:{index}"
        description = "收到 LLDP 邻居通告；镜像端口/转发环境下不能据此确认直接物理连接"
        lldp_evidence = evidence("lldp", description)
        lldp_evidence["timestamp"] = advertisement.get("last_seen")
        nodes.append({"id": neighbor_id, "label": advertisement.get("system_name") or
                      advertisement.get("chassis_id") or "LLDP 邻居",
                      "kind": "neighbor", "status": "observed",
                      "mac": advertisement.get("source_mac"),
                      "last_seen": advertisement.get("last_seen"),
                      "evidence": [lldp_evidence], **{
                          k: advertisement.get(k) for k in ("port_id", "chassis_id", "ttl")}})
        edges.append({"source": f"host:{local_ip}", "target": neighbor_id,
                      "kind": "lldp-advertisement", "confidence": "observed",
                      "label": f"LLDP 通告 · 端口 {advertisement.get('port_id', '?')} · 未验证物理直连"})
    communication = {}
    for flow in capture.get("flows", []):
        source, target = flow.get("source"), flow.get("target")
        if source in devices and target in devices and source != target:
            key = (source, target)
            communication.setdefault(key, set()).add(str(flow.get("protocol", "IP")))
    for (source, target), protocols in list(communication.items())[:128]:
        edges.append({"source": f"host:{source}", "target": f"host:{target}",
                      "kind": "observed-traffic", "confidence": "observed",
                      "label": "观察到通信 · " + "/".join(sorted(protocols)) + "（非物理接线）"})
    if len(communication) > 128:
        warning_list.append("图中最多展示 128 条通信关系，完整聚合记录保留在 JSON 数据中。")
    scope["probed_hosts"] = probes.get("completed", 0)
    cancelled = bool(probes.get("cancelled") or capture.get("cancelled") or identities.get("cancelled"))
    scope["partial"] = scope.get("partial", False) or cancelled or bool(capture.get("truncated")) or bool(identities.get("truncated"))
    if cancelled:
        warning_list.append("本次任务被中断，已保存已收集的数据；这是部分结果。")
    warning_list.append("拓扑为当前接入点可观察的逻辑关系；普通主机无法可靠还原所有交换机端口、AP、VLAN 和物理网线连接。")
    if mode in ("scan", "combined"):
        warning_list.append("ICMP 不响应不等于离线；防火墙、无线客户端隔离、休眠、代理 ARP 或未覆盖范围都会影响发现结果。")
        warning_list.append("探测已绑定所选源 IPv4，但实际出口仍受系统更具体路由、策略路由和 VPN 影响；网关节点只反映该接口的可见路由配置。")
    if capture:
        warning_list.append("被动嗅探仅覆盖当前接口收到的帧；交换式网络通常看不到其他设备之间的全部通信。")
    fresh = sum(d["status"] in ("responded", "observed") for d in ordered if d["kind"] != "local")
    return {"schema_version": "1.0", "tool": {"name": "JobsNetScoper", "version": __version__},
            "generated_at": stamp, "mode": mode, "duration_s": round(duration_s, 2),
            "scope": scope, "interfaces": copy.deepcopy(snapshot.get("interfaces", [])),
            "routes": copy.deepcopy(snapshot.get("routes", [])), "devices": ordered,
            "nodes": nodes, "edges": edges, "flows": capture.get("flows", []),
            "capture": {key: capture.get(key) for key in
                        ("source", "duration_s", "packet_count", "dropped_observations", "truncated")},
            "advertisements": advertisements, "warnings": list(dict.fromkeys(warning_list)),
            "identity_discovery": {key: identities.get(key, 0 if key.endswith("count") else False)
                                   for key in ("packet_count", "query_count", "truncated")},
            "summary": {"device_count": len(ordered), "fresh_remote_devices": fresh,
                        "cached_devices": sum(d["status"] == "cached" for d in ordered),
                        "configured_only_devices": sum(d["status"] == "configured" for d in ordered),
                        "packet_count": capture.get("packet_count", 0), "cancelled": cancelled}}


def demo_report() -> dict:
    """Synthetic RFC1918 example. Never represented as the user's network."""
    interface = {"name": "Wi-Fi（演示）", "ipv4": "192.168.10.23", "prefixlen": 24,
                 "mac": "02:00:00:10:00:23", "gateway": "192.168.10.1",
                 "index": 7, "is_up": True, "metric": 10}
    scope, _, _ = make_scope(interface, None)
    snapshot = {"platform": "Demo", "interfaces": [interface], "routes": [
        {"destination": "0.0.0.0/0", "gateway": "192.168.10.1", "interface": interface["name"], "metric": 10}],
        "warnings": []}
    hosts = []
    for ip, name, latency, ports in [
        ("192.168.10.1", "网关 / Router", 1.8, [80, 443]),
        ("192.168.10.8", "工作电脑", 2.4, [22]),
        ("192.168.10.16", "NAS", 3.1, [443, 445]),
        ("192.168.10.42", "家庭设备", 8.5, []),
    ]:
        hosts.append({"ip": ip, "hostname": name, "mac": "02:00:00:10:00:" + f"{int(ip.split('.')[-1]):02x}",
                      "status": "responded", "rtt_ms": latency, "open_ports": ports,
                      "evidence": [evidence("icmp", "示例 ICMP Echo Reply，非真实探测")]})
    neighbors = [{"ip": "192.168.10.66", "mac": "02:00:00:10:00:66", "interface": interface["name"],
                  "state": "STALE", "source": "neighbor-cache"}]
    sniff = {"devices": [{"ip": "192.168.10.105", "mac": "02:00:00:10:01:05", "status": "observed",
                           "evidence": [evidence("arp", "示例 ARP sender，非真实嗅探")]}],
             "packet_count": 1284, "flows": [
                 {"source": "192.168.10.23", "target": "192.168.10.16", "protocol": "TCP", "packets": 318, "bytes": 297810},
                 {"source": "192.168.10.8", "target": "192.168.10.1", "protocol": "UDP", "packets": 56, "bytes": 4182}],
             "advertisements": [{"protocol": "LLDP", "source_mac": "02:00:00:aa:bb:cc", "chassis_id": "02:00:00:aa:bb:cc",
                                  "port_id": "Gi1/0/7", "system_name": "接入交换机（演示通告）", "ttl": 120,
                                  "last_seen": now_iso()}]}
    return build_report(snapshot, interface, scope, mode="demo", probes={"hosts": hosts, "completed": 253},
                        capture=sniff, neighbors=neighbors, duration_s=18.6,
                        warnings=["演示数据：本报告中的地址、设备、端口和通信数量均为虚构，不代表你的实际网络。"])
