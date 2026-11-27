"""Store user-asserted access relations independently of network observations."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import ipaddress
from uuid import uuid4

from .preferences import Preferences, _label, _mac, annotation_key


_ACCESS_CONFIGURATION = "manual_access_topology"
_DEVICE_KINDS = ("device", "gateway", "local")
_LIVE_MODES = ("scan", "sniff", "observe")
_MANUAL_PREFIX = "manual-ap:"
_PLACEHOLDER_MAC = "02:00:00:00:00:00"
_MAX_ACCESS_POINTS = 128
_MAX_MEMBERSHIPS = 4096


@dataclass
class _ReportAccess:
    access_points: set[str] = field(default_factory=set)
    manual_points: dict[str, str] = field(default_factory=dict)
    parents: dict[str, str] = field(default_factory=dict)


def _source(report: dict) -> str:
    if report.get("mode") == "demo":
        return "demo"
    if report.get("mode") in _LIVE_MODES and not report.get("historical"):
        return "live"
    return "historical"


def _stable_key(value: object) -> tuple[str, str] | None:
    if not isinstance(value, str) or not value.startswith("mac:") or "|network:" not in value:
        return None
    mac_value, network = value[4:].split("|network:", 1)
    mac = _mac(mac_value)
    if not mac or mac == _PLACEHOLDER_MAC:
        return None
    try:
        cidr = str(ipaddress.IPv4Network(network))
    except ValueError:
        return None
    return (f"mac:{mac}|network:{cidr}", cidr)


def _would_cycle(child: str, point: str, parents: dict[str, str]) -> bool:
    seen = {child}
    while point:
        if point in seen:
            return True
        seen.add(point)
        point = parents.get(point)
    return False


def _read_configuration(value: object) -> tuple[set[str], dict[str, str]]:
    if not isinstance(value, dict):
        return set(), {}
    candidates = value.get("access_points")
    points = set()
    if isinstance(candidates, list):
        for candidate in candidates[:_MAX_ACCESS_POINTS]:
            identity = _stable_key(candidate)
            if identity:
                points.add(identity[0])
    candidates = value.get("parents")
    parents = {}
    if isinstance(candidates, dict):
        for child_value, point_value in candidates.items():
            child, point = _stable_key(child_value), _stable_key(point_value)
            if (child and point and child[1] == point[1] and point[0] in points
                    and not _would_cycle(child[0], point[0], parents)):
                parents[child[0]] = point[0]
                if len(parents) >= _MAX_MEMBERSHIPS:
                    break
    return points, parents


class AccessTopology:
    """Apply explicit access choices to the current report and persist safe identities."""

    def __init__(self, preferences: Preferences):
        self._preferences = preferences
        self._stable_points, self._stable_parents = _read_configuration(
            preferences.get(_ACCESS_CONFIGURATION))
        self._reports = {source: _ReportAccess() for source in ("live", "demo", "historical")}

    def start_report(self, report: dict) -> None:
        """Discard transient choices only for the bucket receiving a new report."""
        self._reports[_source(report)] = _ReportAccess()

    def candidates(self, report: dict) -> list[dict]:
        """List address records that the user can select as access points or endpoints."""
        return [dict(record) for record in report.get("devices", [])
                if record.get("kind") in _DEVICE_KINDS and isinstance(record.get("id"), str)
                and record["id"] and not record["id"].startswith(_MANUAL_PREFIX)]

    def _identities(self, report: dict, devices: list[dict]) -> dict[str, str]:
        if _source(report) != "live":
            return {}
        keys = {}
        for device in devices:
            key = annotation_key(device, report.get("scope", {}))
            if _stable_key(key):
                keys[device["id"]] = key
        counts = Counter(keys.values())
        return {device_id: key for device_id, key in keys.items() if counts[key] == 1}

    def access_points(self, report: dict) -> list[dict]:
        current = self._reports[_source(report)]
        devices = self.candidates(report)
        identities = self._identities(report, devices)
        points = [{**device, "access_source": "manual"} for device in devices
                  if device["id"] in current.access_points or identities.get(device["id"]) in self._stable_points]
        points.extend({"id": node_id, "label": name, "display_name": name,
                       "kind": "manual-access-point", "status": "configured",
                       "display_type": "router", "type_source": "manual",
                       "name_source": "manual", "access_source": "manual"}
                      for node_id, name in current.manual_points.items())
        return points

    def relations(self, report: dict) -> list[dict]:
        current = self._reports[_source(report)]
        devices = self.candidates(report)
        identities = self._identities(report, devices)
        current_ids = dict.fromkeys([device["id"] for device in devices] + list(current.manual_points))
        point_ids = {point["id"] for point in self.access_points(report)}
        by_identity = {key: node_id for node_id, key in identities.items()}
        parents = {by_identity[child]: by_identity[parent]
                   for child, parent in self._stable_parents.items()
                   if child in by_identity and parent in by_identity}
        parents.update(current.parents)
        return [{"source": point_id, "target": device_id, "kind": "manual-access",
                 "confidence": "manual", "source_type": "manual", "label": "用户指定的接入关系"}
                for device_id in current_ids
                if (point_id := parents.get(device_id)) in point_ids]

    def _save(self, points: set[str], parents: dict[str, str]) -> None:
        if points == self._stable_points and parents == self._stable_parents:
            return
        if len(points) > _MAX_ACCESS_POINTS or len(parents) > _MAX_MEMBERSHIPS:
            raise ValueError("已达到手动接入拓扑的保存上限。")
        previous = self._preferences.get(_ACCESS_CONFIGURATION, {})
        self._preferences.set(_ACCESS_CONFIGURATION, {"access_points": sorted(points), "parents": parents})
        try:
            self._preferences.flush()
        except OSError:
            self._preferences.set(_ACCESS_CONFIGURATION, previous)
            raise
        self._stable_points, self._stable_parents = points, parents

    def set_access_point(self, report: dict, node_id: str, enabled: bool = True) -> None:
        if not enabled:
            self.remove_access_point(report, node_id)
            return
        devices = self.candidates(report)
        if not any(device["id"] == node_id for device in devices):
            raise ValueError("请选择当前报告中的设备。")
        current = self._reports[_source(report)]
        identity = self._identities(report, devices).get(node_id)
        if identity:
            self._save(self._stable_points | {identity}, self._stable_parents)
        elif node_id not in current.access_points:
            if len(current.access_points) + len(current.manual_points) >= _MAX_ACCESS_POINTS:
                raise ValueError("已达到当前报告的接入设备上限。")
            current.access_points.add(node_id)

    def add_access_point(self, report: dict, label: str) -> str:
        name = _label(label)
        if not name:
            raise ValueError("请输入接入设备名称。")
        current = self._reports[_source(report)]
        if len(current.access_points) + len(current.manual_points) >= _MAX_ACCESS_POINTS:
            raise ValueError("已达到当前报告的接入设备上限。")
        node_id = _MANUAL_PREFIX + uuid4().hex
        current.manual_points[node_id] = name
        return node_id

    def remove_access_point(self, report: dict, node_id: str) -> None:
        if not any(point["id"] == node_id for point in self.access_points(report)):
            return
        current = self._reports[_source(report)]
        identity = self._identities(report, self.candidates(report)).get(node_id)
        if identity:
            self._save(self._stable_points - {identity},
                       {child: parent for child, parent in self._stable_parents.items() if parent != identity})
        if node_id in current.manual_points:
            del current.manual_points[node_id]
            current.parents.pop(node_id, None)
        current.access_points.discard(node_id)
        current.parents = {child: parent for child, parent in current.parents.items() if parent != node_id}

    def assign(self, report: dict, device_id: str, access_point_id: str | None) -> None:
        """Set one explicit parent or return the endpoint to unverified."""
        current = self._reports[_source(report)]
        devices = self.candidates(report)
        if device_id not in current.manual_points and not any(device["id"] == device_id for device in devices):
            raise ValueError("请选择当前报告中的设备。")
        if access_point_id is not None:
            if not any(point["id"] == access_point_id for point in self.access_points(report)):
                raise ValueError("请选择已标注的接入设备。")
            visible_parents = {edge["target"]: edge["source"] for edge in self.relations(report)}
            if _would_cycle(device_id, access_point_id, visible_parents):
                raise ValueError("接入关系不能形成循环。")

        identities = self._identities(report, devices)
        child, point = identities.get(device_id), identities.get(access_point_id)
        parents = dict(self._stable_parents)
        if child:
            parents.pop(child, None)
        if child and point:
            if _would_cycle(child, point, parents):
                raise ValueError("接入关系不能形成循环。")
            parents[child] = point
        if access_point_id is not None and not (child and point):
            if device_id not in current.parents and len(current.parents) >= _MAX_MEMBERSHIPS:
                raise ValueError("已达到当前报告的手动接入关系上限。")
        self._save(self._stable_points, parents)
        if access_point_id is not None and not (child and point):
            current.parents[device_id] = access_point_id
        else:
            current.parents.pop(device_id, None)
