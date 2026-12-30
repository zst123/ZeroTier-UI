from __future__ import annotations

import atexit
import getpass
import ipaddress
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

NETWORK_ID_RE = re.compile(r"^[0-9a-fA-F]{16}$")
IFACE_RE = re.compile(r"^[a-zA-Z0-9_.:-]{1,64}$")
ALLOWED_FLAGS = ("allowManaged", "allowDefault", "allowGlobal", "allowDNS")

Runner = Callable[[list[str], int], subprocess.CompletedProcess]


class BackendError(Exception):
    def __init__(self, message: str, kind: str = "generic"):
        super().__init__(message)
        self.kind = kind


def validate_network_id(nwid: str) -> str:
    clean = (nwid or "").strip().lower()
    if not NETWORK_ID_RE.match(clean):
        raise BackendError("Network ID must be exactly 16 hexadecimal characters.", "invalid")
    return clean


def strip_port(endpoint: str) -> str:
    addr = (endpoint or "").strip()
    if not addr:
        return ""
    if "/" in addr:
        return addr.rsplit("/", 1)[0]
    if addr.startswith("[") and "]" in addr:
        return addr[1:addr.index("]")]
    if addr.count(":") == 1:
        return addr.rsplit(":", 1)[0]
    return addr


def peer_top_ip(peer: dict[str, Any]) -> str:
    """Return the primary IP endpoint for a peer: preferred+active, active, preferred, then first path."""
    paths = peer.get("paths") or []
    if not paths:
        return "—"
    chosen = (
        next((p for p in paths if p.get("active") and p.get("preferred")), None)
        or next((p for p in paths if p.get("active")), None)
        or next((p for p in paths if p.get("preferred")), None)
        or paths[0]
    )
    return strip_port(str(chosen.get("address") or "")) or "—"


def ping_address(ip: str, count: int = 3, timeout_s: int = 6) -> dict[str, Any]:
    """Ping an IP address from this machine (unprivileged) and return the summary and full output."""
    clean = (ip or "").strip().split("/", 1)[0]
    try:
        addr = str(ipaddress.ip_address(clean))
    except ValueError:
        raise BackendError(f"Invalid IP address to ping: {ip!r}", "invalid")

    exe = shutil.which("ping")
    if not exe:
        raise BackendError("The 'ping' command is not installed on this machine.", "not_installed")

    try:
        proc = subprocess.run(
            [exe, "-c", str(count), "-W", "2", "-w", str(timeout_s), addr],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout_s + 4,
        )
    except subprocess.TimeoutExpired:
        return {"ip": addr, "ok": False, "summary": "Ping timed out.", "rtt": "", "output": f"Timed out pinging {addr}."}

    output = f"{proc.stdout}\n{proc.stderr}".strip()
    lines = proc.stdout.splitlines()
    summary = next((l.strip() for l in lines if "packets transmitted" in l), "")
    rtt = next((l.strip() for l in lines if "min/avg/max" in l), "")
    return {
        "ip": addr,
        "ok": proc.returncode == 0,
        "summary": summary or f"Ping exited with code {proc.returncode}",
        "rtt": rtt,
        "output": output,
    }


