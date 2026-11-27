"""Windows ETW TCP/UDP accounting. Adapted from JobsAppTrafficMonitor. Created by Jobs."""
from __future__ import annotations

import ctypes as ct
import ipaddress
import ntpath
import struct
import sys
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field

from .traffic import (
    _RECENT_ACTIVITY_SECONDS,
    _ZERO,
    _Bytes,
    _sorted_details,
    _sorted_processes,
    ProcessTraffic,
    TrafficDetail,
    TrafficSnapshot,
)

TCP_GUID = uuid.UUID("9a280ac0-c8e0-11d1-84e2-00c04fb998a2").bytes_le
UDP_GUID = uuid.UUID("bf3a50c5-a9c9-4988-a005-2df0b7c80f80").bytes_le
SESSION_NAME = "JobsSystemMonitor.Network"
U16, U32, U64 = ct.c_uint16, ct.c_uint32, ct.c_uint64
FILETIME_EPOCH = 116444736000000000
_Flow = tuple[str, tuple[bytes, int], tuple[bytes, int]]


@dataclass(frozen=True, slots=True)
class _ProcessIdentity:
    name: str
    executable: str
    created: int
    observed_until: int


def _filetime_now() -> int:
    """与 ProcessTrace 默认转换后的事件时间、GetProcessTimes 使用同一时间基准。"""
    return time.time_ns() // 100 + FILETIME_EPOCH


class _Wnode(ct.Structure):
    _fields_ = [("BufferSize", U32), ("ProviderId", U32), ("HistoricalContext", U64),
                ("TimeStamp", U64), ("Guid", ct.c_ubyte * 16), ("ClientContext", U32),
                ("Flags", U32)]


class _Properties(ct.Structure):
    _fields_ = [("Wnode", _Wnode)] + [(name, U32) for name in (
        "BufferSize", "MinimumBuffers", "MaximumBuffers", "MaximumFileSize", "LogFileMode",
        "FlushTimer", "EnableFlags", "AgeLimit", "NumberOfBuffers", "FreeBuffers", "EventsLost",
        "BuffersWritten", "LogBuffersLost", "RealTimeBuffersLost",
    )] + [("LoggerThreadId", ct.c_void_p), ("LogFileNameOffset", U32), ("LoggerNameOffset", U32)]


class _Descriptor(ct.Structure):
    _fields_ = [("Id", U16), ("Version", ct.c_ubyte), ("Channel", ct.c_ubyte),
                ("Level", ct.c_ubyte), ("Opcode", ct.c_ubyte), ("Task", U16), ("Keyword", U64)]


class _Header(ct.Structure):
    _fields_ = [("Size", U16), ("HeaderType", U16), ("Flags", U16), ("EventProperty", U16),
                ("ThreadId", U32), ("ProcessId", U32), ("TimeStamp", U64),
                ("ProviderId", ct.c_ubyte * 16), ("EventDescriptor", _Descriptor),
                ("ProcessorTime", U64), ("ActivityId", ct.c_ubyte * 16)]


class _Record(ct.Structure):
    _fields_ = [("EventHeader", _Header), ("BufferContext", U32),
                ("ExtendedDataCount", U16), ("UserDataLength", U16),
                ("ExtendedData", ct.c_void_p), ("UserData", ct.c_void_p),
                ("UserContext", ct.c_void_p)]


class _Logfile(ct.Structure):
    # Win64 EVENT_TRACE (88) / TRACE_LOGFILE_HEADER (280) 只作 OpenTrace 输出区。
    # 保留完整 ABI 空间；本项目从 EVENT_RECORD 读取事件，不能缩短这两个结构。
    _fields_ = [("LogFileName", ct.c_wchar_p), ("LoggerName", ct.c_wchar_p),
                ("CurrentTime", U64), ("BuffersRead", U32), ("ProcessTraceMode", U32),
                ("CurrentEvent", ct.c_ubyte * 88), ("LogfileHeader", ct.c_ubyte * 280),
                ("BufferCallback", ct.c_void_p), ("BufferSize", U32), ("Filled", U32),
                ("EventsLost", U32), ("EventRecordCallback", ct.c_void_p),
                ("IsKernelTrace", U32), ("Context", ct.c_void_p)]


@dataclass(frozen=True, slots=True)
class _NetworkEvent:
    pid: int
    received: bool
    size: int
    flow: _Flow | None = None


