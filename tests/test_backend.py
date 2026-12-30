from __future__ import annotations

import json
import subprocess
import unittest

from unittest.mock import patch

from zerotier_ui.backend import (
    BackendError,
    PrivilegedSession,
    ZeroTierBackend,
    peer_top_ip,
    ping_address,
    validate_network_id,
)

NWID = "af78bf943682f580"


def proc(argv, rc=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(argv, rc, stdout, stderr)


class FakeRunner:
    def __init__(self):
        self.calls: list[list[str]] = []
        self.handler = lambda argv, timeout: proc(argv)

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        return self.handler(argv, timeout)


class FakeSession:
    def __init__(self):
        self.running = False
        self.start_calls = 0
        self.run_calls: list[list[str]] = []
        self.fail_start = False
        self.handler = lambda argv, timeout: proc(argv, 0, stdout="[]")

    def is_running(self):
        return self.running

    def start(self):
        self.start_calls += 1
        if self.fail_start:
            raise BackendError("Administrator authorization was cancelled or denied.", "permission")
        self.running = True
        return True

    def run(self, argv, timeout=30):
        self.run_calls.append(list(argv))
        return self.handler(argv, timeout)

    def stop(self):
        self.running = False


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeRunner()
        self.session = FakeSession()
        self.b = ZeroTierBackend(runner=self.fake, session=self.session)
        self.b.cli_path = "zt-cli"
        self.b.pkexec_path = "pk"
        self.b.ip_path = "ip"
        self.b.systemctl_path = "systemctl"

    def test_validate_network_id(self):
        self.assertEqual(validate_network_id("  AF78BF943682F580 "), NWID)
        for bad in ("", "123", "g" * 16, "12345678901234567"):
            with self.assertRaises(BackendError) as ctx:
                validate_network_id(bad)
            self.assertEqual(ctx.exception.kind, "invalid")

    def test_direct_cli_success_does_not_use_pkexec(self):
        self.fake.handler = lambda argv, timeout: proc(argv, 0, stdout="[]")
        out = self.b._cli(["-j", "listnetworks"])
        self.assertEqual(out, "[]")
        self.assertEqual(self.fake.calls, [["zt-cli", "-j", "listnetworks"]])

    def test_auth_failure_starts_one_session_and_reuses_it(self):
        def handler(argv, timeout):
            if argv[0] == "zt-cli":
                return proc(argv, 2, stderr="authtoken.secret not found or readable")
            return proc(argv, 0, stdout="[]")

        self.fake.handler = handler
        self.session.handler = lambda argv, timeout: proc(argv, 0, stdout="200 join OK")

        self.b.join(NWID)
        self.b.join(NWID)
        self.assertEqual(self.session.start_calls, 1)
        self.assertEqual(self.session.run_calls, [["zt-cli", "join", NWID], ["zt-cli", "join", NWID]])
        # Once the session is running, no commands bypass it directly.
        self.fake.calls.clear()
        self.b.leave(NWID)
        self.assertEqual(self.fake.calls, [])

    def test_cancelled_session_start_sets_permission_error(self):
        self.session.fail_start = True

        def handler(argv, timeout):
            if argv[0] == "systemctl":
                return proc(argv, 0, stdout="active")
            if argv[0] == "ip":
                return proc(argv, 0, stdout="[]")
            return proc(argv, 2, stderr="authtoken.secret not found or readable")

        self.fake.handler = handler
        snap = self.b.get_snapshot(force_pkexec=True)
        self.assertTrue(snap["permission_denied"])
        self.assertEqual(snap["error_kind"], "permission")

    def test_set_flag_whitelist_and_boolean_encoding(self):
        self.fake.handler = lambda argv, timeout: proc(argv, 0, stdout="200 set OK")
        self.b.set_flag(NWID, "allowDNS", True)
        self.b.set_flag(NWID, "allowDefault", False)
        self.assertEqual(self.fake.calls[0], ["zt-cli", "set", NWID, "allowDNS=1"])
        self.assertEqual(self.fake.calls[1], ["zt-cli", "set", NWID, "allowDefault=0"])
        with self.assertRaises(BackendError):
            self.b.set_flag(NWID, "allowSSH", True)

    def test_service_stopped_snapshot_skips_cli(self):
        def handler(argv, timeout):
            if argv[0] == "systemctl":
                return proc(argv, 0, stdout="inactive")
            if argv[0] == "ip":
                return proc(argv, 0, stdout="[]")
            raise AssertionError(f"unexpected command: {argv}")

        self.fake.handler = handler
        snap = self.b.get_snapshot()
        self.assertEqual(snap["service"], "inactive")
        self.assertEqual(snap["networks"], [])

    def test_set_interface_uses_session_after_direct_failure_and_validates_name(self):
        def handler(argv, timeout):
            if argv[0] == "ip":
                return proc(argv, 1, stderr="Operation not permitted")
            return proc(argv, 0)

        self.fake.handler = handler
        self.session.handler = lambda argv, timeout: proc(argv, 0)
        self.b.set_interface("zt4h2b7xka", False)
        self.assertEqual(self.session.run_calls, [["ip", "link", "set", "zt4h2b7xka", "down"]])
        with self.assertRaises(BackendError) as ctx:
            self.b.set_interface("zt0; touch /tmp/pwn", True)
        self.assertEqual(ctx.exception.kind, "invalid")

    def test_get_interfaces_uses_admin_up_flag_over_operstate(self):
        payload = json.dumps([
            {"ifname": "zttap1", "operstate": "UNKNOWN", "flags": ["BROADCAST", "MULTICAST", "UP", "LOWER_UP"], "addr_info": []},
            {"ifname": "ztcarrier", "operstate": "DOWN", "flags": ["NO-CARRIER", "BROADCAST", "MULTICAST", "UP"], "addr_info": []},
            {"ifname": "ztdown", "operstate": "DOWN", "flags": ["BROADCAST", "MULTICAST"], "addr_info": []},
        ])
        self.fake.handler = lambda argv, timeout: proc(argv, 0, stdout=payload)
        ifs = self.b.get_interfaces()
        self.assertEqual(ifs["zttap1"]["state"], "UP")
        self.assertEqual(ifs["ztcarrier"]["state"], "UP")
        self.assertEqual(ifs["ztdown"]["state"], "DOWN")

    def test_ping_address_loopback_and_validation(self):
        with patch("shutil.which", return_value="/usr/bin/ping"):
            res = ping_address("127.0.0.1", count=1, timeout_s=2)
            self.assertTrue(res["ok"])
            self.assertIn("packets transmitted", res["summary"])
            self.assertIn("127.0.0.1", res["output"])
        with self.assertRaises(BackendError) as ctx:
            ping_address("127.0.0.1 -f")
        self.assertEqual(ctx.exception.kind, "invalid")

    def test_parse_info_formats(self):
        j = ZeroTierBackend._parse_info('{"address":"abc123","version":"1.16.2","online":true}')
        self.assertEqual(j["address"], "abc123")
        t = ZeroTierBackend._parse_info("200 info 8f4c2a91d0 1.16.2 ONLINE")
        self.assertEqual(t, {"address": "8f4c2a91d0", "version": "1.16.2", "online": True})

    def test_peer_top_ip_selection_and_port_stripping(self):
        self.assertEqual(peer_top_ip({"paths": []}), "—")
        peer = {
            "paths": [
                {"address": "84.1.2.3/9993", "active": False, "preferred": True},
                {"address": "192.168.1.5:9993", "active": True, "preferred": False},
                {"address": "89.2.3.4/9993", "active": True, "preferred": True},
            ]
        }
        self.assertEqual(peer_top_ip(peer), "89.2.3.4")
        self.assertEqual(peer_top_ip({"paths": [{"address": "[2001:db8::1]:9993"}]}), "2001:db8::1")


class PrivilegedSessionTests(unittest.TestCase):
    def test_single_real_helper_process_handles_multiple_requests(self):
        session = PrivilegedSession(pkexec_path=None)
        with patch("os.geteuid", return_value=0):
            self.assertTrue(session.start())
            self.assertTrue(session.is_running())
            pid = session._proc.pid

            r1 = session.run(["systemctl", "--version"], timeout=10)
            r2 = session.run(["ip", "-j", "address"], timeout=10)
            r_bad = session.run(["echo", "not-allowed"], timeout=10)

            self.assertEqual(r1.returncode, 0)
            self.assertEqual(r2.returncode, 0)
            self.assertEqual(r_bad.returncode, 2)
            self.assertIn("not allowed", r_bad.stderr)
            self.assertEqual(session._proc.pid, pid)
            session.stop()
            self.assertFalse(session.is_running())


if __name__ == "__main__":
    unittest.main()