def default_runner(argv: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        argv,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


class PrivilegedSession:
    """Single root helper process handling all privileged commands."""

    def __init__(self, pkexec_path: str | None = None, helper_path: Path | None = None):
        self.pkexec_path = pkexec_path or shutil.which("pkexec")
        self.helper_path = Path(helper_path) if helper_path else Path(__file__).with_name("privileged_helper.py")
        self._proc: subprocess.Popen | None = None
        self._lock = threading.RLock()
        self._next_id = 0
        atexit.register(self.stop)

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self) -> bool:
        with self._lock:
            if self.is_running():
                return True
            self._kill_proc()
            if os.geteuid() == 0:
                argv = [sys.executable, "-u", str(self.helper_path)]
            elif self.pkexec_path:
                argv = [self.pkexec_path, sys.executable, "-u", str(self.helper_path)]
            else:
                raise BackendError("pkexec is not installed; cannot start an administrator session.", "permission")
            try:
                self._proc = subprocess.Popen(
                    argv,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                    start_new_session=True,
                )
            except OSError as exc:
                self._proc = None
                raise BackendError(f"Could not start administrator session: {exc}", "permission")

            try:
                resp = self._request_locked({"op": "ping"})
                if not resp.get("pong"):
                    raise RuntimeError("unexpected handshake response")
            except Exception as exc:
                detail = ""
                proc = self._proc
                self._kill_proc()
                if proc is not None and proc.stderr:
                    try:
                        detail = proc.stderr.read().strip()
                    except Exception:
                        detail = ""
                if proc is not None and proc.stdout and not proc.stdout.closed:
                    try:
                        proc.stdout.close()
                    except Exception:
                        pass
                if isinstance(exc, BackendError):
                    raise exc
                msg = detail or "Administrator authorization was cancelled or the helper failed to start."
                raise BackendError(msg, "permission")
            return True

    def run(self, argv: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
        with self._lock:
            if not self.is_running():
                raise BackendError("Administrator session is not running.", "permission")
            resp = self._request_locked({"argv": argv, "timeout": timeout})
            return subprocess.CompletedProcess(
                argv,
                int(resp.get("rc", 1)),
                str(resp.get("stdout", "")),
                str(resp.get("stderr", "")),
            )

    def _request_locked(self, payload: dict) -> dict:
        proc = self._proc
        if proc is None or proc.stdin is None or proc.stdout is None:
            raise BackendError("Administrator session pipe is closed.", "permission")
        self._next_id += 1
        payload["id"] = self._next_id
        try:
            proc.stdin.write(json.dumps(payload) + "\n")
            proc.stdin.flush()
            while True:
                line = proc.stdout.readline()
                if not line:
                    raise BackendError("Administrator session ended unexpectedly.", "permission")
                try:
                    return json.loads(line)
                except json.JSONDecodeError:
                    continue
        except (BrokenPipeError, OSError) as exc:
            raise BackendError(f"Lost administrator session: {exc}", "permission")

    def stop(self) -> None:
        with self._lock:
            self._kill_proc()

    def _kill_proc(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.stdin:
                try:
                    proc.stdin.write('{"op":"shutdown"}\n')
                    proc.stdin.flush()
                except OSError:
                    pass
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except OSError:
                try:
                    proc.terminate()
                except OSError:
                    pass
            try:
                proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
        except Exception:
            pass
        finally:
            for stream in (proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass


class ZeroTierBackend:
    """Wraps zerotier-cli, ip and systemctl over one shared root session."""

    AUTH_MARKERS = (
        "authtoken",
        "permission denied",
        "not authorized",
        "try again as root",
        "access denied",
    )

    def __init__(self, runner: Runner | None = None, session: PrivilegedSession | None = None):
        self.runner = runner or default_runner
        self.cli_path = shutil.which("zerotier-cli") or "zerotier-cli"
        self.ip_path = shutil.which("ip") or "ip"
        self.systemctl_path = shutil.which("systemctl") or "systemctl"
        self.pkexec_path = shutil.which("pkexec")
        self.session = session or PrivilegedSession(self.pkexec_path)

    def close_session(self) -> None:
        self.session.stop()

    def start_privileged_session(self) -> bool:
        return self.session.start()

    def _tool_argv(self, argv: list[str]) -> list[str]:
        exe = os.path.basename(argv[0])
        if exe == "zerotier-one":
            exe = "zerotier-cli"
        return [exe, *argv[1:]]

    def _exec_direct(self, argv: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
        try:
            return self.runner(argv, timeout)
        except FileNotFoundError:
            raise BackendError("Required command not found: " + argv[0], "not_installed")
        except subprocess.TimeoutExpired:
            raise BackendError("The command timed out: " + argv[0], "timeout")
        except OSError as exc:
            raise BackendError(str(exc), "generic")

    def _exec(self, argv: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
        if self.session.is_running():
            try:
                return self.session.run(self._tool_argv(argv), timeout)
            except BackendError:
                raise
        return self._exec_direct(argv, timeout)

    def _is_auth_error(self, proc: subprocess.CompletedProcess) -> bool:
        if proc.returncode == 2:
            return True
        text = f"{proc.stdout}\n{proc.stderr}".lower()
        return any(marker in text for marker in self.AUTH_MARKERS)

    def _format_failure(self, proc: subprocess.CompletedProcess) -> str:
        msg = (proc.stderr or proc.stdout or "").strip()
        return msg or f"Command failed with exit code {proc.returncode}"

    def _run_privileged(self, argv: list[str], timeout: int = 45) -> subprocess.CompletedProcess:
        if not self.session.is_running():
            self.session.start()
        proc = self.session.run(self._tool_argv(argv), timeout)
        if proc.returncode in (126, 127):
            raise BackendError("Administrator authorization was cancelled or denied.", "permission")
        return proc

    def _cli(self, args: list[str], timeout: int = 30) -> str:
        proc = self._exec([self.cli_path, *args], timeout)
        if proc.returncode == 0:
            return proc.stdout.strip()

        detail = self._format_failure(proc)
        if not self.session.is_running() and self._is_auth_error(proc):
            proc = self._run_privileged([self.cli_path, *args], timeout)
            if proc.returncode == 0:
                return proc.stdout.strip()
            kind = "permission" if self._is_auth_error(proc) else "service"
            raise BackendError(self._format_failure(proc), kind)

        kind = "service" if ("9993" in detail and "connect" in detail.lower()) else "generic"
        if self._is_auth_error(proc):
            kind = "permission"
        raise BackendError(detail, kind)

    def get_service_state(self) -> str:
        proc = self._exec(
            [self.systemctl_path, "show", "zerotier-one", "--property=ActiveState", "--value"], 10
        )
        return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else "unknown"

    def get_interfaces(self) -> dict[str, dict[str, Any]]:
        proc = self._exec([self.ip_path, "-j", "address"], 10)
        if proc.returncode != 0:
            return {}
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            return {}
        result: dict[str, dict[str, Any]] = {}
        for entry in data if isinstance(data, list) else []:
            name = entry.get("ifname", "")
            addrs = [a.get("local") for a in entry.get("addr_info", []) if a.get("local")]
            flags = [str(f).upper() for f in (entry.get("flags") or [])]
            operstate = str(entry.get("operstate", "UNKNOWN")).upper()
            # ZeroTier tap interfaces report operstate UNKNOWN or DOWN (NO-CARRIER) even when admin UP.
            admin_up = "UP" in flags if flags else operstate in ("UP", "UNKNOWN")
            result[name] = {
                "state": "UP" if admin_up else "DOWN",
                "operstate": operstate,
                "addresses": addrs,
            }
        return result

    @staticmethod
    def _parse_info(raw: str) -> dict[str, Any]:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return {
                    "address": str(parsed.get("address", "")),
                    "version": str(parsed.get("version", "")),
                    "online": bool(parsed.get("online", True)),
                }
        except json.JSONDecodeError:
            pass
        parts = raw.split()
        if len(parts) >= 5 and parts[0] == "200":
            return {
                "address": parts[2],
                "version": parts[3],
                "online": parts[4].upper() == "ONLINE",
            }
        return {}

    def get_snapshot(self, force_pkexec: bool = False) -> dict[str, Any]:
        if force_pkexec and not self.session.is_running():
            try:
                self.session.start()
            except BackendError as exc:
                service = self.get_service_state()
                return {
                    "service": service,
                    "info": {},
                    "networks": [],
                    "peers": [],
                    "interfaces": self.get_interfaces(),
                    "error": str(exc),
                    "error_kind": "permission",
                    "permission_denied": True,
                }

        service = self.get_service_state()
        interfaces = self.get_interfaces()
        snapshot: dict[str, Any] = {
            "service": service,
            "info": {},
            "networks": [],
            "peers": [],
            "interfaces": interfaces,
            "error": "",
            "error_kind": "",
            "permission_denied": False,
        }
        if service not in ("active", "activating"):
            return snapshot

        try:
            networks_raw = self._cli(["-j", "listnetworks"])
            networks = json.loads(networks_raw or "[]")
            snapshot["networks"] = networks if isinstance(networks, list) else []
        except (BackendError, json.JSONDecodeError) as exc:
            kind = exc.kind if isinstance(exc, BackendError) else "generic"
            snapshot["error"] = str(exc)
            snapshot["error_kind"] = kind
            snapshot["permission_denied"] = kind == "permission"
            return snapshot

        try:
            snapshot["info"] = self._parse_info(self._cli(["-j", "info"]))
        except BackendError:
            pass

        try:
            peers = json.loads(self._cli(["-j", "peers"]) or "[]")
            snapshot["peers"] = peers if isinstance(peers, list) else []
        except (BackendError, json.JSONDecodeError):
            snapshot["peers"] = []

        return snapshot

    def join(self, nwid: str) -> str:
        clean = validate_network_id(nwid)
        return self._cli(["join", clean], timeout=45)

    def leave(self, nwid: str) -> str:
        clean = validate_network_id(nwid)
        return self._cli(["leave", clean], timeout=30)

    def set_flag(self, nwid: str, flag: str, enabled: bool) -> str:
        clean = validate_network_id(nwid)
        if flag not in ALLOWED_FLAGS:
            raise BackendError(f"Unsupported setting: {flag}", "invalid")
        return self._cli(["set", clean, f"{flag}={int(enabled)}"])

    def set_interface(self, ifname: str, up: bool) -> None:
        if not IFACE_RE.match(ifname or ""):
            raise BackendError(f"Invalid interface name: {ifname!r}", "invalid")
        state = "up" if up else "down"
        proc = self._exec([self.ip_path, "link", "set", ifname, state], 20)
        if proc.returncode == 0:
            return
        if self.session.is_running():
            raise BackendError(self._format_failure(proc), "permission")
        proc = self._run_privileged([self.ip_path, "link", "set", ifname, state])
        if proc.returncode != 0:
            raise BackendError(self._format_failure(proc), "permission")

    def control_service(self, action: str) -> None:
        if action not in ("start", "stop", "restart"):
            raise BackendError(f"Unsupported service action: {action}", "invalid")
        proc = self._exec([self.systemctl_path, action, "zerotier-one"], 45)
        if proc.returncode != 0 and not self.session.is_running():
            proc = self._run_privileged([self.systemctl_path, action, "zerotier-one"], 60)
        if proc.returncode != 0:
            raise BackendError(self._format_failure(proc), "permission")
        time.sleep(0.8 if action != "stop" else 0.2)

    def grant_user_access(self) -> str:
        user = getpass.getuser()
        token = "/var/lib/zerotier-one/authtoken.secret"
        for argv in (
            ["usermod", "-aG", "zerotier-one", user],
            ["chgrp", "zerotier-one", token],
            ["chmod", "640", token],
        ):
            resolved = shutil.which(argv[0]) or argv[0]
            proc = self._exec([resolved, *argv[1:]])
            if proc.returncode != 0 and not self.session.is_running():
                proc = self._run_privileged([resolved, *argv[1:]])
            if proc.returncode != 0:
                raise BackendError(self._format_failure(proc), "permission")
        return (
            f"Added {user} to the zerotier-one group. Log out and back in for "
            "password-free access in future sessions."
        )


def _demo_networks() -> list[dict[str, Any]]:
    return [
        {
            "id": "af78bf943682f580",
            "nwid": "af78bf943682f580",
            "name": "elegant_smashers",
            "status": "OK",
            "type": "PRIVATE",
            "portDeviceName": "zt4h2b7xka",
            "assignedAddresses": ["10.147.18.42/24"],
            "allowManaged": True,
            "allowDefault": False,
            "allowGlobal": False,
            "allowDNS": False,
            "bridge": False,
            "mac": "8e:3a:12:9c:4b:10",
            "mtu": 2800,
            "dhcp": True,
            "routes": [],
        },
        {
            "id": "35c192ce9b355de3",
            "nwid": "35c192ce9b355de3",
            "name": "dreamy_house",
            "status": "OK",
            "type": "PRIVATE",
            "portDeviceName": "zt7y1m4qzp",
            "assignedAddresses": ["192.168.192.14/24", "fd92:aa1b::14/64"],
            "allowManaged": True,
            "allowDefault": True,
            "allowGlobal": False,
            "allowDNS": True,
            "bridge": False,
            "mac": "42:19:88:fa:01:7c",
            "mtu": 2800,
            "dhcp": False,
            "routes": [],
        },
        {
            "id": "6ab565387a7b16d2",
            "nwid": "6ab565387a7b16d2",
            "name": "office_lab",
            "status": "ACCESS_DENIED",
            "type": "PRIVATE",
            "portDeviceName": "zt9c3n5vlo",
            "assignedAddresses": [],
            "allowManaged": True,
            "allowDefault": False,
            "allowGlobal": False,
            "allowDNS": False,
            "bridge": False,
            "mac": "56:02:44:1a:be:88",
            "mtu": 2800,
            "dhcp": True,
            "paths": [],
            "routes": [],
        },
        {
            "id": "565799d8f6a89ad8",
            "nwid": "565799d8f6a89ad8",
            "name": "distracted_house",
            "status": "OK",
            "type": "PUBLIC",
            "portDeviceName": "zt2k8w3jme",
            "assignedAddresses": ["172.24.0.18/16"],
            "allowManaged": True,
            "allowDefault": False,
            "allowGlobal": False,
            "allowDNS": False,
            "bridge": False,
            "mac": "9a:44:21:0b:77:c2",
            "mtu": 2800,
            "dhcp": True,
            "routes": [],
        },
    ]


class DemoBackend:
    """In-memory backend for previews, screenshots and UI development."""

    def __init__(self):
        self.service = "active"
        self._networks = _demo_networks()
        self._interfaces = {
            n["portDeviceName"]: {"state": "UP" if i != 2 else "DOWN", "addresses": []}
            for i, n in enumerate(self._networks)
        }
        self._info = {"address": "8f4c2a91d0", "version": "1.16.2", "online": True}
        self._peers = [
            {
                "address": "cafefe01",
                "role": "PLANET",
                "version": "1.16.2",
                "latency": 24,
                "paths": [
                    {"active": True, "address": "103.195.103.66/9993", "preferred": True, "expired": False,
                     "lastSend": 1767080000000, "lastReceive": 1767080001200, "trustedPathId": "PLANET"},
                ],
            },
            {
                "address": "cafed00002",
                "role": "PLANET",
                "version": "1.16.2",
                "latency": 41,
                "paths": [
                    {"active": True, "address": "62.75.246.245/9993", "preferred": True, "expired": False,
                     "lastSend": 1767080000100, "lastReceive": 1767080001300, "trustedPathId": "PLANET"},
                ],
            },
            {
                "address": "d3a1b209f4",
                "role": "LEAF",
                "version": "1.16.1",
                "latency": 12,
                "paths": [
                    {"active": True, "address": "192.168.1.104/9993", "preferred": True, "expired": False,
                     "lastSend": 1767080000200, "lastReceive": 1767080001400, "trustedPathId": ""},
                    {"active": False, "address": "84.210.55.19/9993", "preferred": False, "expired": False,
                     "lastSend": 1767079990000, "lastReceive": 1767079990400, "trustedPathId": ""},
                ],
            },
            {
                "address": "7c91e04ab2",
                "role": "LEAF",
                "version": "1.16.2",
                "latency": 68,
                "paths": [
                    {"active": True, "address": "89.231.44.210/9993", "preferred": True, "expired": False,
                     "lastSend": 1767080000150, "lastReceive": 1767080000900, "trustedPathId": ""},
                ],
            },
            {
                "address": "b1049ce822",
                "role": "LEAF",
                "version": "-1.-1.-1",
                "latency": -1,
                "paths": [],
            },
        ]

    def close_session(self) -> None:
        pass

    def start_privileged_session(self) -> bool:
        return True

    def get_snapshot(self, force_pkexec: bool = False) -> dict[str, Any]:
        time.sleep(0.12)
        return {
            "service": self.service,
            "info": dict(self._info, online=self.service == "active"),
            "networks": json.loads(json.dumps(self._networks)) if self.service == "active" else [],
            "peers": json.loads(json.dumps(self._peers)) if self.service == "active" else [],
            "interfaces": json.loads(json.dumps(self._interfaces)),
            "error": "",
            "error_kind": "",
            "permission_denied": False,
        }

    def join(self, nwid: str) -> str:
        clean = validate_network_id(nwid)
        time.sleep(0.25)
        if self.service != "active":
            raise BackendError("ZeroTier service is not running.", "service")
        if any(n["id"] == clean for n in self._networks):
            raise BackendError("You are already a member of this network.", "generic")
        if clean.endswith("0000"):
            raise BackendError("Network not found or join failed.", "generic")
        iface = f"zt{len(self._networks) + 5}demo{len(self._networks)}"
        self._networks.append({
            "id": clean, "nwid": clean, "name": "", "status": "OK", "type": "PRIVATE",
            "portDeviceName": iface, "assignedAddresses": [], "allowManaged": True,
            "allowDefault": False, "allowGlobal": False, "allowDNS": False,
            "bridge": False, "mac": "02:00:00:00:00:01", "mtu": 2800, "dhcp": True,
        })
        self._interfaces[iface] = {"state": "UP", "addresses": []}
        return f"200 join OK {clean}"

    def leave(self, nwid: str) -> str:
        clean = validate_network_id(nwid)
        time.sleep(0.2)
        self._networks = [n for n in self._networks if n["id"] != clean]
        return "200 leave OK"

    def set_flag(self, nwid: str, flag: str, enabled: bool) -> str:
        clean = validate_network_id(nwid)
        if flag not in ALLOWED_FLAGS:
            raise BackendError(f"Unsupported setting: {flag}", "invalid")
        time.sleep(0.1)
        for n in self._networks:
            if n["id"] == clean:
                n[flag] = bool(enabled)
        return "200 set OK"

    def set_interface(self, ifname: str, up: bool) -> None:
        if ifname not in self._interfaces:
            raise BackendError(f"Interface {ifname} not found.", "generic")
        time.sleep(0.15)
        self._interfaces[ifname]["state"] = "UP" if up else "DOWN"

    def control_service(self, action: str) -> None:
        time.sleep(0.2)
        self.service = "stopped" if action == "stop" else "active"

    def grant_user_access(self) -> str:
        return "Demo mode: permissions already granted."
