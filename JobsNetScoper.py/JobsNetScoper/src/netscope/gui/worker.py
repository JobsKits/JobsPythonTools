"""Qt bridge for cancellation-aware pure-Python network jobs."""

from __future__ import annotations

import threading
import traceback

from PySide6.QtCore import QThread, Signal

from .service import run_job


class JobThread(QThread):
    """Keep blocking network/configuration work off the GUI event loop."""

    event = Signal(dict)
    result_ready = Signal(dict)
    failed = Signal(str, str, dict)

    def __init__(self, request: dict, parent=None):
        super().__init__(parent)
        self.request = dict(request)
        self.stop_event = threading.Event()

    def cancel(self):
        """Request cooperative stopping without terminating a thread or driver."""
        self.stop_event.set()

    def run(self):
        """Forward structured progress and a single terminal result to Qt."""
        try:
            if self.request.get("kind") == "repair-capture":
                from ..capture_permissions import repair_macos_bpf_access
                result = {"kind": "repair-capture", "capture_repair": repair_macos_bpf_access().as_dict()}
            else:
                result = run_job(self.request, self.event.emit, self.stop_event)
            self.result_ready.emit(result)
        except Exception as exc:
            access = exc.access.as_dict() if getattr(exc, "code", "") == "capture_permission_required" else {}
            self.failed.emit(str(exc), traceback.format_exc(), access)
