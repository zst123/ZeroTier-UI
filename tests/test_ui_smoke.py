from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

from zerotier_ui.backend import DemoBackend
from zerotier_ui.dialogs import JoinDialog, PeerPathsDialog
from zerotier_ui.history import HistoryStore
from zerotier_ui.main_window import MainWindow
from zerotier_ui.theme import palette


class UISmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._settings_tmp = tempfile.TemporaryDirectory()
        QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, cls._settings_tmp.name)
        cls.app = QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        cls._settings_tmp.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.backend = DemoBackend()
        self.history = HistoryStore(Path(self.tmp.name) / "history.json", import_legacy=False)
        self.window = MainWindow(self.backend, self.history, theme_name="dark", demo=True)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.tmp.cleanup()

    def test_initial_snapshot_renders_cards_and_peers(self):
        self.assertEqual(len(self.window.cards), 4)
        self.assertIsNotNone(self.window.selected_nwid)
        self.assertEqual(self.window.peers_table.rowCount(), 5)
        self.assertEqual(self.window.peers_table.columnCount(), 6)
        ips = {
            self.window.peers_table.item(r, 0).text(): self.window.peers_table.item(r, 1).text()
            for r in range(self.window.peers_table.rowCount())
        }
        self.assertEqual(ips["cafefe01"], "103.195.103.66")
        self.assertEqual(ips["b1049ce822"], "—")

    def test_theme_switch_preserves_snapshot(self):
        self.window._toggle_theme()
        self.assertEqual(self.window.theme_name, "light")
        self.assertEqual(len(self.window.cards), 4)
        self.assertIsNotNone(self.window.selected_nwid)

    def test_search_and_filter_reduce_cards(self):
        self.window.net_search.setText("dreamy")
        self.assertEqual(len(self.window._filtered_networks()), 1)
        self.window.net_search.setText("")
        self.window.net_filter.setCurrentIndex(2)  # Issues
        self.assertEqual(len(self.window._filtered_networks()), 1)

    def test_join_dialog_validation_and_default_route(self):
        dlg = JoinDialog(palette("dark"), [], set(), self.window)
        self.assertFalse(dlg.join_btn.isEnabled())
        dlg.entry.setText("8056c2e21c000001")
        self.assertTrue(dlg.join_btn.isEnabled())
        self.assertEqual(dlg.network_id(), "8056c2e21c000001")
        dlg.default_check.setChecked(True)
        self.assertTrue(dlg.use_default_route())
        dlg.close()
        dlg.deleteLater()

    def test_interface_up_down_buttons_reflect_state_and_queue_refresh(self):
        detail = self.window.detail
        self.assertIsNotNone(detail.up_btn)
        self.assertIsNotNone(detail.down_btn)
        self.assertTrue(bool(detail.up_btn.property("active")))
        self.assertFalse(bool(detail.down_btn.property("active")))

        self.window.backend.set_interface("zt4h2b7xka", False)
        self.window.snapshot["interfaces"]["zt4h2b7xka"]["state"] = "DOWN"
        self.window._refresh_detail()
        self.assertFalse(bool(detail.up_btn.property("active")))
        self.assertTrue(bool(detail.down_btn.property("active")))

        self.window._refreshing = True
        self.window.refresh()
        self.assertTrue(self.window._refresh_queued)
        self.window._refreshing = False

    def test_central_tab_loads_demo_devices(self):
        from PyQt6.QtCore import QEventLoop, QTimer

        self.assertEqual(len(self.window.nav_buttons), 3)
        self.window._switch_page(2)
        loop = QEventLoop()

        def check_done():
            cp = self.window.central_page
            if cp.devices_table.rowCount() > 0:
                loop.quit()

        timer = QTimer(self.window)
        timer.setInterval(30)
        timer.timeout.connect(check_done)
        timer.start()
        QTimer.singleShot(3000, loop.quit)
        loop.exec()
        timer.stop()

        cp = self.window.central_page
        self.assertTrue(cp._networks_loaded)
        self.assertGreater(cp.net_list.count(), 0)
        self.assertGreater(cp.devices_table.rowCount(), 0)
        headers = [cp.devices_table.horizontalHeaderItem(i).text() for i in range(cp.devices_table.columnCount())]
        self.assertIn("Authorized", headers)
        self.assertIn("IP Assignments", headers)
        self.assertEqual(cp.save_btn.text(), "Save && Connect")
        status_item = cp.devices_table.item(0, 3)
        self.assertIn(status_item.text(), ("Online", "Offline"))
        self.assertTrue(status_item.font().bold())

    def test_network_status_indicator_combines_status_and_link(self):
        from zerotier_ui.theme import network_status_indicator

        p = palette("dark")
        label, color = network_status_indicator("OK", "UP", p)
        self.assertEqual((label, color), ("OK", p["success"]))
        label, color = network_status_indicator("OK", "DOWN", p)
        self.assertEqual((label, color), ("OK · Down", p["warning"]))
        label, color = network_status_indicator("ACCESS_DENIED", "UP", p)
        self.assertEqual((label, color), ("Access Denied", p["danger"]))
        label, color = network_status_indicator("REQUESTING_CONFIGURATION", "UP", p)
        self.assertEqual(color, p["warning"])

        # Apply an OK network going down to the rendered card and detail badge.
        cards = list(self.window.cards.values())
        first = cards[0]
        iface = first._iface
        self.window.snapshot["interfaces"][iface]["state"] = "DOWN"
        self.window._render_cards()
        self.window._refresh_detail()
        self.assertIn("Down", self.window.detail.status_badge._text)

    def test_peer_paths_dialog_populates_rows(self):
        peer = self.backend.get_snapshot()["peers"][2]
        dlg = PeerPathsDialog(peer, palette("dark"), self.window)
        self.assertEqual(dlg.table.rowCount(), len(peer["paths"]))
        dlg.close()
        dlg.deleteLater()


if __name__ == "__main__":
    unittest.main()