def decode_network_event(provider: bytes, version: int, opcode: int,
                         payload: bytes) -> _NetworkEvent | None:
    """Decode the payload PID, size and endpoints for v2 TCP/UDP send and receive."""
    if provider not in (TCP_GUID, UDP_GUID) or version != 2 or opcode not in (10, 11, 26, 27):
        return None
    if len(payload) < 8:
        return None
    pid, size = struct.unpack_from("<II", payload)
    if not pid or pid == 0xFFFFFFFF or not size:
        return None
    received = opcode in (11, 27)
    ip_size = 16 if opcode in (26, 27) else 4
    ports = 8 + ip_size * 2
    flow = None
    if len(payload) >= ports + 4:
        dest_port, source_port = struct.unpack_from("!HH", payload, ports)
        first, second = sorted(((payload[8:8 + ip_size], dest_port),
                                (payload[8 + ip_size:ports], source_port)))
        flow = ("TCP" if provider == TCP_GUID else "UDP", first, second)
    return _NetworkEvent(pid, received, size, flow)


def _flow_label(flow: _Flow) -> str:
    """Format the two endpoints without inferring which thread called Winsock."""
    protocol, first, second = flow
    endpoints = []
    for packed_address, port in (first, second):
        host = ipaddress.ip_address(packed_address)
        endpoints.append(f"[{host}]:{port}" if host.version == 6 else f"{host}:{port}")
    return f"{protocol} {endpoints[0]} ↔ {endpoints[1]}"


def _etw_error(operation: str, code: int) -> OSError:
    """把常见原生权限/会话错误转换为可操作提示。"""
    if code in (5, 1314):
        return PermissionError(code, f"{operation}: ETW access denied ({code})")
    return OSError(code, f"{operation}: {SESSION_NAME} error {code}")


class _EtwSession:
    """只创建/停止本应用命名会话；不接管 NT Kernel Logger，不写 ETL。"""
    def __init__(self, consume) -> None:
        if sys.platform != "win32" or ct.sizeof(ct.c_void_p) != 8:
            raise NotImplementedError("ETW traffic requires 64-bit Windows")
        self._dll = ct.WinDLL("advapi32", use_last_error=True)
        for name, arguments, result in (
            ("StartTraceW", [ct.POINTER(U64), ct.c_wchar_p, ct.c_void_p], U32),
            ("ControlTraceW", [U64, ct.c_wchar_p, ct.c_void_p, U32], U32),
            ("OpenTraceW", [ct.POINTER(_Logfile)], U64),
            ("ProcessTrace", [ct.POINTER(U64), U32, ct.c_void_p, ct.c_void_p], U32),
            ("CloseTrace", [U64], U32),
        ):
            function = getattr(self._dll, name)
            function.argtypes, function.restype = arguments, result
        self._consume = consume
        self._controller = U64()
        self._consumer: int | None = None
        self._buffer = ct.create_string_buffer(ct.sizeof(_Properties) + 2048)
        self._properties = _Properties.from_buffer(self._buffer)
        self._properties.Wnode.BufferSize = ct.sizeof(self._buffer)
        self._properties.Wnode.Flags = 0x00020000  # WNODE_FLAG_TRACED_GUID
        self._properties.Wnode.ClientContext = 1  # QPC
        self._properties.LogFileMode = 0x02000100  # SYSTEM_LOGGER | REAL_TIME
        self._properties.EnableFlags = 0x10010000  # NETWORK_TCPIP | NO_SYSCONFIG
        self._properties.BufferSize = 64
        self._properties.MinimumBuffers = 4
        self._properties.MaximumBuffers = 64
        self._properties.FlushTimer = 1
        self._properties.LoggerNameOffset = ct.sizeof(_Properties)
        callback_type = ct.WINFUNCTYPE(None, ct.POINTER(_Record))
        self._callback = callback_type(self._on_event)
        self._logfile = _Logfile()
        self._logfile.LoggerName = SESSION_NAME
        self._logfile.ProcessTraceMode = 0x10000100  # EVENT_RECORD | REAL_TIME
        self._logfile.EventRecordCallback = ct.cast(self._callback, ct.c_void_p)

    def _on_event(self, pointer) -> None:
        """回调只复制 PID/计数，进程查询放在快照线程，避免阻塞 ETW。"""
        event = pointer.contents
        header = event.EventHeader
        provider = bytes(header.ProviderId)
        if provider not in (TCP_GUID, UDP_GUID) or not event.UserData or event.UserDataLength < 8:
            return
        # Only the byte count and endpoints are copied. The ETW header TID may
        # be a kernel logging thread, so it is deliberately not used for attribution.
        data = ct.string_at(event.UserData, min(event.UserDataLength, 44))
        parsed = decode_network_event(provider, header.EventDescriptor.Version,
                                      header.EventDescriptor.Opcode, data)
        if parsed is not None:
            self._consume(parsed, header.TimeStamp)

    def open(self) -> None:
        """同步报告权限失败；OpenTrace 失败时撤回刚创建的会话。"""
        code = self._dll.StartTraceW(ct.byref(self._controller), SESSION_NAME, self._buffer)
        if code:
            self._controller.value = 0
            raise _etw_error("StartTraceW", code)
        try:
            handle = self._dll.OpenTraceW(ct.byref(self._logfile))
            if handle == 0xFFFFFFFFFFFFFFFF:
                raise _etw_error("OpenTraceW", ct.get_last_error())
            self._consumer = handle
        except BaseException as error:
            try:
                self.close()
            except OSError as cleanup_error:
                raise OSError(f"{error}; ETW cleanup failed: {cleanup_error}") from error
            raise

    def process(self) -> None:
        """后台消费，非正常退出反馈给 GUI/终端。"""
        handle = U64(self._consumer)
        code = self._dll.ProcessTrace(ct.byref(handle), 1, None, None)
        if code not in (0, 1223):
            raise _etw_error("ProcessTrace", code)

    def check(self) -> None:
        """丢事件代表计数不完整，不能静默展示为精确流量。"""
        code = self._dll.ControlTraceW(self._controller, None, self._buffer, 0)
        if code:
            raise _etw_error("ControlTraceW(query)", code)
        if self._properties.EventsLost or self._properties.RealTimeBuffersLost:
            raise OSError("ETW 缓冲区丢失事件，当前计数不完整；请重新加载采集。")

    def close(self) -> None:
        """只停止自身 controller；失败保留句柄以便再次清理。"""
        error = None
        if self._controller.value:
            code = self._dll.ControlTraceW(self._controller, None, self._buffer, 1)
            if code not in (0, 4201):
                error = _etw_error("ControlTraceW(stop)", code)
            else:
                self._controller.value = 0
        if self._consumer is not None:
            code = self._dll.CloseTrace(self._consumer)
            if code not in (0, 7007):
                error = error or _etw_error("CloseTrace", code)
            else:
                self._consumer = None
        if error:
            raise error


