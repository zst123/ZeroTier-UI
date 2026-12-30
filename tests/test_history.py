from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from zerotier_ui.history import HistoryStore

NWID_A = "af78bf943682f580"
NWID_B = "35c192ce9b355de3"


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "history.json"
        self.store = HistoryStore(self.path, import_legacy=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_and_reload_persists_entries(self):
        self.store.record_join(NWID_A, "alpha")
        self.store.record_join(NWID_B, "beta")
        loaded = HistoryStore(self.path, import_legacy=False)
        self.assertEqual(loaded.entries[NWID_A]["name"], "alpha")
        self.assertEqual(loaded.entries[NWID_B]["name"], "beta")

    def test_update_names_and_remove(self):
        self.store.record_join(NWID_A)
        self.store.update_names([{"id": NWID_A, "name": "updated-name"}])
        self.assertEqual(self.store.entries[NWID_A]["name"], "updated-name")
        self.store.remove(NWID_A)
        self.assertEqual(self.store.entries, {})

    def test_sorted_items_most_recent_first(self):
        self.store.entries[NWID_A] = {"name": "old", "join_date": "2025-01-01 10:00"}
        self.store.entries[NWID_B] = {"name": "new", "join_date": "2026-01-01 10:00"}
        keys = [k for k, _ in self.store.sorted_items()]
        self.assertEqual(keys, [NWID_B, NWID_A])

    def test_imports_legacy_history_when_no_own_file(self):
        legacy = Path(self.tmp.name) / "legacy.json"
        legacy.write_text(json.dumps({NWID_A: {"name": "legacy_net", "join_date": "2024-05-01 09:00"}}))
        with patch("zerotier_ui.history.legacy_history_path", return_value=legacy):
            store = HistoryStore(Path(self.tmp.name) / "new.json", import_legacy=True)
        self.assertIn(NWID_A, store.entries)
        self.assertEqual(store.entries[NWID_A]["name"], "legacy_net")


if __name__ == "__main__":
    unittest.main()
