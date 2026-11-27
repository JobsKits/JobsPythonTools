"""Explainable device icons from advertised models, services and hostnames.

An advertisement is an unauthenticated claim.  A service identifies a role,
not necessarily the physical appliance hosting it (print proxies are common).
MAC manufacturers and arbitrary open ports never determine a device category.
"""

from __future__ import annotations

import re
from typing import Any


_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_MDNS_MODEL_FIELDS = ("model", "md", "ty", "product", "usb_mdl")


def clean_text(value: Any, limit: int = 240) -> str:
    return _CONTROL.sub(" ", str(value)).strip()[:limit]


def advertised_device_model(device: dict) -> tuple[str, str] | None:
    """Show consistent model claims from existing services without identifying hardware."""
    claims: dict[str, set[str]] = {}
    services = device.get("services", [])
    if not isinstance(services, list):
        return None
    for service in services[:32]:
        if not isinstance(service, dict):
            continue
        properties = service.get("properties", {})
        if not isinstance(properties, dict):
            continue
        source = service.get("source")
        if source == "ssdp":
            model = properties.get("model_name") or properties.get("model_number")
        elif source == "mdns":
            model = next((properties[key] for key in _MDNS_MODEL_FIELDS if properties.get(key)), None)
        else:
            continue
        if isinstance(model, str) and (name := clean_text(model)):
            claims.setdefault(name, set()).add("SSDP" if source == "ssdp" else "mDNS")
    if len(claims) == 1:
        model, sources = next(iter(claims.items()))
        return model, " / ".join(sorted(sources))
    return None


def _named_type(value: str) -> str | None:
    """Conservative model/name clues; ambiguous vendor or OS names do not count."""
    patterns = (
        (r"ipad|galaxy[ _-]*tab|(?:^|[\W_])tablet(?:$|[\W_])|平板", "tablet"),
        (r"iphone|(?:^|[\W_])pixel[ _-]*\d|galaxy[ _-]*[sa]\d|手机", "phone"),
        (r"macbook|(?:^|[\W_])laptop(?:$|[\W_])|笔记本", "laptop"),
        (r"imac|mac[ _-]*(?:mini|pro|studio)|desktop|workstation|台式|工作站", "desktop"),
        (r"diskstation|rackstation|timecapsule|synology.*\b[dr]s\d{2,4}|qnap.*\b[tr]s[- ]?\d|(?:^|[\W_])nas(?:$|[\W_])|群晖|网络存储", "nas"),
        (r"printer|laserjet|deskjet|officejet|打印", "printer"),
        (r"chromecast|apple[ _-]*tv|smart[ _-]*tv|google[ _-]*tv|电视", "tv"),
        (r"camera|摄像头", "camera"),
        (r"homepod|nest[ _-]*(?:audio|mini)|智能插座|智能灯", "iot"),
        (r"(?:^|[\W_])switch(?:$|[\W_])|交换机", "switch"),
        (r"(?:^|[\W_])server(?:$|[\W_])|服务器", "server"),
    )
    lowered = clean_text(value).lower()
    for pattern, kind in patterns:
        if re.search(pattern, lowered):
            return kind
    return None


def classify_device(device: dict) -> tuple[str, str, str] | None:
    """Return an inferred icon with a concrete explanation, or no conclusion.

    Explicit device model advertisements outweigh capability-only hints and
    friendly names.  Conflicting equally strong models stay unknown.  All raw
    advertisements remain in the report, irrespective of the chosen icon.
    """
    candidates: list[tuple[int, str, str]] = []
    services = device.get("services", [])
    if not isinstance(services, list):
        services = []
    for service in services[:32]:
        if not isinstance(service, dict):
            continue
        source = clean_text(service.get("source", ""), 32)
        kind = clean_text(service.get("service_type", ""), 160).lower()
        properties = service.get("properties", {})
        if not isinstance(properties, dict):
            properties = {}
        if source == "ssdp":
            model = clean_text(" ".join(str(properties.get(key, "")) for key in ("manufacturer", "model_name")))
            priority = 95
        else:
            model = next((clean_text(properties[key]) for key in _MDNS_MODEL_FIELDS if properties.get(key)), "")
            priority = 100 if kind == "_device-info._tcp.local." else 80
        model_type = _named_type(model) if model else None
        if model_type:
            candidates.append((priority, model_type,
                f"设备自报型号：{model}（{source or 'service'}）；图标据此推测，未验证硬件类型。"))
        if source == "ssdp":
            kind += " " + clean_text(properties.get("device_type", "")).lower()
            roles = (
                (r":device:(?:internetgatewaydevice|wandevice|wanconnectiondevice):", "router"),
                (r":device:printer:", "printer"),
                (r":device:mediarenderer:", "tv"),
                (r":device:digitalsecuritycamera:", "camera"),
                (r":device:(?:binarylight|dimmablelight|hvac_system|sensor):", "iot"),
            )
            for pattern, device_type in roles:
                if re.search(pattern, kind):
                    candidates.append((60, device_type,
                        f"UPnP 自报设备角色：{service.get('service_type', '')}；可能由软件代理提供，未验证硬件类型。"))
                    break
        elif source == "mdns":
            role = None
            if kind in {"_ipp._tcp.local.", "_ipps._tcp.local.",
                        "_printer._tcp.local.", "_pdl-datastream._tcp.local."}:
                role = "printer"
            elif kind == "_googlecast._tcp.local.":
                role = "tv"
            elif kind == "_hap._tcp.local.":
                role = "iot"
            if role:
                candidates.append((50, role,
                    f"DNS-SD 通告服务：{service.get('service_type', '')}；图标表示服务角色，可能由代理提供，未验证硬件类型。"))
    if candidates:
        highest = max(item[0] for item in candidates)
        strongest = [item for item in candidates if item[0] == highest]
        if len({item[1] for item in strongest}) > 1:
            return "unknown", "unknown", "设备通告中的类别线索相互冲突，保留全部发现依据并等待确认。"
        _, kind, reason = strongest[0]
        return kind, "inferred", reason
    name = device.get("hostname") or device.get("advertised_name") or (
        device.get("label") if device.get("kind") == "neighbor" else "") or ""
    named = _named_type(str(name))
    if named:
        return named, "inferred", "根据主机名 / 邻居名称线索推测，可手动修正；未验证硬件类型。"
    return None