def resolve_windows_process(pid: int) -> _ProcessIdentity | None:
    """从同一进程句柄读取创建时间/EXE，避免 PID 复用时把旧流量归新程序。"""
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes, kernel.OpenProcess.restype = [U32, ct.c_int, U32], ct.c_void_p
    kernel.QueryFullProcessImageNameW.argtypes = [ct.c_void_p, U32, ct.c_wchar_p, ct.POINTER(U32)]
    kernel.QueryFullProcessImageNameW.restype = ct.c_int
    kernel.GetProcessTimes.argtypes = [ct.c_void_p] + [ct.POINTER(U64)] * 4
    kernel.GetProcessTimes.restype = ct.c_int
    kernel.GetExitCodeProcess.argtypes = [ct.c_void_p, ct.POINTER(U32)]
    kernel.GetExitCodeProcess.restype = ct.c_int
    kernel.CloseHandle.argtypes, kernel.CloseHandle.restype = [ct.c_void_p], ct.c_int
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    path = None
    try:
        created, exited, kernel_time, user_time = U64(), U64(), U64(), U64()
        if not kernel.GetProcessTimes(handle, ct.byref(created), ct.byref(exited),
                                      ct.byref(kernel_time), ct.byref(user_time)) or not created.value:
            return None
        exit_code = U32()
        if not kernel.GetExitCodeProcess(handle, ct.byref(exit_code)):
            return None
        if exit_code.value != 259:  # STILL_ACTIVE；运行中 GetProcessTimes 的退出时间未定义。
            if not kernel.GetProcessTimes(handle, ct.byref(created), ct.byref(exited),
                                          ct.byref(kernel_time), ct.byref(user_time)) or not exited.value:
                return None
            observed_until = exited.value
        else:
            observed_until = _filetime_now()
        buffer, length = ct.create_unicode_buffer(32768), U32(32768)
        if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ct.byref(length)):
            path = buffer.value
    finally:
        kernel.CloseHandle(handle)
    name = ntpath.basename(path) if path else ""
    return _ProcessIdentity(name, path or "", created.value, observed_until)


@dataclass(slots=True)
class _ActiveProcess:
    last_activity: float
    process: _ProcessIdentity | None
    flows: dict[_Flow, float] = field(default_factory=dict)


