from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from .icons import icon_pixmap, make_icon
from .theme import mono_font, network_status_indicator
from .widgets import StatusBadge, Switch

PREF_ITEMS = (
    ("allowManaged", "Allow Managed IP", "Use IP addresses assigned by ZeroTier"),
    ("allowDefault", "Default Route", "Route internet traffic through this network"),
    ("allowGlobal", "Global IP", "Allow global IP address assignments"),
    ("allowDNS", "Network DNS", "Apply DNS configuration from the network"),
)


class NetworkDetailPanel(QFrame):
    set_flag_requested = pyqtSignal(str, str, bool)
    toggle_interface_requested = pyqtSignal(str, bool)
    leave_requested = pyqtSignal(str)
    copy_requested = pyqtSignal(str)
    ping_requested = pyqtSignal(str)
    close_requested = pyqtSignal()

    def __init__(self, p: dict[str, str], parent: QWidget | None = None):
        super().__init__(parent)
        self.setProperty("card", True)
        self.setMinimumWidth(312)
        self.setMaximumWidth(380)
        self._p = p
        self._net: dict | None = None
        self._iface_info: dict = {}
        self._switches: dict[str, Switch] = {}
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedLayout()
        root.addLayout(self.stack)

        # Placeholder page
        placeholder = QWidget()
        pl = QVBoxLayout(placeholder)
        pl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pl.setContentsMargins(24, 24, 24, 24)
        ico = QLabel()
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico.setPixmap(icon_pixmap("network", self._p["subtle"], 36))
        title = QLabel("Select a network")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setProperty("h3", True)
        sub = QLabel("Choose a network on the left to inspect its\naddresses, interface and settings.")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setProperty("muted", True)
        sub.setWordWrap(True)
        pl.addWidget(ico)
        pl.addSpacing(10)
        pl.addWidget(title)
        pl.addWidget(sub)
        self.stack.addWidget(placeholder)

        # Detail page inside a scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        self.content_layout = QVBoxLayout(content)
        self.content_layout.setContentsMargins(20, 18, 20, 20)
        self.content_layout.setSpacing(12)
        scroll.setWidget(content)
        self.stack.addWidget(scroll)
        self._content = content
        self._populate_skeleton()

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                sub = item.layout()
                self._clear_layout(sub)
                sub.setParent(None)
                sub.deleteLater()

    def _populate_skeleton(self) -> None:
        self._clear_layout(self.content_layout)
        self._switches.clear()

        top_row = QHBoxLayout()
        self.status_badge = StatusBadge("OK", self._p["success"])
        top_row.addWidget(self.status_badge)
        top_row.addStretch(1)
        close_btn = QPushButton()
        close_btn.setProperty("flat", True)
        close_btn.setFixedSize(28, 28)
        close_btn.setIcon(make_icon("close", self._p["subtle"], 14))
        close_btn.setToolTip("Clear selection")
        close_btn.clicked.connect(self.close_requested)
        top_row.addWidget(close_btn)
        self.content_layout.addLayout(top_row)

        self.name_lbl = QLabel()
        self.name_lbl.setProperty("h2", True)
        self.name_lbl.setWordWrap(True)
        self.content_layout.addWidget(self.name_lbl)

        id_row = QHBoxLayout()
        id_row.setSpacing(6)
        self.id_lbl = QLabel()
        self.id_lbl.setFont(mono_font(10))
        self.id_lbl.setStyleSheet(f"color: {self._p['muted']}; background: transparent;")
        self.id_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        id_row.addWidget(self.id_lbl)
        copy_btn = QPushButton()
        copy_btn.setProperty("flat", True)
        copy_btn.setFixedSize(26, 26)
        copy_btn.setIcon(make_icon("copy", self._p["muted"], 14))
        copy_btn.setToolTip("Copy network ID")
        copy_btn.clicked.connect(lambda: self._net and self.copy_requested.emit(self._net.get("id") or ""))
        id_row.addWidget(copy_btn)
        id_row.addStretch(1)
        self.content_layout.addLayout(id_row)

        iface_label = QLabel("Interface link state")
        iface_label.setStyleSheet(
            f"color: {self._p['subtle']}; font-size: 10px; font-weight: 700; letter-spacing: 1px; background: transparent;"
        )
        self.content_layout.addWidget(iface_label)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.up_btn = QPushButton("Interface Up")
        self.up_btn.setToolTip("Bring this ZeroTier interface up (ip link set … up)")
        self.up_btn.clicked.connect(lambda: self._on_iface_button(True))
        btn_row.addWidget(self.up_btn, 1)
        self.down_btn = QPushButton("Interface Down")
        self.down_btn.setToolTip("Bring this ZeroTier interface down (ip link set … down)")
        self.down_btn.clicked.connect(lambda: self._on_iface_button(False))
        btn_row.addWidget(self.down_btn, 1)
        self.content_layout.addLayout(btn_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.leave_btn = QPushButton("Leave Network")
        self.leave_btn.setProperty("danger", True)
        self.leave_btn.setIcon(make_icon("leave", self._p["danger"], 15))
        self.leave_btn.clicked.connect(lambda: self._net and self.leave_requested.emit(self._net.get("id") or ""))
        action_row.addWidget(self.leave_btn)
        self.content_layout.addLayout(action_row)

        self.content_layout.addWidget(self._divider())

        self.content_layout.addWidget(self._section_label("ASSIGNED ADDRESSES"))
        self.ip_box = QVBoxLayout()
        self.ip_box.setSpacing(6)
        self.content_layout.addLayout(self.ip_box)

        self.content_layout.addSpacing(4)
        self.content_layout.addWidget(self._section_label("NETWORK SETTINGS"))
        for key, title, desc in PREF_ITEMS:
            row = QHBoxLayout()
            texts = QVBoxLayout()
            texts.setSpacing(2)
            t = QLabel(title)
            t.setStyleSheet("font-weight: 600; background: transparent;")
            d = QLabel(desc)
            d.setProperty("subtle", True)
            d.setStyleSheet(f"color: {self._p['subtle']}; font-size: 11px; background: transparent;")
            d.setWordWrap(True)
            texts.addWidget(t)
            texts.addWidget(d)
            row.addLayout(texts, 1)
            sw = Switch(p=self._p)
            sw.toggled.connect(lambda checked, k=key: self._on_switch(k, checked))
            self._switches[key] = sw
            row.addWidget(sw, 0, Qt.AlignmentFlag.AlignTop)
            self.content_layout.addLayout(row)

        self.content_layout.addSpacing(4)
        self.content_layout.addWidget(self._divider())
        self.content_layout.addWidget(self._section_label("DETAILS"))

        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(7)
        self.content_layout.addLayout(self.grid)
        self.content_layout.addStretch(1)

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {self._p['border_soft']}; border: none;")
        return line

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"color: {self._p['subtle']}; font-size: 10px; font-weight: 700; letter-spacing: 1px; background: transparent;"
        )
        return lbl

    def set_palette(self, p: dict[str, str]) -> None:
        self._p = p
        self._populate_skeleton()
        if self._net:
            self.show_network(self._net, self._iface_info)

    def _on_switch(self, key: str, checked: bool) -> None:
        if self._net:
            self.set_flag_requested.emit(self._net.get("id") or "", key, checked)

    def _on_iface_button(self, up: bool) -> None:
        if self._net:
            iface = self._net.get("portDeviceName") or ""
            self.toggle_interface_requested.emit(iface, up)

    def set_busy(self, busy: bool) -> None:
        for btn in (self.up_btn, self.down_btn, self.leave_btn):
            btn.setEnabled(not busy)

    def _refresh_iface_buttons(self) -> None:
        up = str(self._iface_info.get("state", "UP")).upper() == "UP"
        for btn, is_active in ((self.up_btn, up), (self.down_btn, not up)):
            btn.setProperty("active", is_active)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.up_btn.setToolTip(
            ("Interface is currently UP — click to bring up again\n" if up else "Bring this interface UP\n")
            + f"{self._net.get('portDeviceName', '') if self._net else ''}"
        )
        self.down_btn.setToolTip(
            ("Interface is currently DOWN — click to bring down again\n" if not up else "Bring this interface DOWN\n")
            + f"{self._net.get('portDeviceName', '') if self._net else ''}"
        )

    def show_network(self, net: dict, iface_info: dict) -> None:
        self._net = net
        self._iface_info = iface_info or {}
        self.stack.setCurrentIndex(1)

        status = net.get("status", "UNKNOWN")
        iface_state = str(self._iface_info.get("state", "UP")).upper()
        badge_text, badge_color = network_status_indicator(status, iface_state, self._p)
        self.status_badge.set_status(badge_text, badge_color)
        self.name_lbl.setText(net.get("name") or "Unnamed network")
        self.id_lbl.setText(net.get("id") or net.get("nwid") or "")

        self._refresh_iface_buttons()

        for key, sw in self._switches.items():
            sw.setChecked(bool(net.get(key, False)))

        self._clear_layout(self.ip_box)
        ips = net.get("assignedAddresses") or []
        if not ips:
            lbl = QLabel("No addresses assigned yet")
            lbl.setProperty("muted", True)
            lbl.setFont(mono_font(9))
            self.ip_box.addWidget(lbl)
        for ip in ips:
            chip = QFrame()
            chip.setStyleSheet(
                f"QFrame {{ background: {self._p['surface_alt']}; border: 1px solid {self._p['border_soft']}; border-radius: 8px; }}"
            )
            h = QHBoxLayout(chip)
            h.setContentsMargins(10, 6, 6, 6)
            lbl = QLabel(str(ip))
            lbl.setFont(mono_font(9))
            lbl.setStyleSheet("background: transparent; border: none;")
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            h.addWidget(lbl, 1)
            ping_btn = QPushButton("Ping")
            ping_btn.setProperty("small", True)
            ping_btn.setToolTip(f"Ping {ip} from this machine")
            ping_btn.clicked.connect(lambda _=False, value=str(ip): self.ping_requested.emit(value))
            h.addWidget(ping_btn)
            btn = QPushButton()
            btn.setProperty("flat", True)
            btn.setFixedSize(26, 24)
            btn.setIcon(make_icon("copy", self._p["subtle"], 13))
            btn.setToolTip("Copy address")
            btn.clicked.connect(lambda _=False, value=str(ip): self.copy_requested.emit(value))
            h.addWidget(btn)
            self.ip_box.addWidget(chip)

        self._clear_layout(self.grid)
        fields = (
            ("Interface", net.get("portDeviceName") or "—"),
            ("Link state", self._iface_info.get("state", "UNKNOWN")),
            ("Type", str(net.get("type", "—")).title()),
            ("MAC address", net.get("mac") or "—"),
            ("MTU", str(net.get("mtu") or "—")),
            ("DHCP", "Enabled" if net.get("dhcp") else "Disabled"),
            ("Bridge", "Yes" if net.get("bridge") else "No"),
        )
        for row, (label, value) in enumerate(fields):
            k = QLabel(label)
            k.setProperty("muted", True)
            v = QLabel(str(value))
            v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if label == "Link state":
                link_up = str(value).upper() == "UP"
                v.setStyleSheet(
                    f"color: {self._p['success'] if link_up else self._p['warning']}; font-weight: 700; background: transparent;"
                )
            if label in ("Interface", "MAC address"):
                v.setFont(mono_font(9))
            v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.grid.addWidget(k, row, 0, Qt.AlignmentFlag.AlignLeft)
            self.grid.addWidget(v, row, 1)

    def clear(self) -> None:
        self._net = None
        self.stack.setCurrentIndex(0)
