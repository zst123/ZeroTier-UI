from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


def default_history_path() -> Path:
    return Path.home() / ".local" / "share" / "zerotier-ui" / "history.json"


def legacy_history_path() -> Path:
    return Path.home() / ".local" / "share" / "zerotier-gui" / "network_history.json"


class HistoryStore:
    """Remembers previously joined networks so they can be re-joined quickly."""

    def __init__(self, path: Path | None = None, import_legacy: bool = True):
        self.path = path or default_history_path()
        self.entries: dict[str, dict[str, str]] = {}
        self._load(import_legacy)

    def _load(self, import_legacy: bool) -> None:
        if self.path.is_file():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8") or "{}")
                if isinstance(data, dict):
                    self.entries = {
                        str(k).lower(): {
                            "name": str(v.get("name") or ""),
                            "join_date": str(v.get("join_date") or ""),
                        }
                        for k, v in data.items()
                        if isinstance(v, dict)
                    }
                    return
            except (OSError, json.JSONDecodeError):
                pass

        if import_legacy and legacy_history_path().is_file():
            try:
                data = json.loads(legacy_history_path().read_text(encoding="utf-8") or "{}")
                if isinstance(data, dict):
                    self.entries = {
                        str(k).lower(): {
                            "name": str(v.get("name") or ""),
                            "join_date": str(v.get("join_date") or ""),
                        }
                        for k, v in data.items()
                        if isinstance(v, dict) and len(str(k)) == 16
                    }
            except (OSError, json.JSONDecodeError):
                pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.entries, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def record_join(self, nwid: str, name: str = "") -> None:
        key = nwid.strip().lower()
        self.entries[key] = {
            "name": name or self.entries.get(key, {}).get("name", ""),
            "join_date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        self.save()

    def update_names(self, networks: list[dict[str, Any]]) -> None:
        changed = False
        for net in networks:
            key = str(net.get("id") or net.get("nwid") or "").lower()
            name = net.get("name") or ""
            if key in self.entries and self.entries[key]["name"] != name:
                self.entries[key]["name"] = name
                changed = True
        if changed:
            try:
                self.save()
            except OSError:
                pass

    def remove(self, nwid: str) -> None:
        self.entries.pop(nwid.lower(), None)
        self.save()

    def sorted_items(self) -> list[tuple[str, dict[str, str]]]:
        return sorted(
            self.entries.items(),
            key=lambda item: item[1].get("join_date", ""),
            reverse=True,
        )
