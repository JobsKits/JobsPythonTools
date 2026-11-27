"""Real per-process network rates and connection details. Created by Jobs."""

from __future__ import annotations

import csv
import logging
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field

import psutil

_NETTOP = ("/usr/bin/nettop", "-n", "-x", "-L", "1", "-J", "interface,bytes_in,bytes_out")
_NETTOP_TIMEOUT = 8.0
_RECENT_ACTIVITY_SECONDS = 5.0


@dataclass(frozen=True, slots=True)
class TrafficDetail:
    key: str
    label: str
    kind: str
    upload_bps: float | None
    download_bps: float | None


@dataclass(frozen=True, slots=True)
class ProcessTraffic:
    pid: int
    name: str
    executable: str
    identity: str
    upload_bps: float
    download_bps: float
    details: tuple[TrafficDetail, ...] = ()


@dataclass(frozen=True, slots=True)
class TrafficSnapshot:
    processes: tuple[ProcessTraffic, ...] = ()
    status: str = "warming_up"


@dataclass(frozen=True, slots=True)
class _Bytes:
    received: int
    sent: int

    def __add__(self, other: _Bytes) -> _Bytes:
        return _Bytes(self.received + other.received, self.sent + other.sent)

    def delta(self, other: _Bytes) -> _Bytes | None:
        """Skip counters that restarted between reads."""
        if self.received < other.received or self.sent < other.sent:
            return None
        return _Bytes(self.received - other.received, self.sent - other.sent)

    @property
    def total(self) -> int:
        return self.received + self.sent


_ZERO = _Bytes(0, 0)


@dataclass(slots=True)
class _NettopProcess:
    name: str
    counters: _Bytes
    connections: dict[str, tuple[str, _Bytes]] = field(default_factory=dict)


def _nettop_counter(row: list[str], in_column: int, out_column: int) -> _Bytes | None:
    """Read only byte counters nettop explicitly reports."""
    try:
        received = int(row[in_column])
        sent = int(row[out_column])
    except (IndexError, ValueError):
        return None
    return _Bytes(received, sent) if received >= 0 and sent >= 0 else None


def parse_nettop_sample(output: str) -> dict[int, _NettopProcess]:
    """Read compact nettop CSV without summing child sockets into process totals."""
    columns = None
    field_count = 0
    current = None
    result: dict[int, _NettopProcess] = {}
    for row in csv.reader(output.splitlines()):
        if row and row[0] in ("", "time") and "bytes_in" in row and "bytes_out" in row:
            columns = (row.index("bytes_in"), row.index("bytes_out"), row.index("interface")
                       if "interface" in row else None)
            field_count = len(row)
            current = None
            continue
        if not row or columns is None:
            continue
        if len(row) > field_count:
            # nettop has printed executable names containing commas without quoting.
            label_parts = len(row) - field_count + 1
            row = [",".join(row[:label_parts]), *row[label_parts:]]
        in_column, out_column, interface_column = columns
        label = row[0].strip()
        counters = _nettop_counter(row, in_column, out_column)
        if label.startswith(("tcp4 ", "tcp6 ", "udp4 ", "udp6 ")) and "<->" in label:
            if current is not None and counters is not None:
                interface = (row[interface_column].strip()
                             if interface_column is not None and interface_column < len(row)
                             else "")
                key = f"{label}|{interface}"
                previous = current.connections.get(key)
                if previous is not None:
                    counters += previous[1]
                current.connections[key] = (label, counters)
            continue
        current = None
        name, _, pid = label.rpartition(".")
        if name and pid.isascii() and pid.isdigit() and counters is not None:
            current = _NettopProcess(name, counters)
            result[int(pid)] = current
    if columns is None:
        raise ValueError("nettop did not return byte-counter columns")
    return result


def _mac_process(pid: int, fallback: str, sample_started_at: float) -> tuple[str, str, str]:
    """Resolve the executable while checking the lifetime against PID reuse."""
    try:
        process = psutil.Process(pid)
        with process.oneshot():
            created = process.create_time()
            try:
                executable = process.exe()
            except (psutil.AccessDenied, OSError):
                executable = ""
        if created <= sample_started_at and process.is_running():
            return fallback, executable, f"{pid}:{created}"
    except (psutil.Error, OSError):
        pass
    return fallback, "", f"{pid}:unresolved:{fallback}"


