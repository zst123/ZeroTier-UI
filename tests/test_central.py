from __future__ import annotations

import io
import json
import stat
import tempfile
import unittest
import urllib.error
from pathlib import Path

from zerotier_ui.central import (
    CentralClient,
    CentralError,
    CentralKeyStore,
    format_last_seen,
    member_is_online,
)

NWID = "8056c2e21c000001"


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


class CentralTests(unittest.TestCase):
    def test_key_store_roundtrip_permissions_and_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "central.json"
            store = CentralKeyStore(path)
            self.assertEqual(store.load(), "")
            store.save("secret-token-123")
            self.assertEqual(store.load(), "secret-token-123")
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            store.clear()
            self.assertEqual(store.load(), "")

    def test_client_sends_token_header_and_parses(self):
        seen = {}

        def opener(req, timeout):
            seen["url"] = req.full_url
            seen["auth"] = req.get_header("Authorization")
            seen["method"] = req.get_method()
            seen["body"] = json.loads(req.data.decode()) if req.data else None
            if req.full_url.endswith("/network"):
                return FakeResponse([{"id": NWID, "config": {"name": "lab", "private": True}}])
            if req.get_method() == "POST":
                return FakeResponse({"ok": True})
            return FakeResponse([
                {"nodeId": "a1b2c3d4e5", "name": "pc1", "config": {"authorized": False, "ipAssignments": ["10.0.0.2"]}},
                {"nodeId": "hidden1", "hidden": True, "config": {}},
            ])

        client = CentralClient("my-token", opener=opener)
        nets = client.list_networks()
        self.assertEqual(seen["auth"], "token my-token")
        self.assertEqual(seen["method"], "GET")
        self.assertEqual(nets[0]["config"]["name"], "lab")

        members = client.list_members(NWID)
        self.assertEqual(len(members), 1)
        self.assertEqual(members[0]["nodeId"], "a1b2c3d4e5")

        client.set_member_authorized(NWID, "a1b2c3d4e5", True)
        self.assertEqual(seen["method"], "POST")
        self.assertTrue(seen["url"].endswith(f"/network/{NWID}/member/a1b2c3d4e5"))
        self.assertEqual(seen["body"], {"config": {"authorized": True}})

    def test_client_maps_401_to_auth_error(self):
        def opener(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", hdrs=None, fp=io.BytesIO(b'{"msg":"bad"}'))

        client = CentralClient("bad-token", opener=opener)
        with self.assertRaises(CentralError) as ctx:
            client.list_networks()
        self.assertEqual(ctx.exception.kind, "auth")

    def test_member_online_and_last_seen_formatting(self):
        import time

        self.assertTrue(member_is_online({"online": True}))
        self.assertFalse(member_is_online({"online": False, "lastSeen": 999999999}))
        real_now = time.time() * 1000
        self.assertTrue(member_is_online({"lastSeen": real_now - 30_000}))
        self.assertFalse(member_is_online({"lastSeen": real_now - 600_000}))

        now_ms = 1_700_000_000_000
        m = {"lastSeen": now_ms - 45_000}
        self.assertEqual(format_last_seen(m, now_ms=now_ms), "just now")
        self.assertEqual(format_last_seen({"lastSeen": now_ms - 5 * 60_000}, now_ms=now_ms), "5m ago")


if __name__ == "__main__":
    unittest.main()
