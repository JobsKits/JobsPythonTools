"""Local GUI preferences and evidence-aware device presentation.

Manual names prefer device identity by MAC. Live reports can also remember a
name for an address within the selected network, without changing evidence.
"""

from __future__ import annotations

import copy
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
import threading
from typing import Any

from .i18n import language_options, normalize_language


DEVICE_TYPES = (
    "unknown", "laptop", "desktop", "phone", "tablet", "router", "switch",
    "server", "nas", "printer", "tv", "camera", "iot",
)
DEVICE_TYPE_LABELS = {
    "unknown": "未知设备", "laptop": "笔记本电脑", "desktop": "台式电脑",
    "phone": "手机", "tablet": "平板电脑", "router": "路由器 / 网关",
    "switch": "交换机", "server": "服务器", "nas": "网络存储 NAS",
    "printer": "打印机", "tv": "电视 / 播放设备", "camera": "摄像头",
    "iot": "智能设备",
}
MAX_CONFIG_BYTES = 1024 * 1024
_DEFAULTS = {"theme": "system", "language": "system", "auto_follow": True,
             "overrides": {}}
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_LIVE_MODES = ("scan", "observe", "sniff")
_ADDRESS_KINDS = ("device", "gateway", "local")
_ADDRESS_PREFIX = "address:"


# Normalize a user-facing label while preserving normal Unicode characters.
def _label(value: Any, limit: int = 120) -> str:
    return _CONTROL.sub(" ", value).strip()[:limit] if isinstance(value, str) else ""


