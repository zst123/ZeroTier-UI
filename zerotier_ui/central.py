from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .backend import validate_network_id

DEFAULT_BASE_URL = "https://api.zerotier.com/api/v1"
ONLINE_WINDOW_MS = 180_000


class CentralError(Exception):
    def __init__(self, message: str, kind: str = "generic"):
        super().__init__(message)
        self.kind = kind


def default_key_path() -> Path:
    return Path.home() / ".config" / "zerotier-ui" / "central.json"


class CentralKeyStore:
    """Persists the Central API token in a user-only (0600) JSON file."""

    def __init__(self, path: Path | None = None):
        self.path = path or default_key_path()

    def load(self) -> str:
        try:
            if not self.path.is_file():
                return ""
            data = json.loads(self.path.read_text(encoding="utf-8") or "{}")
            return str(data.get("api_key") or "") if isinstance(data, dict) else ""
        except (OSError, json.JSONDecodeError):
            return ""

    def save(self, api_key: str) -> None:
        key = (api_key or "").strip()
        if not key:
            self.clear()
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass
        fd = os.open(str(self.path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"api_key": key}, f)
        except OSError as exc:
            raise CentralError(f"Could not save API key: {exc}", "io")

    def clear(self) -> None:
        try:
            self.path.unlink(missing_ok=True)
        except OSError as exc:
            raise CentralError(f"Could not remove API key: {exc}", "io")


class CentralClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 15.0,
        opener: Callable | None = None,
    ):
        if not (api_key or "").strip():
            raise CentralError("Enter a ZeroTier Central API key first.", "auth")
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.opener = opener or urllib.request.urlopen

    def _request(self, method: str, path: str, body: dict | None = None) -> Any:
        url = self.base_url + path
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={
                "Authorization": f"token {self.api_key}",
                "Accept": "application/json",
                "User-Agent": "ZeroTier-UI/1.0",
                **({"Content-Type": "application/json"} if data is not None else {}),
            },
        )
        try:
            with self.opener(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            try:
                detail_raw = exc.read().decode("utf-8", "ignore")
            except Exception:
                detail_raw = ""
            finally:
                try:
                    exc.close()
                except Exception:
                    pass
            if exc.code in (401, 403):
                raise CentralError("Central rejected the API key (unauthorized). Check the token and try again.", "auth")
            if exc.code == 429:
                raise CentralError("Central API rate limit reached. Wait a moment and retry.", "rate_limit")
            if exc.code == 404:
                raise CentralError("The requested Central resource was not found.", "not_found")
            detail = detail_raw[:200].strip()
            raise CentralError(f"Central API error (HTTP {exc.code}){': ' + detail if detail else ''}", "http")
        except urllib.error.URLError as exc:
            raise CentralError(f"Could not reach ZeroTier Central: {exc.reason}", "network")
        except TimeoutError:
            raise CentralError("ZeroTier Central request timed out.", "network")

        try:
            return json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            raise CentralError("Central returned an invalid response.", "http")

    def list_networks(self) -> list[dict]:
        data = self._request("GET", "/network")
        networks = [n for n in data if isinstance(n, dict)] if isinstance(data, list) else []
        networks.sort(key=lambda n: str((n.get("config") or {}).get("name") or n.get("id") or "").lower())
        return networks

    def list_members(self, nwid: str) -> list[dict]:
        clean = validate_network_id(nwid)
        data = self._request("GET", f"/network/{clean}/member")
        members = [m for m in data if isinstance(m, dict) and not m.get("hidden")] if isinstance(data, list) else []
        members.sort(key=lambda m: str(m.get("name") or m.get("nodeId") or "").lower())
        return members

    def set_member_authorized(self, nwid: str, member_id: str, authorized: bool) -> dict:
        clean = validate_network_id(nwid)
        if not member_id:
            raise CentralError("Missing member ID.", "generic")
        encoded = urllib.parse.quote(str(member_id), safe="")
        result = self._request(
            "POST",
            f"/network/{clean}/member/{encoded}",
            body={"config": {"authorized": bool(authorized)}},
        )
        return result if isinstance(result, dict) else {}


def member_is_online(member: dict[str, Any]) -> bool:
    if isinstance(member.get("online"), bool):
        return bool(member["online"])
    last = member.get("lastSeen") or member.get("lastOnline") or 0
    try:
        return bool(last) and (time.time() * 1000 - float(last)) <= ONLINE_WINDOW_MS
    except (TypeError, ValueError):
        return False


def member_ip_list(member: dict[str, Any]) -> list[str]:
    cfg = member.get("config") or {}
    ips = cfg.get("ipAssignments")
    return [str(ip) for ip in ips] if isinstance(ips, list) else []


def format_last_seen(member: dict[str, Any], now_ms: float | None = None) -> str:
    ts = member.get("lastSeen") or member.get("lastOnline")
    try:
        ts_ms = float(ts)
        if ts_ms <= 0:
            return "—"
    except (TypeError, ValueError):
        return "—"
    now = now_ms if now_ms is not None else time.time() * 1000
    delta_s = max(0, (now - ts_ms) / 1000.0)
    if delta_s < 60:
        return "just now"
    if delta_s < 3600:
        return f"{int(delta_s // 60)}m ago"
    if delta_s < 86400:
        return f"{int(delta_s // 3600)}h ago"
    if delta_s < 7 * 86400:
        return f"{int(delta_s // 86400)}d ago"
    return datetime.fromtimestamp(ts_ms / 1000).strftime("%Y-%m-%d")


class DemoCentralClient:
    """Simulated Central account for previews and tests."""

    def __init__(self):
        now = time.time() * 1000
        self._networks = [
            {
                "id": "8056c2e21c000001",
                "config": {"name": "homelab_mesh", "private": True},
                "description": "Home lab servers and laptops",
            },
            {
                "id": "9bee8941b5b58e02",
                "config": {"name": "family_vpn", "private": True},
                "description": "Family devices",
            },
        ]
        self._members = {
            "8056c2e21c000001": [
                {
                    "id": "8056c2e21c000001-a1b2c3d4e5", "nodeId": "a1b2c3d4e5", "networkId": "8056c2e21c000001",
                    "name": "proxmox-host", "description": "Home lab hypervisor",
                    "config": {"authorized": True, "ipAssignments": ["10.147.20.10"]},
                    "online": True, "lastSeen": now - 5_000, "clientVersion": "1.16.2", "physicalAddress": "84.212.18.40",
                },
                {
                    "id": "8056c2e21c000001-b2c3d4e5f6", "nodeId": "b2c3d4e5f6", "networkId": "8056c2e21c000001",
                    "name": "thinkpad-work", "description": "Work laptop",
                    "config": {"authorized": True, "ipAssignments": ["10.147.20.21"]},
                    "online": True, "lastSeen": now - 18_000, "clientVersion": "1.16.2", "physicalAddress": "84.212.18.40",
                },
                {
                    "id": "8056c2e21c000001-c3d4e5f6a7", "nodeId": "c3d4e5f6a7", "networkId": "8056c2e21c000001",
                    "name": "nas-storage", "description": "",
                    "config": {"authorized": True, "ipAssignments": ["10.147.20.30"]},
                    "online": False, "lastSeen": now - 3_600_000, "clientVersion": "1.15.5", "physicalAddress": "",
                },
                {
                    "id": "8056c2e21c000001-d4e5f6a7b8", "nodeId": "d4e5f6a7b8", "networkId": "8056c2e21c000001",
                    "name": "", "description": "",
                    "config": {"authorized": False, "ipAssignments": []},
                    "online": True, "lastSeen": now - 25_000, "clientVersion": "1.16.2", "physicalAddress": "5.91.44.112",
                },
            ],
            "9bee8941b5b58e02": [
                {
                    "id": "9bee8941b5b58e02-11aa22bb33", "nodeId": "11aa22bb33", "networkId": "9bee8941b5b58e02",
                    "name": "iphone-anna", "description": "",
                    "config": {"authorized": True, "ipAssignments": ["192.168.193.12"]},
                    "online": True, "lastSeen": now - 40_000, "clientVersion": "1.16.1", "physicalAddress": "62.19.88.201",
                },
                {
                    "id": "9bee8941b5b58e02-22bb33cc44", "nodeId": "22bb33cc44", "networkId": "9bee8941b5b58e02",
                    "name": "pixel-tablet", "description": "",
                    "config": {"authorized": False, "ipAssignments": []},
                    "online": False, "lastSeen": now - 86_400_000, "clientVersion": "1.16.0", "physicalAddress": "",
                },
            ],
        }
        self._update_counts()

    def _update_counts(self) -> None:
        for net in self._networks:
            members = self._members.get(net["id"], [])
            net["totalMemberCount"] = len(members)
            net["onlineMemberCount"] = sum(1 for m in members if member_is_online(m))
            net["authorizedMemberCount"] = sum(1 for m in members if (m.get("config") or {}).get("authorized"))

    def list_networks(self) -> list[dict]:
        self._update_counts()
        return json.loads(json.dumps(self._networks))

    def list_members(self, nwid: str) -> list[dict]:
        clean = validate_network_id(nwid)
        return json.loads(json.dumps(self._members.get(clean, [])))

    def set_member_authorized(self, nwid: str, member_id: str, authorized: bool) -> dict:
        clean = validate_network_id(nwid)
        for m in self._members.get(clean, []):
            if m.get("id") == member_id or m.get("nodeId") == member_id:
                m["config"]["authorized"] = bool(authorized)
                self._update_counts()
                return json.loads(json.dumps(m))
        raise CentralError("Member not found.", "not_found")