class WindowsTrafficCollector:
    """Collect recent bytes from our own real-time ETW session."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stopping = threading.Event()
        self._pending: deque[tuple[_NetworkEvent, int]] = deque()
        self._error: Exception | None = None
        self._session = _EtwSession(self._consume)
        self._thread: threading.Thread | None = None
        self._last_sample = 0.0
        self._active: dict[tuple[int, int], _ActiveProcess] = {}

    def _consume(self, event: _NetworkEvent, event_time: int) -> None:
        """Keep the native consumer responsive and signal when the queue misses events."""
        with self._lock:
            if len(self._pending) >= 100_000:
                self._error = OSError("ETW processing queue overflow")
                return
            self._pending.append((event, event_time))

    def _process(self) -> None:
        """Record an unexpected termination for the polling thread."""
        try:
            self._session.process()
            error = OSError("ETW event consumer stopped")
        except OSError as exc:
            error = exc
        if not self._stopping.is_set():
            with self._lock:
                self._error = error

    def sample(self) -> TrafficSnapshot:
        if self._thread is None:
            self._session.open()
            self._last_sample = time.monotonic()
            thread = threading.Thread(target=self._process, name="system-monitor-etw", daemon=True)
            try:
                thread.start()
            except RuntimeError:
                self._session.close()
                raise
            self._thread = thread
            return TrafficSnapshot()
        self._session.check()
        with self._lock:
            if self._error is not None:
                raise self._error
            pending, self._pending = self._pending, deque()
            now = time.monotonic()
        elapsed, self._last_sample = max(now - self._last_sample, 0.001), now
        return TrafficSnapshot(self._collect_rows(pending, now, elapsed), "ready")

    def _collect_rows(
        self, pending: deque[tuple[_NetworkEvent, int]], now: float, elapsed: float,
    ) -> tuple[ProcessTraffic, ...]:
        """Use ETW event times to prevent a recycled PID inheriting another EXE's traffic."""
        lifetime_by_pid: dict[int, dict[int, _ProcessIdentity]] = {}
        for (pid, created), item in self._active.items():
            if item.process is not None:
                lifetime_by_pid.setdefault(pid, {})[created] = item.process
        for pid in {event.pid for event, _ in pending}:
            process = resolve_windows_process(pid)
            if process is not None:
                lifetime_by_pid.setdefault(pid, {})[process.created] = process

        totals: dict[tuple[int, int], _Bytes] = {}
        connections: dict[tuple[int, int], dict[_Flow, _Bytes]] = {}
        for event, event_time in pending:
            candidates = [
                candidate for candidate in lifetime_by_pid.get(event.pid, {}).values()
                if candidate.created <= event_time <= candidate.observed_until
            ]
            process = candidates[0] if len(candidates) == 1 else None
            key = (event.pid, process.created if process is not None else 0)
            item = self._active.get(key)
            if item is None:
                item = _ActiveProcess(now, process)
                self._active[key] = item
            item.last_activity = now
            if process is not None and (item.process is None or process.executable):
                item.process = process
            change = _Bytes(event.size, 0) if event.received else _Bytes(0, event.size)
            totals[key] = totals.get(key, _ZERO) + change
            if event.flow is not None:
                item.flows[event.flow] = now
                flows = connections.setdefault(key, {})
                # Formatting happens once for each flow per sample, below.
                flows[event.flow] = flows.get(event.flow, _ZERO) + change

        rows = []
        self._active = {
            key: item for key, item in self._active.items()
            if now - item.last_activity < _RECENT_ACTIVITY_SECONDS
        }
        for key, item in self._active.items():
            pid, created = key
            process = item.process
            change = totals.get(key, _ZERO)
            details = []
            item.flows = {
                flow: seen for flow, seen in item.flows.items()
                if now - seen < _RECENT_ACTIVITY_SECONDS
            }
            changes_by_flow = connections.get(key, {})
            for flow in item.flows:
                flow_bytes = changes_by_flow.get(flow, _ZERO)
                label = _flow_label(flow)
                details.append(TrafficDetail(
                    label, label, "connection", flow_bytes.sent / elapsed,
                    flow_bytes.received / elapsed,
                ))
            rows.append(ProcessTraffic(
                pid, process.name if process is not None else "",
                process.executable if process is not None else "", f"{pid}:{created}",
                change.sent / elapsed, change.received / elapsed, _sorted_details(details),
            ))
        return _sorted_processes(rows)

    def close(self) -> None:
        """Stop only this application's session and join its consumer."""
        self._stopping.set()
        try:
            self._session.close()
        finally:
            if self._thread is not None:
                self._thread.join(timeout=3)
                if not self._thread.is_alive():
                    self._thread = None
        if self._thread is not None:
            raise OSError("ETW event consumer has not exited")