# Return a canonical, nonzero unicast MAC or None when identity is uncertain.
def _mac(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    parts = value.lower().replace("-", ":").split(":")
    if len(parts) != 6 or any(not re.fullmatch(r"[0-9a-f]{1,2}", p) for p in parts):
        return None
    data = bytes(int(p, 16) for p in parts)
    if not any(data) or data[0] & 1:
        return None
    return ":".join(f"{part:02x}" for part in data)


# Build a durable annotation identity without treating DHCP IP reuse as identity.
def annotation_key(device: dict, scope: dict) -> str | None:
    if device.get("kind") == "segment" or device.get("mac_conflicts"):
        return None
    mac = _mac(device.get("mac"))
    if not mac:
        return None
    try:
        network = str(ipaddress.IPv4Network(scope.get("original_cidr") or scope["cidr"], strict=False))
    except (KeyError, TypeError, ValueError):
        return None
    return f"mac:{mac}|network:{network}"


# Provide an explicit current-report key when a stable MAC is not available.
def session_annotation_key(device: dict) -> str:
    return "session:" + str(device.get("id") or "host:" + str(device.get("ip", "")))


def _address_key(interface, gateway, network, kind, ip) -> str | None:
    if not isinstance(interface, str) or not interface or _label(interface) != interface or kind not in _ADDRESS_KINDS:
        return None
    if not isinstance(ip, str) or not isinstance(network, str) or (gateway is not None and not isinstance(gateway, str)):
        return None
    try:
        subnet = ipaddress.IPv4Network(network, strict=False)
        address = ipaddress.IPv4Address(ip)
        gateway = str(ipaddress.IPv4Address(gateway)) if gateway else ""
    except (TypeError, ValueError):
        return None
    if address not in subnet:
        return None
    return _ADDRESS_PREFIX + json.dumps((interface, gateway, str(subnet), kind, str(address)), ensure_ascii=False)


def address_name_key(device: dict, report: dict) -> str | None:
    """Scope a live address alias to its original network and adapter."""
    if (report.get("historical") or report.get("loaded_from_file")
            or report.get("mode") not in _LIVE_MODES or device.get("mac_conflicts")):
        return None
    scope = report.get("scope", {})
    return _address_key(scope.get("interface"), scope.get("gateway"), scope.get("original_cidr") or scope.get("cidr"),
                        device.get("kind"), device.get("ip"))


def _address_name(value: Any) -> dict:
    if not isinstance(value, dict):
        return {}
    mac = _mac(value.get("mac"))
    name = _label(value.get("display_name"))
    if not mac and not name:
        return {}
    result = {"mac": mac} if mac else {"display_name": name}
    if hostname := _label(value.get("hostname")):
        result["hostname"] = hostname
    return result


def _observed_macs(report: dict) -> set[str]:
    records = report.get("devices", []) + report.get("nodes", [])
    return {mac for device in records if not device.get("mac_conflicts") and (mac := _mac(device.get("mac")))}


def _matching_address_name(device: dict, value: Any, observed_macs: set[str]) -> dict:
    saved = _address_name(value)
    observed_mac = _mac(device.get("mac"))
    if mac := saved.get("mac"):
        if observed_mac:
            return saved if mac == observed_mac else {}
        if mac in observed_macs:
            return {}
    hostname = _label(device.get("hostname"))
    if saved.get("hostname") and hostname and hostname.rstrip(".").casefold() != saved["hostname"].rstrip(".").casefold():
        return {}
    return saved


def _address_display_name(device: dict, report: dict, overrides: dict, observed_macs: set[str]) -> str:
    key = address_name_key(device, report)
    if key is None:
        return ""
    saved = _matching_address_name(device, overrides.get(key), observed_macs)
    if mac := saved.get("mac"):
        binding = annotation_key({"mac": mac}, report["scope"])
        return _override(overrides.get(binding)).get("display_name", "")
    return saved.get("display_name", "")


def set_address_name(overrides: dict, device: dict, report: dict, name: str) -> None:
    """Save or clear an address name, and keep MAC-backed copies in sync."""
    key = address_name_key(device, report)
    if key is None:
        return
    previous = _matching_address_name(device, overrides.get(key), _observed_macs(report))
    if name := _label(name):
        # Keep the name in the MAC entry when known, so DHCP changes and
        # later renames don't leave a stale name at the old address.
        mac = _mac(device.get("mac"))
        if not mac and (previous_mac := previous.get("mac")):
            binding = annotation_key({"mac": previous_mac}, report["scope"])
            if device.get("name_source") == "manual" and _override(overrides.get(binding)).get("display_name"):
                overrides[binding]["display_name"] = name
                mac = previous_mac
        hostname = device.get("hostname") or previous.get("hostname")
        overrides[key] = _address_name({"mac": mac, "display_name": name, "hostname": hostname})
    else:
        if not previous:
            return
        overrides.pop(key, None)
        if mac := previous.get("mac"):
            binding = annotation_key({"mac": mac}, report["scope"])
            if binding in overrides:
                overrides[binding].pop("display_name", None)
                if not overrides[binding]:
                    overrides.pop(binding)


# Keep only recognized fields from a user override.
def _override(value: Any) -> dict:
    if not isinstance(value, dict):
        return {}
    result = {}
    if isinstance(value.get("display_name"), str):
        result["display_name"] = _label(value["display_name"])
    kind = value.get("device_type", value.get("display_type"))
    if kind in DEVICE_TYPES:
        result["device_type"] = kind
    os_version = _label(value.get("os_version"))
    if os_version:
        result["os_version"] = os_version
    return result


# Validate both identity and address entries before writing annotations to disk.
def persistent_overrides(overrides: Any) -> dict:
    if not isinstance(overrides, dict):
        return {}
    result = {}
    for key, value in list(overrides.items())[:4096]:
        if not isinstance(key, str):
            continue
        if key.startswith(_ADDRESS_PREFIX):
            try:
                parts = json.loads(key[len(_ADDRESS_PREFIX):])
                address_key = _address_key(*parts) if isinstance(parts, list) and len(parts) == 5 else None
            except (ValueError, RecursionError):
                continue
            if address_key and (parsed := _address_name(value)):
                result[address_key] = parsed
            continue
        if not key.startswith("mac:") or "|network:" not in key:
            continue
        mac_text, cidr = key[4:].split("|network:", 1)
        try:
            network = str(ipaddress.IPv4Network(cidr, strict=False))
        except ValueError:
            continue
        mac = _mac(mac_text)
        parsed = _override(value)
        if mac and parsed:
            result[f"mac:{mac}|network:{network}"] = parsed
    return result


# Derive an icon only from explicit role or visibly qualified hostname clues.
def _presentation(device: dict, mode: str) -> tuple[str, str, str]:
    from ..identification import classify_device
    kind = device.get("kind")
    if kind == "segment":
        return "segment", "configured", "逻辑网段分组，不代表一台交换机。"
    if device.get("type_source") == "manual" and device.get("display_type") in DEVICE_TYPES:
        return device["display_type"], "manual", "保存的用户标注，未改变原始发现证据。"
    if mode == "demo" and device.get("demo_type") in DEVICE_TYPES:
        return device["demo_type"], "demo", "演示场景中预设的设备类型，非网络识别结果。"
    if kind == "local":
        return "laptop", "configured", "本机电脑；图标表示当前运行程序的电脑，不识别其具体硬件型号。"
    if kind == "gateway":
        return "router", "configured", "该地址承担所选接口的配置网关角色，不据此确定设备型号。"
    inferred = classify_device(device)
    if inferred is not None:
        return inferred
    return "unknown", "unknown", "现有网络证据不足以可靠识别设备类别，可手动指定图标。"


# Decorate copies of graph and table records without rewriting raw observations.
def annotate_report(report: dict, overrides: dict | None = None) -> dict:
    result = copy.deepcopy(report)
    scope = result.get("scope", {})
    overrides = overrides if isinstance(overrides, dict) else {}
    shared: dict[str, dict] = {}
    records = result.get("devices", []) + result.get("nodes", [])
    observed_macs = _observed_macs(result)
    for device in records:
        identity = str(device.get("id", ""))
        if identity in shared:
            device.update(copy.deepcopy(shared[identity]))
            continue
        device_type, source, reason = _presentation(device, str(result.get("mode", "")))
        origin = device.get("name_source")
        display_name = device.get("display_name")
        if display_name and (origin == "manual" or (origin is None and device.get("type_source") == "manual")):
            # Reports saved before name provenance existed may still contain a
            # genuine manual name, even when it equals one of our UI labels.
            base_name, name_source = display_name, "manual"
        elif display_name and origin in ("observed", "generated", "demo"):
            base_name, name_source = display_name, origin
        else:
            base_name = device.get("advertised_name") or device.get("hostname") or device.get("label") or display_name
            name_source = "demo" if result.get("mode") == "demo" else "observed"
        if not base_name or (base_name == device.get("ip") and name_source != "manual"):
            base_name = {"local": "本机电脑", "gateway": "默认网关", "neighbor": "邻居通告设备",
                         "segment": "逻辑网段"}.get(device.get("kind"), DEVICE_TYPE_LABELS.get(device_type, "未知设备"))
            name_source = "generated"
        key = annotation_key(device, scope)
        annotation = _override(overrides.get(key, {}))
        if not annotation.get("display_name"):
            if address_name := _address_display_name(device, result, overrides, observed_macs):
                annotation["display_name"] = address_name
        # Explicit current-report annotation takes precedence over a persisted label.
        annotation.update(_override(overrides.get(session_annotation_key(device), {})))
        if annotation.get("device_type"):
            device_type, source = annotation["device_type"], "manual"
            reason = "由用户指定设备图标；原始地址、主机名及发现证据保持不变。"
        display_name = annotation.get("display_name") or _label(base_name)
        fields = {"display_type": device_type, "display_name": display_name,
                  "name_source": "manual" if annotation.get("display_name") else name_source,
                  "type_source": source, "type_reason": reason,
                  "type_confidence": "inferred" if source in ("inferred", "unknown") else source,
                  "annotation_key": key}
        if device.get("kind") in ("device", "gateway") and annotation.get("os_version"):
            fields.update(os_version=annotation["os_version"], os_version_source="manual")
        elif os_version := _label(device.get("os_version")):
            fields["os_version"] = os_version
            if device.get("os_version_source") in ("manual", "local-system"):
                fields["os_version_source"] = device["os_version_source"]
        shared[identity] = fields
        device.update(fields)
    return result


class Preferences:
    """Thread-safe, bounded JSON preferences; ``set`` stages, ``flush`` saves."""

    # Load preferences from the user's data directory without requiring Qt.
    def __init__(self, path: Path | None = None) -> None:
        self.path = (Path(path) if path is not None else Path.home() / "JobsNetScoper" / "config.json").expanduser()
        self.warnings: list[str] = []
        self._lock = threading.RLock()
        self._data = copy.deepcopy(_DEFAULTS)
        source = self.path
        legacy = Path.home() / "JobsNetScope" / "config.json"  # legacy identity
        if path is None and not source.exists() and legacy.is_file():
            source = legacy
        try:
            if source.exists():
                with source.open("rb") as stream:
                    content = stream.read(MAX_CONFIG_BYTES + 1)
                if len(content) > MAX_CONFIG_BYTES:
                    raise ValueError("配置文件超过 1 MiB")
                parsed = json.loads(content.decode("utf-8-sig"), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
                if not isinstance(parsed, dict):
                    raise ValueError("配置根节点必须是对象")
                self._data.update(parsed)
        except (OSError, UnicodeError, ValueError, RecursionError) as exc:
            self.warnings.append(f"配置读取失败，已使用默认设置：{exc}")
        if self._data.get("theme") not in ("system", "light", "dark"):
            self._data["theme"] = "system"
        self._data["language"] = normalize_language(self._data.get("language", "system"))
        for key in ("overrides", "device_overrides"):
            if key in self._data:
                self._data[key] = persistent_overrides(self._data[key])
        if source != self.path and not self.warnings:
            try:
                self.flush()
            except OSError as exc:
                self.warnings.append(f"旧设置已载入，但新配置保存失败：{exc}")

    # Return a copy so callers cannot mutate persistence without set().
    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return copy.deepcopy(self._data.get(key, default))

    # Stage JSON-compatible values while preventing oversized or non-finite data.
    def set(self, key: str, value: Any) -> None:
        if not isinstance(key, str) or not key or len(key) > 128:
            raise ValueError("配置键无效。")
        if key == "theme" and value not in ("system", "light", "dark"):
            raise ValueError("主题必须为 system、light 或 dark。")
        if key == "language" and value not in tuple(code for _title, code in language_options()):
            raise ValueError("不支持的界面语言。")
        with self._lock:
            candidate = copy.deepcopy(self._data)
            candidate[key] = copy.deepcopy(value)
            if len(json.dumps(candidate, ensure_ascii=False, allow_nan=False).encode("utf-8")) > MAX_CONFIG_BYTES:
                raise ValueError("配置内容超过 1 MiB，未保存。")
            self._data = candidate

    # Atomically persist settings and reusable annotations without session labels.
    def flush(self) -> None:
        with self._lock:
            data = copy.deepcopy(self._data)
            for key in ("overrides", "device_overrides"):
                if key in data:
                    data[key] = persistent_overrides(data[key])
            content = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                                 prefix=".jobsnetscope-config-", suffix=".tmp", delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, self.path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
