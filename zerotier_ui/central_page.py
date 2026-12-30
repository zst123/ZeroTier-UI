from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from PyQt6.QtCore import QSize, Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .backend import ping_address
from .central import (
    CentralClient,
    CentralError,
    DemoCentralClient,
    format_last_seen,
    member_ip_list,
    member_is_online,
)
from .dialogs import PingResultDialog
from .icons import make_icon
from .theme import mono_font
from .widgets import StatusBadge, Switch
from .workers import run_async


class CentralPage(QWidget):
    def __init__(
        self,
        p: dict[str, str],
        demo: bool = False,
        key_store=None,
        notify: Callable[[str, str | None], None] | None = None,
        client_factory: Callable[[str], Any] | None = None,
    ):
        super().__init__()
        self._p = p
        self.demo = demo
        self.key_store = key_store if not demo else None
        self._notify = notify or (lambda text, color=None: None)
        self._client_factory = client_factory

        self.client: Any = DemoCentralClient() if demo else None
        self._networks: list[dict] = []
        self._members: list[dict] = []
        self._loaded_members_nwid: str | None = None
        self._networks_loaded = False
        self._loading_networks = False

        self._build()

        if not self.demo and self.key_store is not None:
            saved = self.key_store.load()
            if saved:
                self.key_input.setText(saved)
                self.client = self._make_client(saved)
                self.key_status.setText("Saved API key loaded. Opening this tab loads your Central networks.")
                self.key_status.setStyleSheet(f"color: {self._p['muted']}; background: transparent;")
            else:
                self._set_status("No API key configured. Paste a token from your ZeroTier Central account page.")

    def _build(self) -> None:
        p = self._p
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 24, 24)
        lay.setSpacing(14)

        header = QHBoxLayout()
        tb = QVBoxLayout()
        tb.setSpacing(3)
        title = QLabel("ZeroTier Central")
        title.setProperty("h1", True)
        sub = QLabel("Browse your Central networks and view or authorize the devices in them")
        sub.setProperty("muted", True)
        tb.addWidget(title)
        tb.addWidget(sub)
        header.addLayout(tb)
        header.addStretch(1)
        self.refresh_btn = QPushButton()
        self.refresh_btn.setProperty("iconBtn", True)
        self.refresh_btn.setIcon(make_icon("refresh", p["muted"], 17))
        self.refresh_btn.setToolTip("Refresh networks and devices from Central")
        self.refresh_btn.clicked.connect(self.refresh_current)
        header.addWidget(self.refresh_btn)
        lay.addLayout(header)

        # API key card
        key_card = QFrame()
        key_card.setProperty("card", True)
        kc = QVBoxLayout(key_card)
        kc.setContentsMargins(16, 12, 16, 12)
        kc.setSpacing(8)

        top_line = QHBoxLayout()
        lbl = QLabel("Central API key")
        lbl.setProperty("h3", True)
        top_line.addWidget(lbl)
        top_line.addStretch(1)
        get_token_btn = QPushButton("Get a token on my.zerotier.com")
        get_token_btn.setProperty("flat", True)
        get_token_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        get_token_btn.setStyleSheet(f"color: {p['accent']}; font-weight: 600; background: transparent;")
        get_token_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://my.zerotier.com/account")))
        top_line.addWidget(get_token_btn)
        kc.addLayout(top_line)

        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("Paste your Central API token (Account → API Access Tokens)")
        self.key_input.returnPressed.connect(self.save_key)
        key_row.addWidget(self.key_input, 1)

        self.show_btn = QPushButton("Show")
        self.show_btn.setFixedWidth(64)
        self.show_btn.clicked.connect(self._toggle_show_key)
        key_row.addWidget(self.show_btn)

        self.save_btn = QPushButton("Save && Connect")
        self.save_btn.setProperty("primary", True)
        self.save_btn.clicked.connect(self.save_key)
        key_row.addWidget(self.save_btn)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.clicked.connect(self.clear_key)
        key_row.addWidget(self.clear_btn)
        kc.addLayout(key_row)

        self.key_status = QLabel()
        self.key_status.setStyleSheet(f"color: {p['muted']}; font-size: 11px; background: transparent;")
        self.key_status.setWordWrap(True)
        if self.demo:
            self.key_status.setText("Demo mode — showing simulated Central devices. No API key is read or written.")
        else:
            self.key_status.setText("API key is stored locally with owner-only permissions (0600).")
        kc.addWidget(self.key_status)
        lay.addWidget(key_card)

        # Body: networks list + devices table
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        left_card = QFrame()
        left_card.setProperty("card", True)
        left_card.setMinimumWidth(230)
        left_card.setMaximumWidth(320)
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(14, 12, 14, 14)
        ll.setSpacing(8)
        net_lbl = QLabel("Central networks")
        net_lbl.setProperty("h3", True)
        ll.addWidget(net_lbl)
        self.net_list = QListWidget()
        self.net_list.itemSelectionChanged.connect(self._on_network_selected)
        ll.addWidget(self.net_list, 1)
        splitter.addWidget(left_card)

        right_card = QFrame()
        right_card.setProperty("card", True)
        rl = QVBoxLayout(right_card)
        rl.setContentsMargins(16, 12, 16, 14)
        rl.setSpacing(10)

        net_header = QHBoxLayout()
        self.net_title = QLabel("Select a network")
        self.net_title.setProperty("h2", True)
        net_header.addWidget(self.net_title)
        self.net_badge = StatusBadge("Private", p["accent"])
        self.net_badge.hide()
        net_header.addWidget(self.net_badge)
        net_header.addStretch(1)
        self.device_search = QLineEdit()
        self.device_search.setMaximumWidth(230)
        self.device_search.setPlaceholderText("Filter devices…")
        self.device_search.setClearButtonEnabled(True)
        self.device_search.textChanged.connect(self._render_members)
        net_header.addWidget(self.device_search)
        rl.addLayout(net_header)

        self.summary_lbl = QLabel("Enter your API key to view devices in your Central networks.")
        self.summary_lbl.setProperty("muted", True)
        rl.addWidget(self.summary_lbl)

        self.devices_table = QTableWidget(0, 6)
        self.devices_table.setHorizontalHeaderLabels(
            ["Device", "Node ID", "IP Assignments", "Status", "Last Seen", "Authorized"]
        )
        self.devices_table.verticalHeader().setVisible(False)
        self.devices_table.verticalHeader().setDefaultSectionSize(40)
        self.devices_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.devices_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.devices_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        h = self.devices_table.horizontalHeader()
        h.setSectionResizeMode(0, h.ResizeMode.Stretch)
        h.setSectionResizeMode(1, h.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, h.ResizeMode.ResizeToContents)
        for col in (3, 4, 5):
            h.setSectionResizeMode(col, h.ResizeMode.ResizeToContents)
        self.devices_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.devices_table.customContextMenuRequested.connect(self._devices_context_menu)
        rl.addWidget(self.devices_table, 1)
        splitter.addWidget(right_card)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([275, 850])
        lay.addWidget(splitter, 1)

    def set_palette(self, p: dict[str, str]) -> None:
        self._p = p

    def ensure_loaded(self) -> None:
        if self.demo:
            if not self._networks_loaded and not self._loading_networks:
                self.load_networks()
        elif self.client is not None and not self._networks_loaded and not self._loading_networks:
            self.load_networks()

    def refresh_current(self) -> None:
        if self.demo and self.client is None:
            self.client = DemoCentralClient()
        if self.client is None:
            self._set_status("Enter your API key and click Save & Connect first.", error=True)
            return
        nwid = self._current_nwid()
        self.load_networks(select_nwid=nwid)

    def _set_status(self, text: str, error: bool = False) -> None:
        color = self._p["danger"] if error else (self._p["success"] if text.startswith("Connected") else self._p["muted"])
        self.key_status.setText(text)
        self.key_status.setStyleSheet(f"color: {color}; font-size: 11px; background: transparent;")

    def _toggle_show_key(self) -> None:
        showing = self.key_input.echoMode() == QLineEdit.EchoMode.Normal
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password if showing else QLineEdit.EchoMode.Normal)
        self.show_btn.setText("Show" if showing else "Hide")

    def _make_client(self, key: str):
        if self.demo:
            return self.client or DemoCentralClient()
        if self._client_factory is not None:
            return self._client_factory(key)
        return CentralClient(key)

    def save_key(self) -> None:
        key = self.key_input.text().strip()
        if self.demo:
            self._notify("Demo mode: showing simulated Central devices", self._p["accent"])
            self.load_networks()
            return
        if not key:
            self._set_status("Enter an API token before saving.", error=True)
            return
        try:
            if self.key_store is not None:
                self.key_store.save(key)
        except CentralError as exc:
            self._set_status(str(exc), error=True)
            self._notify(str(exc), self._p["danger"])
            return
        self.client = self._make_client(key)
        self._networks_loaded = False
        self._loaded_members_nwid = None
        self._members = []
        self._set_status("API key saved (0600). Connecting to ZeroTier Central…")
        self._notify("Central API key saved", self._p["success"])
        self.load_networks()

    def clear_key(self) -> None:
        self.key_input.clear()
        self._networks = []
        self._members = []
        self._networks_loaded = False
        self._loaded_members_nwid = None
        self.net_list.clear()
        self._render_members()
        self.net_title.setText("Select a network")
        self.net_badge.hide()
        if self.demo:
            self.client = DemoCentralClient()
            self._set_status("Demo list cleared. Click Save & Connect or Refresh to load simulated devices again.")
        else:
            try:
                if self.key_store is not None:
                    self.key_store.clear()
            except CentralError as exc:
                self._notify(str(exc), self._p["danger"])
            self.client = None
            self._set_status("API key removed. Enter a new token to connect.")
        self.summary_lbl.setText("No API key active.")

    def load_networks(self, select_nwid: str | None = None) -> None:
        if self.client is None or self._loading_networks:
            return
        self._loading_networks = True
        self.refresh_btn.setEnabled(False)
        self._set_status("Loading networks from ZeroTier Central…")
        run_async(
            self.client.list_networks,
            on_result=lambda nets: self._on_networks(nets, select_nwid),
            on_error=self._on_networks_error,
            on_finished=self._finish_networks,
        )

    def _finish_networks(self) -> None:
        self._loading_networks = False
        self.refresh_btn.setEnabled(True)

    def _on_networks_error(self, exc: object) -> None:
        msg = str(exc) or "Failed to load Central networks."
        self._set_status(msg, error=True)
        self.summary_lbl.setText("Could not load devices.")
        self._notify(msg, self._p["danger"])

    def _on_networks(self, networks: list[dict], select_nwid: str | None) -> None:
        self._networks = networks
        self._networks_loaded = True
        self._set_status(f"Connected to ZeroTier Central — {len(networks)} networks available.")
        target = select_nwid
        if target not in {str(n.get("id")) for n in networks}:
            target = str(networks[0].get("id")) if networks else None

        self.net_list.blockSignals(True)
        self.net_list.clear()
        for net in networks:
            cfg = net.get("config") or {}
            name = cfg.get("name") or "Unnamed network"
            nwid = str(net.get("id") or "")
            count = net.get("totalMemberCount")
            count_text = f"{count} devices" if isinstance(count, int) else "devices"
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, nwid)
            row_w = QWidget()
            row_l = QVBoxLayout(row_w)
            row_l.setContentsMargins(4, 4, 4, 4)
            row_l.setSpacing(2)
            name_l = QLabel(str(name))
            name_l.setStyleSheet("font-weight: 700; background: transparent;")
            meta_l = QLabel(f"{nwid} · {count_text}")
            meta_l.setFont(mono_font(8))
            meta_l.setStyleSheet(f"color: {self._p['subtle']}; background: transparent;")
            row_l.addWidget(name_l)
            row_l.addWidget(meta_l)
            item.setSizeHint(QSize(0, 56))
            self.net_list.addItem(item)
            self.net_list.setItemWidget(item, row_w)
            if nwid == target:
                self.net_list.setCurrentItem(item)
        self.net_list.blockSignals(False)

        if target:
            self._select_network_by_id(target)
        else:
            self.net_title.setText("No networks in account")
            self.net_badge.hide()
            self.summary_lbl.setText("Your Central account has no networks.")
            self._members = []
            self._render_members()

    def _select_network_by_id(self, nwid: str) -> None:
        for i in range(self.net_list.count()):
            item = self.net_list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == nwid:
                self.net_list.blockSignals(True)
                self.net_list.setCurrentItem(item)
                self.net_list.blockSignals(False)
                break
        self._load_selected_network_details(nwid)

    def _on_network_selected(self) -> None:
        nwid = self._current_nwid()
        if nwid:
            self._load_selected_network_details(nwid)

    def _current_nwid(self) -> str | None:
        item = self.net_list.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _load_selected_network_details(self, nwid: str) -> None:
        net = next((n for n in self._networks if str(n.get("id")) == nwid), None)
        if not net:
            return
        cfg = net.get("config") or {}
        self.net_title.setText(cfg.get("name") or nwid)
        is_private = bool(cfg.get("private", True))
        self.net_badge.set_status("Private" if is_private else "Public", self._p["accent"] if is_private else self._p["warning"])
        self.net_badge.show()

        if self._loaded_members_nwid == nwid and self.client is not None:
            self._render_members()
            return

        if self.client is None:
            return
        self.summary_lbl.setText(f"Loading devices for {nwid}…")
        run_async(
            lambda n=nwid: self.client.list_members(n),
            on_result=lambda res, n=nwid: self._on_members(n, res),
            on_error=self._on_members_error,
        )

    def _on_members_error(self, exc: object) -> None:
        msg = str(exc) or "Failed to load devices from Central."
        self.summary_lbl.setText("Could not load devices: " + msg)
        self._notify(msg, self._p["danger"])

    def _on_members(self, nwid: str, members: list[dict]) -> None:
        if nwid != self._current_nwid():
            return
        self._members = members
        self._loaded_members_nwid = nwid
        self._render_members()

    def _filtered_members(self) -> list[dict]:
        query = self.device_search.text().strip().lower()
        result = []
        for m in self._members:
            hay = f"{m.get('name') or ''} {m.get('description') or ''} {m.get('nodeId') or ''} {' '.join(member_ip_list(m))}".lower()
            if query and query not in hay:
                continue
            result.append(m)
        return result

    def _update_summary(self, shown: int) -> None:
        online = sum(1 for m in self._members if member_is_online(m))
        auth = sum(1 for m in self._members if (m.get("config") or {}).get("authorized"))
        ts = datetime.now().strftime("%H:%M:%S")
        text = f"{len(self._members)} devices  ·  {online} online  ·  {auth} authorized  ·  updated {ts}"
        if shown != len(self._members):
            text += f"  ·  showing {shown}"
        self.summary_lbl.setText(text)

    def _render_members(self) -> None:
        if not hasattr(self, "devices_table"):
            return
        filtered = self._filtered_members()
        self.devices_table.setRowCount(len(filtered))
        for row, member in enumerate(filtered):
            node_id = str(member.get("nodeId") or "")
            name = str(member.get("name") or "") or "Unnamed device"
            desc = str(member.get("description") or "")
            client_ver = member.get("clientVersion") or ""
            phys = member.get("physicalAddress") or ""
            tip_parts = []
            if desc:
                tip_parts.append(desc)
            if phys:
                tip_parts.append(f"Public IP: {phys}")
            if client_ver:
                tip_parts.append(f"Client v{client_ver}")
            tip_parts.append("Right-click to copy IDs")

            name_item = QTableWidgetItem(name)
            nf = name_item.font()
            nf.setBold(True)
            name_item.setFont(nf)
            name_item.setToolTip("\n".join(tip_parts))

            id_item = QTableWidgetItem(node_id or "—")
            id_item.setFont(mono_font(10))
            id_item.setData(Qt.ItemDataRole.UserRole, node_id)

            ips = member_ip_list(member)
            ip_text = ", ".join(ips) if ips else "—"
            ip_item = QTableWidgetItem("")
            ip_item.setData(Qt.ItemDataRole.UserRole + 2, ip_text)
            if ips:
                ip_cell = QWidget()
                ic_h = QHBoxLayout(ip_cell)
                ic_h.setContentsMargins(0, 0, 4, 0)
                ic_h.setSpacing(8)
                ip_lbl = QLabel(ips[0] if len(ips) == 1 else ", ".join(ips))
                ip_lbl.setFont(mono_font(9))
                ip_lbl.setToolTip(", ".join(ips))
                ip_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                ic_h.addWidget(ip_lbl, 1)
                ping_btn = QPushButton("Ping")
                ping_btn.setProperty("small", True)
                ping_target = ips[0]
                ping_btn.setToolTip(f"Ping {ping_target} from this machine")
                ping_btn.clicked.connect(lambda _=False, b=ping_btn, target=ping_target: self._ping_ip(target, b))
                ic_h.addWidget(ping_btn)
            else:
                ip_cell = None

            online = member_is_online(member)
            status_item = QTableWidgetItem("Online" if online else "Offline")
            sf = status_item.font()
            sf.setBold(True)
            status_item.setFont(sf)
            status_item.setForeground(QColor(self._p["success"] if online else self._p["subtle"]))
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            seen_item = QTableWidgetItem(format_last_seen(member))
            seen_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            ts = member.get("lastSeen") or member.get("lastOnline")
            try:
                if ts and float(ts) > 0:
                    seen_item.setToolTip(datetime.fromtimestamp(float(ts) / 1000).strftime("%Y-%m-%d %H:%M:%S"))
            except (TypeError, ValueError, OSError):
                pass

            for col, item in enumerate((name_item, id_item, ip_item, status_item, seen_item)):
                self.devices_table.setItem(row, col, item)

            cfg = member.get("config") or {}
            auth = bool(cfg.get("authorized"))
            container = QWidget()
            ch = QHBoxLayout(container)
            ch.setContentsMargins(0, 0, 0, 0)
            ch.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sw = Switch(checked=auth, p=self._p)
            member_key = str(member.get("id") or node_id)
            nwid = str(member.get("networkId") or self._current_nwid() or "")
            sw.toggled.connect(
                lambda checked, sw=sw, n=nwid, mid=member_key: self._set_authorized(sw, n, mid, checked)
            )
            ch.addWidget(sw)
            old = self.devices_table.cellWidget(row, 5)
            if old is not None:
                old.hide()
                old.deleteLater()
            self.devices_table.setCellWidget(row, 5, container)

            old_ip = self.devices_table.cellWidget(row, 2)
            if old_ip is not None:
                old_ip.hide()
                old_ip.deleteLater()
            if ip_cell is not None:
                self.devices_table.setCellWidget(row, 2, ip_cell)

        self._update_summary(len(filtered))

    def _set_authorized(self, sw: Switch, nwid: str, member_id: str, authorized: bool) -> None:
        if self.client is None:
            sw.setChecked(not authorized)
            return
        sw.set_busy(True)
        action_word = "Authorizing" if authorized else "Deauthorizing"

        def ok(_res: object) -> None:
            for m in self._members:
                mid = str(m.get("id") or m.get("nodeId") or "")
                if mid == member_id or str(m.get("nodeId")) == member_id:
                    m.setdefault("config", {})["authorized"] = authorized
            sw.set_busy(False)
            sw.setChecked(authorized)
            self._update_summary(len(self._filtered_members()))
            self._notify(
                f"Device {member_id[-10:]} {'authorized' if authorized else 'deauthorized'}",
                self._p["success"],
            )

        def err(exc: object) -> None:
            sw.set_busy(False)
            sw.setChecked(not authorized)
            self._notify(str(exc) or f"{action_word} failed.", self._p["danger"])

        run_async(
            lambda: self.client.set_member_authorized(nwid, member_id, authorized),
            on_result=ok,
            on_error=err,
        )

    def _ping_ip(self, ip: str, btn: QPushButton | None = None) -> None:
        if btn is not None:
            try:
                btn.setEnabled(False)
            except RuntimeError:
                pass
        self._notify(f"Pinging {ip} from this machine…", self._p["accent"])

        def ok(res: dict) -> None:
            if btn is not None:
                try:
                    btn.setEnabled(True)
                except RuntimeError:
                    pass
            PingResultDialog(res, self._p, self).exec()

        def err(exc: object) -> None:
            if btn is not None:
                try:
                    btn.setEnabled(True)
                except RuntimeError:
                    pass
            self._notify(str(exc) or "Ping failed to run.", self._p["danger"])

        run_async(lambda: ping_address(ip), on_result=ok, on_error=err)

    def _devices_context_menu(self, pos) -> None:
        item = self.devices_table.itemAt(pos)
        if not item:
            return
        row = item.row()
        id_item = self.devices_table.item(row, 1)
        ip_item = self.devices_table.item(row, 2)
        node_id = id_item.text() if id_item else ""
        ips = (ip_item.data(Qt.ItemDataRole.UserRole + 2) or "—") if ip_item else "—"

        menu = QMenu(self)
        a_node = menu.addAction("Copy Node ID") if node_id and node_id != "—" else None
        a_ip = menu.addAction("Copy IP Address") if ips and ips != "—" else None
        action = menu.exec(self.devices_table.viewport().mapToGlobal(pos))
        if action is not None and action == a_node:
            QApplication.clipboard().setText(node_id)
            self._notify(f"Copied Node ID: {node_id}", self._p["success"])
        elif action is not None and a_ip is not None and action == a_ip:
            QApplication.clipboard().setText(ips)
            self._notify(f"Copied IP: {ips}", self._p["success"])
