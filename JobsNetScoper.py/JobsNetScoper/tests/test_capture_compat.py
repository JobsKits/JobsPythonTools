"""Exercise the installed Scapy lifecycle without opening capture sockets.

Only AsyncSniffer._run is replaced.  Its real constructor, worker wrapper,
start(), stop() and join() remain active, so API changes are not hidden by a
fully mocked sniffer.
"""

import threading
import time
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from netscope.passive import CapturePermissionRequired, CaptureUnavailable, capture

try:
    from scapy.config import conf

    # Importing sendrecv normally discovers the host's route table.  A supplied
    # route object skips that unrelated I/O while leaving AsyncSniffer intact.
    with patch.object(conf, "route", SimpleNamespace(routes=[])), patch(
        "socket.socket.__init__", side_effect=AssertionError("compatibility tests must not open sockets")
    ):
        from scapy.sendrecv import AsyncSniffer
except ImportError:
    AsyncSniffer = None


INTERFACE = {"name": "Ethernet", "ipv4": "192.168.10.20", "prefixlen": 24, "index": 7}


@unittest.skipIf(AsyncSniffer is None, "Scapy is not installed")
class InstalledScapyCaptureTests(unittest.TestCase):
    def setUp(self):
        preflight = patch("netscope.passive.check_capture_access", return_value=SimpleNamespace(status="ready"))
        preflight.start()
        self.addCleanup(preflight.stop)
        self.instances = []
        self.release = threading.Event()
        self.stop_called = threading.Event()
        self.ready = threading.Event()

    @contextmanager
    def backend(self, worker):
        def construct(**kwargs):
            sniffer = AsyncSniffer(**kwargs)
            self.instances.append(sniffer)
            return sniffer

        def run(sniffer, **kwargs):
            worker(sniffer, **kwargs)

        device = SimpleNamespace(name="Ethernet", ip="192.168.10.20", ips={}, index=7)
        scapy = SimpleNamespace(
            conf=SimpleNamespace(ifaces={7: device}),
            AsyncSniffer=construct,
            Ether="Ether",
            IP="IP",
            IPv6="IPv6",
        )
        try:
            with patch("netscope.passive._load_scapy", return_value=scapy), patch.object(AsyncSniffer, "_run", run), patch(
                "socket.socket.__init__", side_effect=AssertionError("compatibility tests must not open sockets")
            ):
                yield
        finally:
            # A failing assertion must not leave even a synthetic worker behind.
            self.release.set()
            for sniffer in self.instances:
                if sniffer.thread is not None and sniffer.thread.ident is not None:
                    sniffer.thread.join(timeout=1)
                    self.assertFalse(sniffer.thread.is_alive())

    def activate(self, sniffer, kwargs, *, stop_wakes_worker=True):
        sniffer.running = True
        sniffer.continue_sniff = True

        def stop():
            sniffer.continue_sniff = False
            self.stop_called.set()
            if stop_wakes_worker:
                self.release.set()

        sniffer.stop_cb = stop
        kwargs["started_callback"]()
        self.ready.set()

    def idle_worker(self, sniffer, **kwargs):
        self.activate(sniffer, kwargs)
        self.release.wait(5)
        sniffer.running = False

    def test_idle_capture_stops_at_deadline_without_user_cancellation(self):
        cancellation = threading.Event()
        started = time.monotonic()
        with self.backend(self.idle_worker):
            result = capture(INTERFACE, seconds=1, stop_event=cancellation)
            elapsed = time.monotonic() - started
            self.assertTrue(self.stop_called.is_set())
            self.assertFalse(self.instances[0].thread.is_alive())
        self.assertGreaterEqual(elapsed, 0.9)
        self.assertLess(elapsed, 2.5)
        self.assertFalse(cancellation.is_set())
        self.assertFalse(result["cancelled"])
        self.assertEqual(0, result["packet_count"])
        self.assertEqual("live", result["source"])
        self.assertFalse(result["truncated"])
        self.assertFalse(self.instances[0].kwargs["store"])
        self.assertFalse(self.instances[0].kwargs["promisc"])

    def test_cancellation_wakes_an_idle_worker(self):
        cancellation = threading.Event()
        timer = threading.Timer(0.05, cancellation.set)

        def worker(sniffer, **kwargs):
            self.activate(sniffer, kwargs)
            timer.start()
            self.release.wait(5)
            sniffer.running = False

        started = time.monotonic()
        try:
            with self.backend(worker):
                result = capture(INTERFACE, seconds=30, stop_event=cancellation)
                self.assertTrue(self.stop_called.is_set())
                self.assertFalse(self.instances[0].thread.is_alive())
        finally:
            timer.cancel()
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertTrue(result["cancelled"])

    def test_worker_failure_before_ready_preserves_the_original_error(self):
        failure = ValueError("synthetic unsupported capture argument")

        def worker(sniffer, **kwargs):
            raise failure

        with self.backend(worker), self.assertRaises(CaptureUnavailable) as caught:
            capture(INTERFACE, seconds=30)
        self.assertIs(failure, caught.exception.__cause__)
        self.assertIn("ValueError: synthetic unsupported capture argument", str(caught.exception))
        self.assertNotIn("权限", str(caught.exception))
        self.assertNotIn("Npcap", str(caught.exception))

    def test_real_scapy_wrapper_for_bpf_denial_is_actionable(self):
        from scapy.error import Scapy_Exception

        failure = Scapy_Exception("Permission denied: could not open /dev/bpf0. "
                                  "Make sure to be running Scapy as root ! (sudo)")

        def worker(sniffer, **kwargs):
            raise failure

        with self.backend(worker), self.assertRaises(CapturePermissionRequired) as caught:
            capture(INTERFACE, seconds=30)
        self.assertIs(failure, caught.exception.__cause__)
        self.assertEqual("macos", caught.exception.access.platform)
        self.assertEqual("/dev/bpf0", caught.exception.access.device)
        self.assertTrue(caught.exception.access.can_repair)
        self.assertIn("读写权限", str(caught.exception))

    def test_worker_failure_during_shutdown_is_forwarded(self):
        cancellation = threading.Event()
        failure = RuntimeError("synthetic worker shutdown failure")

        def worker(sniffer, **kwargs):
            self.activate(sniffer, kwargs)
            cancellation.set()
            self.release.wait(5)
            sniffer.running = False
            raise failure

        with self.backend(worker), self.assertRaises(CaptureUnavailable) as caught:
            capture(INTERFACE, seconds=30, stop_event=cancellation)
        self.assertIs(failure, caught.exception.__cause__)
        self.assertIn(str(failure), str(caught.exception))

    def test_shutdown_is_bounded_when_driver_ignores_stop(self):
        cancellation = threading.Event()

        def worker(sniffer, **kwargs):
            self.activate(sniffer, kwargs, stop_wakes_worker=False)
            cancellation.set()
            self.release.wait(5)
            sniffer.running = False

        started = time.monotonic()
        with self.backend(worker), patch("netscope.passive._CAPTURE_SHUTDOWN_SECONDS", 0.15):
            with self.assertRaisesRegex(CaptureUnavailable, "未及时停止"):
                capture(INTERFACE, seconds=30, stop_event=cancellation)
            self.assertTrue(self.stop_called.is_set())
            self.assertLess(time.monotonic() - started, 1)

    def test_cancellation_during_stalled_initialization_is_bounded(self):
        cancellation = threading.Event()

        def worker(sniffer, **kwargs):
            sniffer.running = True
            cancellation.set()
            self.release.wait(5)
            sniffer.running = False

        started = time.monotonic()
        with self.backend(worker), patch("netscope.passive._CAPTURE_SHUTDOWN_SECONDS", 0.15):
            with self.assertRaisesRegex(CaptureUnavailable, "未及时停止"):
                capture(INTERFACE, seconds=30, stop_event=cancellation)
            self.assertFalse(self.ready.is_set())
            self.assertFalse(self.stop_called.is_set())
            self.assertLess(time.monotonic() - started, 1)

    def test_live_packet_budget_remains_bounded(self):
        def worker(sniffer, **kwargs):
            self.activate(sniffer, kwargs)
            packet = SimpleNamespace(getlayer=lambda layer: None)
            for _ in range(kwargs["count"] + 5):
                kwargs["prn"](packet)
            sniffer.running = False

        with self.backend(worker):
            result = capture(INTERFACE, seconds=30, packet_limit=3)
        self.assertEqual(3, result["packet_count"])
        self.assertTrue(result["truncated"])
        self.assertFalse(result["cancelled"])
        self.assertTrue(any("报文数量上限" in warning for warning in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