class _MacTrafficCollector:
    """Sample kernel socket accounting without retaining traffic content."""

    def __init__(self) -> None:
        self._previous: dict[str, _NettopProcess] = {}
        self._active: dict[str, float] = {}
        self._last_sample: float | None = None

    def sample(self) -> TrafficSnapshot:
        started = time.monotonic()
        started_at = time.time()
        result = subprocess.run(
            _NETTOP, capture_output=True, encoding="utf-8", errors="replace",
            timeout=_NETTOP_TIMEOUT, env={**os.environ, "LC_ALL": "C"},
        )
        if result.returncode:
            if "not permitted" in result.stderr.lower() or "denied" in result.stderr.lower():
                raise PermissionError("nettop could not read network accounting")
            raise OSError(f"nettop exited with status {result.returncode}")
        entries = parse_nettop_sample(result.stdout)
        now = (started + time.monotonic()) / 2
        last_sample, self._last_sample = self._last_sample, now
        previous, self._previous = self._previous, {}
        elapsed = max(now - last_sample, 0.001) if last_sample is not None else 1.0
        processes = []
        for pid, entry in entries.items():
            name, executable, identity = _mac_process(pid, entry.name, started_at)
            self._previous[identity] = entry
            old = previous.get(identity)
            if old is None or old.name != entry.name:
                continue
            change = entry.counters.delta(old.counters)
            if change is None:
                self._active.pop(identity, None)
                continue
            if change.total:
                self._active[identity] = now
            if now - self._active.get(identity, float("-inf")) >= _RECENT_ACTIVITY_SECONDS:
                continue
            details = self._details(entry, old, elapsed)
            processes.append(ProcessTraffic(
                pid, name, executable, identity, change.sent / elapsed,
                change.received / elapsed, details,
            ))
        self._active = {
            identity: seen for identity, seen in self._active.items()
            if identity in self._previous and now - seen < _RECENT_ACTIVITY_SECONDS
        }
        return TrafficSnapshot(
            _sorted_processes(processes),
            "ready" if last_sample is not None else "warming_up",
        )

    @staticmethod
    def _details(entry: _NettopProcess, old: _NettopProcess, elapsed: float) -> tuple[TrafficDetail, ...]:
        details = []
        for key, (label, counters) in entry.connections.items():
            previous = old.connections.get(key)
            if previous is None:
                change = _ZERO if counters.total == 0 else None
            else:
                change = counters.delta(previous[1])
            details.append(TrafficDetail(
                key, label, "connection",
                change.sent / elapsed if change is not None else None,
                change.received / elapsed if change is not None else None,
            ))
        return _sorted_details(details)

    def close(self) -> None:
        self._previous.clear()
        self._active.clear()
        self._last_sample = None


def _sorted_processes(processes: list[ProcessTraffic]) -> tuple[ProcessTraffic, ...]:
    return tuple(sorted(processes, key=lambda row: (
        -(row.upload_bps + row.download_bps), row.name.casefold(), row.pid,
    )))


def _sorted_details(details: list[TrafficDetail]) -> tuple[TrafficDetail, ...]:
    return tuple(sorted(details, key=lambda row: (
        -((row.upload_bps or 0) + (row.download_bps or 0)), row.label, row.key,
    )))


class TrafficCollector:
    """Own per-platform collection state on the calling sampling thread."""

    def __init__(self) -> None:
        self._backend = None
        self._status = "warming_up"

    def sample(self) -> TrafficSnapshot:
        if self._status != "warming_up":
            return TrafficSnapshot(status=self._status)
        try:
            if self._backend is None:
                if sys.platform == "darwin":
                    self._backend = _MacTrafficCollector()
                elif sys.platform == "win32":
                    from .windows_traffic import WindowsTrafficCollector
                    self._backend = WindowsTrafficCollector()
                else:
                    return TrafficSnapshot(status="unavailable")
            return self._backend.sample()
        except (FileNotFoundError, NotImplementedError):
            self._status = "unavailable"
        except PermissionError:
            self._status = "permission_required"
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, csv.Error) as exc:
            logging.warning("Process traffic collection failed: %s", exc)
            if sys.platform == "darwin":
                self.close()
                return TrafficSnapshot(status="failed")
            self._status = "failed"
        return TrafficSnapshot(status=self._status)

    def reset(self) -> None:
        """Clear previous readings and let the next sample restart collection."""
        self.close()
        self._status = "warming_up"

    def close(self) -> None:
        if self._backend is not None:
            self._backend.close()
            self._backend = None
