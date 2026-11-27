"""Native connection dispatch boundaries; no test opens a real remote target."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPalette
    from PySide6.QtTest import QSignalSpy, QTest
    from PySide6.QtWidgets import QApplication
    from netscope.gui.connections import ConnectionDialog, build_connection_url, open_connection_url
    from netscope.gui.i18n import set_language
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is optional for CLI-only installations")
class ConnectionTargetsTests(unittest.TestCase):
    def test_share_name_is_one_percent_encoded_component(self):
        self.assertEqual(build_connection_url("192.0.2.20"), "smb://192.0.2.20/")
        self.assertEqual(build_connection_url("192.0.2.20", "smb", "Data"), "smb://192.0.2.20/Data")
        self.assertEqual(build_connection_url("192.0.2.20", "smb", "家庭 Data"),
                         "smb://192.0.2.20/%E5%AE%B6%E5%BA%AD%20Data")
        self.assertEqual(build_connection_url("192.0.2.20", "afp", "Photos"), "afp://192.0.2.20/Photos")
        self.assertEqual(build_connection_url("192.0.2.20", "https"), "https://192.0.2.20/")

    def test_ip_cannot_be_a_url_hostname_credential_or_special_address(self):
        for value in ("AirPort.local", "smb://192.0.2.20/Data", "user:pass@192.0.2.20",
                      "192.0.2.20:445", "192.0.2.20/extra", "192.0.2.20\n", "::1",
                      "127.0.0.1", "0.0.0.0", "0.1.2.3", "224.0.0.1", "255.255.255.255", None, 123):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_connection_url(value)

    def test_share_cannot_redirect_to_path_or_contain_credentials(self):
        for value in ("..", ".", "../Data", "Data/extra", "Data\\extra", "user:pass", "user@host",
                      "Data\n", "Data\0", "Data?x=1", "Data*", "a" * 256, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_connection_url("192.0.2.20", "smb", value)

    def test_only_known_protocols_and_web_root_are_accepted(self):
        for value in ("file", "ssh", "javascript", "SMB", None, []):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_connection_url("192.0.2.20", value)
        with self.assertRaises(ValueError):
            build_connection_url("192.0.2.20", "http", "Data")

    def test_dispatch_revalidates_urls_before_any_os_call(self):
        bad = (
            "smb://user:pass@192.0.2.20/Data", "smb://192.0.2.20:445/Data",
            "smb://192.0.2.20/%2Fetc", "smb://192.0.2.20/%2e%2e",
            "smb://192.0.2.20/%0a", "smb://192.0.2.20/%ff", "file://192.0.2.20/Data",
            "https://192.0.2.20/?redirect=evil", "https://192.0.2.20/#fragment",
            "smb://AirPort.local/Data", "smb://192.0.2.20/Data\n",
        )
        with (patch("netscope.gui.connections.QDesktopServices.openUrl") as desktop,
              patch("netscope.gui.connections.os.startfile", create=True) as windows):
            for value in bad:
                with self.subTest(value=value), self.assertRaises(ValueError):
                    open_connection_url(value, system="Darwin")
            desktop.assert_not_called()
            windows.assert_not_called()

    def test_macos_delegates_smb_and_afp_to_native_url_handler(self):
        with patch("netscope.gui.connections.QDesktopServices.openUrl", return_value=True) as desktop:
            for protocol in ("smb", "afp", "http", "https"):
                url = build_connection_url("192.0.2.20", protocol)
                self.assertTrue(open_connection_url(url, system="Darwin"))
                self.assertEqual(desktop.call_args.args[0].toString(), url)

    def test_windows_uses_a_plain_unc_share_and_does_not_handle_passwords(self):
        with (patch("netscope.gui.connections.os.startfile", create=True) as windows,
              patch("netscope.gui.connections.QDesktopServices.openUrl") as desktop):
            self.assertTrue(open_connection_url(build_connection_url("192.0.2.20", "smb", "家庭 Data"), system="Windows"))
            windows.assert_called_once_with("\\\\192.0.2.20\\家庭 Data", "open")
            desktop.assert_not_called()

    def test_missing_handlers_are_failure_and_afp_is_macos_only(self):
        with patch("netscope.gui.connections.QDesktopServices.openUrl", return_value=False):
            self.assertFalse(open_connection_url(build_connection_url("192.0.2.20"), system="Linux"))
        for system in ("Windows", "Linux"):
            with self.subTest(system=system), self.assertRaises(ValueError):
                open_connection_url(build_connection_url("192.0.2.20", "afp"), system=system)


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is optional for CLI-only installations")
class ConnectionDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        set_language("zh_CN")
        self.platform = patch("netscope.gui.connections.platform.system", return_value="Darwin")
        self.platform.start()
        self.dispatch = patch("netscope.gui.connections.open_connection_url", return_value=True)
        self.open = self.dispatch.start()
        self.dialog = ConnectionDialog({"ip": "192.0.2.20", "kind": "device", "hostname": "<b>Network name</b>"})
        self.dialog.show()
        self.app.processEvents()

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()
        self.app.processEvents()
        self.dispatch.stop()
        self.platform.stop()

    def test_opening_and_previewing_never_connects_and_device_name_is_plain(self):
        QTest.qWait(20)
        self.assertEqual(self.dialog.device_title.textFormat(), Qt.TextFormat.PlainText)
        self.assertEqual(self.dialog.device_title.text(), "<b>Network name</b>")
        self.assertEqual(self.dialog.target_view.text(), "smb://192.0.2.20/")
        self.dialog.share_edit.setText("Data")
        self.assertEqual(self.dialog.target_view.text(), "smb://192.0.2.20/Data")
        self.dialog.protocol_combo.setCurrentIndex(self.dialog.protocol_combo.findData("https"))
        self.assertFalse(self.dialog.share_edit.isEnabled())
        self.assertEqual(self.dialog.target_view.text(), "https://192.0.2.20/")
        self.open.assert_not_called()

    def test_frameless_dialog_has_content_title_and_escape_closes(self):
        self.assertTrue(self.dialog.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertEqual(self.dialog.windowModality(), Qt.WindowModality.WindowModal)
        self.assertEqual(self.dialog.dialog_title.text(), "连接设备")
        self.assertEqual(self.dialog.accessibleName(), self.dialog.dialog_title.text())
        self.assertLess(self.dialog.dialog_title.geometry().bottom(), self.dialog.device_title.geometry().top())
        rejected = QSignalSpy(self.dialog.rejected)
        QTest.keyClick(self.dialog, Qt.Key.Key_Escape)
        self.assertEqual(rejected.count(), 1)
        self.open.assert_not_called()

    def test_hardware_claim_and_os_annotation_keep_their_provenance(self):
        self.assertEqual(self.dialog.device_os.text(), "未识别")
        dialog = ConnectionDialog({
            "ip": "192.0.2.20", "kind": "device", "hostname": "synthetic-pc",
            "display_type": "desktop", "os_version": "Windows 11 24H2", "os_version_source": "manual",
            "services": [{"source": "ssdp", "properties": {"model_name": "<b>Fixture model</b>"}}],
        })
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.device_os.text(), "Windows 11 24H2 · 手动标注")
        self.assertEqual(dialog.device_model.text(), "<b>Fixture model</b> · 设备通告 SSDP")
        self.assertEqual(dialog.device_model.textFormat(), Qt.TextFormat.PlainText)

    def test_compact_actions_keep_requested_order_and_readable_text(self):
        close, connect = self.dialog.close_button, self.dialog.connect_button
        self.assertLess(close.geometry().left(), connect.geometry().left())
        self.assertEqual(close.height(), connect.height())
        self.assertGreaterEqual(close.height(), 46)
        self.assertEqual(close.palette().color(QPalette.ColorRole.ButtonText).name(), "#ffffff")
        self.assertLessEqual(self.dialog.buttons.y() - self.dialog.service_note.geometry().bottom(), 18)
        for control in (close, connect, self.dialog.address_view, self.dialog.protocol_combo,
                        self.dialog.share_edit, self.dialog.target_view):
            self.assertEqual(control.font().pixelSize(), 18)
            self.assertEqual(control.visibleRegion().boundingRect(), control.rect())
        self.assertEqual(self.dialog.device_title.font().pixelSize(), 22)
        rejected = QSignalSpy(self.dialog.rejected)
        QTest.mouseClick(close, Qt.MouseButton.LeftButton)
        self.assertEqual(rejected.count(), 1)
        self.open.assert_not_called()

    def test_error_status_fits_then_collapses_without_a_blank_footer(self):
        base_height = self.dialog.height()
        self.assertFalse(self.dialog.status.isVisible())
        self.dialog.share_edit.setText("../Data")
        self.app.processEvents()
        self.assertTrue(self.dialog.status.isVisible())
        self.assertGreater(self.dialog.height(), base_height)
        self.assertEqual(self.dialog.status.visibleRegion().boundingRect(), self.dialog.status.rect())
        self.dialog.share_edit.setText("Data")
        self.app.processEvents()
        self.assertFalse(self.dialog.status.isVisible())
        self.assertEqual(self.dialog.height(), base_height)

    def test_accepted_request_closes_dialog_and_logs_handoff(self):
        events = QSignalSpy(self.dialog.message)
        accepted = QSignalSpy(self.dialog.accepted)
        self.dialog.share_edit.setText("Data")
        QTest.mouseClick(self.dialog.connect_button, Qt.MouseButton.LeftButton)
        self.open.assert_called_once_with("smb://192.0.2.20/Data", system="Darwin")
        self.assertEqual(events.count(), 1)
        self.assertEqual(events.at(0)[0], "INFO")
        self.assertIn("已请求系统打开", events.at(0)[1])
        self.assertIn("实际连接结果以系统窗口为准", events.at(0)[1])
        self.assertEqual(accepted.count(), 1)
        self.assertFalse(self.dialog.isVisible())

    def test_failed_request_keeps_dialog_and_input_for_retry(self):
        events = QSignalSpy(self.dialog.message)
        accepted = QSignalSpy(self.dialog.accepted)
        self.dialog.share_edit.setText("Data")
        self.open.return_value = False
        QTest.mouseClick(self.dialog.connect_button, Qt.MouseButton.LeftButton)
        self.assertEqual(events.at(0)[0], "ERROR")
        self.assertIn("连接请求失败", self.dialog.status.text())
        self.assertTrue(self.dialog.isVisible())
        self.open.side_effect = OSError("native handler unavailable")
        QTest.mouseClick(self.dialog.connect_button, Qt.MouseButton.LeftButton)
        self.assertEqual(events.at(1)[0], "ERROR")
        self.assertIn("native handler unavailable", self.dialog.status.text())
        self.assertTrue(self.dialog.isVisible())
        self.assertEqual(self.dialog.share_edit.text(), "Data")
        self.assertEqual(accepted.count(), 0)
        self.open.side_effect = None
        self.open.return_value = True
        QTest.mouseClick(self.dialog.connect_button, Qt.MouseButton.LeftButton)
        self.assertEqual(accepted.count(), 1)
        self.assertFalse(self.dialog.isVisible())

    def test_invalid_share_disables_action_and_direct_slot_does_not_dispatch(self):
        self.dialog.share_edit.setText("../Data")
        self.assertFalse(self.dialog.connect_button.isEnabled())
        self.assertEqual(self.dialog.target_view.text(), "")
        self.dialog.connect_device()
        self.open.assert_not_called()

    def test_demo_and_logical_nodes_are_blocked_even_if_slot_called(self):
        for values in ({"allow_connection": False}, {}):
            with self.subTest(values=values):
                node = {"ip": "192.0.2.20", "kind": "segment" if not values else "device"}
                dialog = ConnectionDialog(node, **values)
                self.assertFalse(dialog.connect_button.isEnabled())
                self.assertIn("不能用于实际连接", dialog.status.text())
                dialog.connect_device()
                self.open.assert_not_called()
                dialog.deleteLater()

    def test_invalid_ip_and_non_macos_afp_choice(self):
        dialog = ConnectionDialog({"ip": "smb://192.0.2.20/Data", "kind": "device"})
        self.assertFalse(dialog.connect_button.isEnabled())
        dialog.connect_device()
        self.open.assert_not_called()
        dialog.deleteLater()
        with patch("netscope.gui.connections.platform.system", return_value="Linux"):
            dialog = ConnectionDialog({"ip": "192.0.2.20", "kind": "device"})
            self.assertEqual(dialog.protocol_combo.findData("afp"), -1)
            dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
