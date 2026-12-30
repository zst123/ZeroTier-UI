from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .backend import peer_top_ip, ping_address
from .central import CentralKeyStore
from .central_page import CentralPage
from .detail import NetworkDetailPanel
from .dialogs import AboutDialog, JoinDialog, PeerPathsDialog, PingResultDialog
from .icons import icon_pixmap, make_icon
from .theme import build_stylesheet, format_status, mono_font, palette, status_color
from .widgets import NetworkCard, StatusBadge
from .workers import run_async


class Toast(QFrame):
    def __init__(self, parent: QWidget, p: dict[str, str]):
        super().__init__(parent)
        self._p = p
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.layout_box = QHBoxLayout(self)
        self.layout_box.setContentsMargins(16, 11, 12, 11)
        self.layout_box.setSpacing(12)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        self.msg.setMaximumWidth(380)
        self.layout_box.addWidget(self.msg, 1)
        self.close_btn = QPushButton()
        self.close_btn.setProperty("flat", True)
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setIcon(make_icon("close", p["subtle"], 13))
        self.close_btn.clicked.connect(self.hide)
        self.layout_box.addWidget(self.close_btn)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text: str, color: str | None = None) -> None:
        color = color or self._p["accent"]
        self.setStyleSheet(
            f"QFrame {{ background: {self._p['surface']}; border: 1px solid {color}; "
            f"border-radius: 10px; }} QLabel {{ color: {self._p['text']}; }}"
        )
        self.msg.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        if parent:
            self.move(parent.width() - self.width() - 28, parent.height() - self.height() - 26)
        self.raise_()
        self.show()
        self.timer.start(4800)


class MainWindow(QMainWindow):
    def __init__(self, backend, history, theme_name: str = "dark", demo: bool = False):
        super().__init__()
        self.backend = backend
        self.history = history
        self.demo = demo
        self.settings = QSettings("zerotier-ui", "zerotier-ui")
        self.theme_name = theme_name
        self.p = palette(theme_name)
        self.snapshot: dict[str, Any] = {
            "service": "unknown",
            "info": {},
            "networks": [],
            "peers": [],
            "interfaces": {},
            "error": "",
            "permission_denied": False,
        }
        self.selected_nwid: str | None = None
        self._select_after_refresh: str | None = None
        self._refreshing = False
        self._refresh_queued = False
        self._queued_force_pk = False
        self._pending_ops = 0
        self.cards: dict[str, NetworkCard] = {}

        self.setWindowTitle("ZeroTier-UI" + (" (Demo)" if demo else ""))
        self.resize(1180, 760)
        self.setMinimumSize(980, 640)
        self.setWindowIcon(make_icon("logo", self.p["accent"], 64))
        self._apply_theme_stylesheet()
        self.build_ui()

        QShortcut(QKeySequence("F5"), self, activated=self.refresh)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.open_join_dialog)

        if self.demo:
            self._apply_snapshot(self.backend.get_snapshot())
        else:
            self._start_session_and_refresh()

    def _apply_theme_stylesheet(self) -> None:
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_stylesheet(self.p))

    def build_ui(self) -> None:
        old_central = self.centralWidget()
        central = QWidget()
        central.setObjectName("root")
        self.central = central
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(central)
        if old_central is not None:
            old_central.deleteLater()

        root.addWidget(self._build_sidebar())

        self.content_host = QWidget()
        content_outer = QVBoxLayout(self.content_host)
        content_outer.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_networks_page())
        self.stack.addWidget(self._build_peers_page())
        self.central_page = CentralPage(
            self.p,
            demo=self.demo,
            key_store=CentralKeyStore() if not self.demo else None,
            notify=lambda text, color=None: self.toast.show_message(text, color),
        )
        self.stack.addWidget(self.central_page)
        content_outer.addWidget(self.stack)
        root.addWidget(self.content_host, 1)

        self.toast = Toast(central, self.p)
        self._apply_nav_state(self.stack.currentIndex())
        self._update_service_widgets()

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(232)
        lay = QVBoxLayout(sidebar)
        lay.setContentsMargins(18, 22, 18, 18)
        lay.setSpacing(8)

        brand = QHBoxLayout()
        brand.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(icon_pixmap("logo", self.p["accent"], 32))
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        t = QLabel("ZeroTier-UI")
        t.setObjectName("brandTitle")
        s = QLabel("Network Manager")
        s.setObjectName("brandSub")
        names.addWidget(t)
        names.addWidget(s)
        brand.addLayout(names)
        brand.addStretch(1)
        lay.addLayout(brand)
        lay.addSpacing(24)

        menu_lbl = QLabel("MANAGE")
        menu_lbl.setStyleSheet(
            f"color: {self.p['subtle']}; font-size: 10px; font-weight: 700; letter-spacing: 1.2px; margin-left: 6px;"
        )
        lay.addWidget(menu_lbl)
        lay.addSpacing(2)

        self.nav_group = QButtonGroup(self)
        self.nav_buttons: list[QPushButton] = []
        for idx, (icon_name, label) in enumerate((("network", "Networks"), ("peers", "Peers"), ("cloud", "Central"))):
            btn = QPushButton("  " + label)
            btn.setProperty("nav", True)
            btn.setCheckable(True)
            btn.setIconSize(QSize(19, 19))
            btn.setFixedHeight(44)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)
            lay.addWidget(btn)
        self.nav_buttons[0].setChecked(True)

        lay.addStretch(1)

        service_card = QFrame()
        service_card.setProperty("card", True)
        sc = QVBoxLayout(service_card)
        sc.setContentsMargins(14, 12, 14, 14)
        sc.setSpacing(8)
        sc_title = QLabel("ZEROTIER SERVICE")
        sc_title.setStyleSheet(
            f"color: {self.p['subtle']}; font-size: 10px; font-weight: 700; letter-spacing: 0.8px;"
        )
        sc.addWidget(sc_title)
        badge_row = QHBoxLayout()
        self.service_badge = StatusBadge("Active", self.p["success"])
        badge_row.addWidget(self.service_badge)
        badge_row.addStretch(1)
        sc.addLayout(badge_row)
        self.service_btn = QPushButton("Stop service")
        self.service_btn.setProperty("danger", True)
        self.service_btn.clicked.connect(self._toggle_service)
        sc.addWidget(self.service_btn)
        lay.addWidget(service_card)
        lay.addSpacing(10)

        utils = QHBoxLayout()
        utils.setSpacing(8)
        self.theme_btn = QPushButton()
        self.theme_btn.setProperty("iconBtn", True)
        self.theme_btn.clicked.connect(self._toggle_theme)
        self._style_theme_btn()

        central_btn = QPushButton()
        central_btn.setProperty("iconBtn", True)
        central_btn.setIcon(make_icon("external", self.p["muted"], 17))
        central_btn.setToolTip("Open ZeroTier Central (my.zerotier.com)")
        central_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://my.zerotier.com")))

        about_btn = QPushButton()
        about_btn.setProperty("iconBtn", True)
        about_btn.setIcon(make_icon("info", self.p["muted"], 17))
        about_btn.setToolTip("About ZeroTier-UI")
        about_btn.clicked.connect(lambda: AboutDialog(self.p, self).exec())

        utils.addWidget(self.theme_btn)
        utils.addWidget(central_btn)
        utils.addWidget(about_btn)
        utils.addStretch(1)
        lay.addLayout(utils)
        return sidebar

    def _style_theme_btn(self) -> None:
        is_dark = self.theme_name == "dark"
        self.theme_btn.setIcon(make_icon("sun" if is_dark else "moon", self.p["muted"], 17))
        self.theme_btn.setToolTip("Switch to light theme" if is_dark else "Switch to dark theme")

    def _switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, b in enumerate(self.nav_buttons):
            b.setChecked(i == index)
        self._apply_nav_state(index)
        if index == 2 and hasattr(self, "central_page"):
            self.central_page.ensure_loaded()

    def _apply_nav_state(self, active: int) -> None:
        for i, b in enumerate(self.nav_buttons):
            b.setChecked(i == active)
            color = self.p["accent"] if i == active else self.p["muted"]
            name = ("network", "peers", "cloud")[i]
            b.setIcon(make_icon(name, color, 19))

    def _build_networks_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 24, 24, 24)
        lay.setSpacing(14)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(3)
        title = QLabel("Networks")
        title.setProperty("h1", True)
        self.node_subtitle = QLabel("Connecting to ZeroTier…")
        self.node_subtitle.setProperty("muted", True)
        title_box.addWidget(title)
        title_box.addWidget(self.node_subtitle)
        header.addLayout(title_box)
        header.addStretch(1)

        self.refresh_btn = QPushButton()
        self.refresh_btn.setProperty("iconBtn", True)
        self.refresh_btn.setIcon(make_icon("refresh", self.p["muted"], 17))
        self.refresh_btn.setToolTip("Refresh networks and peers (F5)")
        self.refresh_btn.clicked.connect(lambda: self.refresh())
        header.addWidget(self.refresh_btn)

        self.join_btn = QPushButton("Join Network")
        self.join_btn.setProperty("primary", True)
        self.join_btn.setIcon(make_icon("plus", self.p["on_accent"], 16))
        self.join_btn.setIconSize(QSize(16, 16))
        self.join_btn.clicked.connect(self.open_join_dialog)
        header.addWidget(self.join_btn)
        lay.addLayout(header)

        self.banner = QFrame()
        self.banner.setProperty("banner", "warning")
        bh = QHBoxLayout(self.banner)
        bh.setContentsMargins(14, 11, 12, 11)
        bh.setSpacing(10)
        self.banner_icon = QLabel()
        bh.addWidget(self.banner_icon)
        self.banner_label = QLabel()
        self.banner_label.setWordWrap(True)
        self.banner_label.setStyleSheet("background: transparent;")
        bh.addWidget(self.banner_label, 1)
        self.banner_extra = QPushButton()
        self.banner_extra.setVisible(False)
        self.banner_extra.clicked.connect(self._grant_access)
        bh.addWidget(self.banner_extra)
        self.banner_action = QPushButton()
        self.banner_action.clicked.connect(self._on_banner_action)
        bh.addWidget(self.banner_action)
        self._banner_action_fn = None
        self.banner.hide()
        lay.addWidget(self.banner)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(12)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(10)
        self.net_search = QLineEdit()
        self.net_search.setPlaceholderText("Filter by name, ID, interface or IP…")
        self.net_search.setClearButtonEnabled(True)
        self.net_search.addAction(make_icon("search", self.p["subtle"], 15), QLineEdit.ActionPosition.LeadingPosition)
        self.net_search.textChanged.connect(self._render_cards)
        filter_row.addWidget(self.net_search, 1)

        self.net_filter = QComboBox()
        self.net_filter.addItems(["All networks", "Connected", "Issues", "Interface down"])
        self.net_filter.currentIndexChanged.connect(self._render_cards)
        filter_row.addWidget(self.net_filter)
        ll.addLayout(filter_row)

        self.cards_scroll = QScrollArea()
        self.cards_scroll.setWidgetResizable(True)
        self.cards_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.cards_host = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_host)
        self.cards_layout.setContentsMargins(0, 0, 8, 0)
        self.cards_layout.setSpacing(10)
        self.cards_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.cards_scroll.setWidget(self.cards_host)
        ll.addWidget(self.cards_scroll, 1)

        self.detail = NetworkDetailPanel(self.p)
        self.detail.set_flag_requested.connect(self._set_flag)
        self.detail.toggle_interface_requested.connect(self._toggle_interface)
        self.detail.leave_requested.connect(self.confirm_leave)
        self.detail.copy_requested.connect(self._copy_text)
        self.detail.ping_requested.connect(self._ping_address)
        self.detail.close_requested.connect(self._clear_selection)

        self.splitter.addWidget(left)
        self.splitter.addWidget(self.detail)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([780, 340])
        lay.addWidget(self.splitter, 1)
        return page

    def _build_peers_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 24, 24, 24)
        lay.setSpacing(14)

        header = QHBoxLayout()
        tb = QVBoxLayout()
        tb.setSpacing(3)
        title = QLabel("Peers")
        title.setProperty("h1", True)
        self.peers_subtitle = QLabel("Nodes known to your ZeroTier service")
        self.peers_subtitle.setProperty("muted", True)
        tb.addWidget(title)
        tb.addWidget(self.peers_subtitle)
        header.addLayout(tb)
        header.addStretch(1)

        self.paths_btn = QPushButton("View Paths")
        self.paths_btn.setEnabled(False)
        self.paths_btn.clicked.connect(self.open_selected_peer_paths)
        header.addWidget(self.paths_btn)

        peer_refresh = QPushButton()
        peer_refresh.setProperty("iconBtn", True)
        peer_refresh.setIcon(make_icon("refresh", self.p["muted"], 17))
        peer_refresh.setToolTip("Refresh peers (F5)")
        peer_refresh.clicked.connect(lambda: self.refresh())
        header.addWidget(peer_refresh)
        lay.addLayout(header)

        filters = QHBoxLayout()
        filters.setSpacing(10)
        self.peer_search = QLineEdit()
        self.peer_search.setPlaceholderText("Filter peers by address, IP or version…")
        self.peer_search.setClearButtonEnabled(True)
        self.peer_search.addAction(make_icon("search", self.p["subtle"], 15), QLineEdit.ActionPosition.LeadingPosition)
        self.peer_search.textChanged.connect(self._render_peers)
        filters.addWidget(self.peer_search, 1)

        self.role_filter = QComboBox()
        self.role_filter.addItems(["All roles", "LEAF", "PLANET", "MOON"])
        self.role_filter.currentIndexChanged.connect(self._render_peers)
        filters.addWidget(self.role_filter)
        lay.addLayout(filters)

        self.peers_table = QTableWidget(0, 6)
        self.peers_table.setHorizontalHeaderLabels(["Address", "IP Address", "Role", "Version", "Latency", "Paths"])
        self.peers_table.verticalHeader().setVisible(False)
        self.peers_table.verticalHeader().setDefaultSectionSize(42)
        self.peers_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.peers_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.peers_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.peers_table.setSortingEnabled(False)
        self.peers_table.itemDoubleClicked.connect(lambda _item: self.open_selected_peer_paths())
        self.peers_table.itemSelectionChanged.connect(
            lambda: self.paths_btn.setEnabled(len(self.peers_table.selectedItems()) > 0)
        )
        h = self.peers_table.horizontalHeader()
        h.setSectionResizeMode(0, h.ResizeMode.Stretch)
        for col in range(1, 6):
            h.setSectionResizeMode(col, h.ResizeMode.ResizeToContents)
        lay.addWidget(self.peers_table, 1)
        return page

    # ------------------------------------------------------------------ data

    def refresh(self, force_pkexec: bool = False) -> None:
        if self._refreshing:
            self._refresh_queued = True
            self._queued_force_pk = self._queued_force_pk or force_pkexec
            return
        self._refreshing = True
        self.refresh_btn.setEnabled(False)
        run_async(
            lambda: self.backend.get_snapshot(force_pkexec=force_pkexec),
            on_result=self._apply_snapshot,
            on_error=self._on_refresh_error,
            on_finished=self._finish_refresh,
        )

    def _finish_refresh(self) -> None:
        self._refreshing = False
        if hasattr(self, "refresh_btn"):
            self.refresh_btn.setEnabled(True)
        if self._refresh_queued:
            force_pk = self._queued_force_pk
            self._refresh_queued = False
            self._queued_force_pk = False
            self.refresh(force_pkexec=force_pk)

    def _on_refresh_error(self, exc: object) -> None:
        self.toast.show_message(str(exc) or "Failed to refresh ZeroTier data.", self.p["danger"])

    def _apply_snapshot(self, snap: dict[str, Any]) -> None:
        self.snapshot = snap
        networks = snap.get("networks") or []
        self.history.update_names(networks)

        if self._select_after_refresh:
            self.selected_nwid = self._select_after_refresh
            self._select_after_refresh = None

        ids = {n.get("id") or n.get("nwid") for n in networks}
        if self.selected_nwid not in ids:
            self.selected_nwid = (networks[0].get("id") or networks[0].get("nwid")) if networks else None

        info = snap.get("info") or {}
        service = snap.get("service", "unknown")
        node = info.get("address") or "—"
        version = info.get("version") or "—"
        online = "Online" if info.get("online", service == "active") else "Offline"
        self.node_subtitle.setText(f"Node {node}   ·   v{version}   ·   {online}")

        self._update_service_widgets()
        self._update_banner()
        self._render_cards()
        self._render_peers()
        self._refresh_detail()

    def _update_service_widgets(self) -> None:
        if not hasattr(self, "service_badge"):
            return
        state = str(self.snapshot.get("service", "unknown"))
        active = state == "active"
        label = state.capitalize() if state else "Unknown"
        self.service_badge.set_status(label, self.p["success"] if active else self.p["warning"])
        self.service_btn.setText("Stop service" if active else "Start service")
        self.service_btn.setProperty("danger", active)
        self.service_btn.style().unpolish(self.service_btn)
        self.service_btn.style().polish(self.service_btn)

    def _update_banner(self) -> None:
        if not hasattr(self, "banner"):
            return
        state = self.snapshot.get("service", "unknown")
        error = self.snapshot.get("error") or ""
        self.banner_action.setEnabled(True)
        self.banner_extra.setVisible(False)
        self._banner_action_fn = None

        if state not in ("active", "activating"):
            self.banner.setProperty("banner", "warning")
            self.banner_label.setText(f"The zerotier-one service is {state}. Start it to manage networks and peers.")
            self.banner_icon.setPixmap(icon_pixmap("alert", self.p["warning"], 20))
            self.banner_action.setText("Start service")
            self._banner_action_fn = lambda: self._control_service("start")
            self.banner.show()
        elif error:
            is_perm = bool(self.snapshot.get("permission_denied"))
            kind = "danger" if is_perm else "warning"
            color = self.p["danger"] if is_perm else self.p["warning"]
            self.banner.setProperty("banner", kind)
            self.banner_label.setText(error if len(error) < 280 else error[:277] + "…")
            self.banner_icon.setPixmap(icon_pixmap("alert", color, 20))
            self.banner_action.setText("Authorize" if is_perm else "Retry")
            self._banner_action_fn = self.authorize_session if is_perm else self.refresh
            if is_perm and not self.demo:
                self.banner_extra.setText("Set up password-free access")
                self.banner_extra.setVisible(True)
            self.banner.show()
        else:
            self.banner.hide()
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)

    def _on_banner_action(self) -> None:
        if self._banner_action_fn:
            self._banner_action_fn()

    def _filtered_networks(self) -> list[dict]:
        query = self.net_search.text().strip().lower() if hasattr(self, "net_search") else ""
        mode = self.net_filter.currentIndex() if hasattr(self, "net_filter") else 0
        result = []
        for net in self.snapshot.get("networks") or []:
            nwid = net.get("id") or net.get("nwid") or ""
            iface = net.get("portDeviceName") or ""
            iface_state = (self.snapshot.get("interfaces", {}).get(iface, {}) or {}).get("state", "UNKNOWN").upper()
            status = str(net.get("status", "")).upper()
            ips = " ".join(net.get("assignedAddresses") or [])
            hay = f"{net.get('name') or ''} {nwid} {iface} {ips}".lower()
            if query and query not in hay:
                continue
            if mode == 1 and not (status == "OK" and iface_state == "UP"):
                continue
            if mode == 2 and not (status != "OK" or iface_state == "DOWN"):
                continue
            if mode == 3 and iface_state != "DOWN":
                continue
            result.append(net)
        return result

    def _clear_layout_widgets(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                sub = item.layout()
                self._clear_layout_widgets(sub)
                sub.setParent(None)
                sub.deleteLater()

    def _render_cards(self) -> None:
        if not hasattr(self, "cards_layout"):
            return
        self._clear_layout_widgets(self.cards_layout)
        self.cards.clear()

        filtered = self._filtered_networks()
        interfaces = self.snapshot.get("interfaces", {}) or {}
        if not filtered:
            empty = QFrame()
            empty.setProperty("card", True)
            el = QVBoxLayout(empty)
            el.setAlignment(Qt.AlignmentFlag.AlignCenter)
            el.setContentsMargins(30, 44, 30, 44)
            ico = QLabel()
            ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ico.setPixmap(icon_pixmap("network", self.p["subtle"], 34))
            el.addWidget(ico)
            el.addSpacing(8)
            has_any = bool(self.snapshot.get("networks"))
            t = QLabel("No matching networks" if has_any else "Not connected to any networks")
            t.setProperty("h3", True)
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            el.addWidget(t)
            s = QLabel("Adjust your filter above." if has_any else "Click “Join Network” to add a ZeroTier network.")
            s.setProperty("muted", True)
            s.setAlignment(Qt.AlignmentFlag.AlignCenter)
            el.addWidget(s)
            el.addSpacing(12)
            if not has_any:
                jb = QPushButton("Join Network")
                jb.setProperty("primary", True)
                jb.clicked.connect(self.open_join_dialog)
                el.addWidget(jb, 0, Qt.AlignmentFlag.AlignCenter)
            self.cards_layout.addWidget(empty)
            return

        for net in filtered:
            nwid = net.get("id") or net.get("nwid") or ""
            iface = net.get("portDeviceName") or ""
            iface_state = (interfaces.get(iface) or {}).get("state", "UNKNOWN")
            card = NetworkCard(net, iface_state, self.p, selected=(nwid == self.selected_nwid))
            card.clicked_card.connect(self.select_network)
            card.toggle_interface.connect(self._toggle_interface)
            card.copy_id.connect(self._copy_text)
            card.leave_requested.connect(self.confirm_leave)
            self.cards[nwid] = card
            self.cards_layout.addWidget(card)

    def _refresh_detail(self) -> None:
        if not hasattr(self, "detail"):
            return
        net = self._find_network(self.selected_nwid) if self.selected_nwid else None
        if net is None:
            self.detail.clear()
            return
        iface = net.get("portDeviceName") or ""
        iface_info = (self.snapshot.get("interfaces", {}) or {}).get(iface, {})
        self.detail.show_network(net, iface_info)

    def _find_network(self, nwid: str | None) -> dict | None:
        if not nwid:
            return None
        for net in self.snapshot.get("networks") or []:
            if (net.get("id") or net.get("nwid")) == nwid:
                return net
        return None

    def select_network(self, nwid: str) -> None:
        self.selected_nwid = nwid
        for cid, card in self.cards.items():
            card.set_selected(cid == nwid)
        self._refresh_detail()

    def _clear_selection(self) -> None:
        self.selected_nwid = None
        for card in self.cards.values():
            card.set_selected(False)
        self.detail.clear()

    # ------------------------------------------------------------------ peers

    def _render_peers(self) -> None:
        if not hasattr(self, "peers_table"):
            return
        query = self.peer_search.text().strip().lower()
        role_filter = self.role_filter.currentText()
        peers = []
        for peer in self.snapshot.get("peers") or []:
            role = str(peer.get("role", ""))
            addr = str(peer.get("address", ""))
            ver = str(peer.get("version", ""))
            if role_filter != "All roles" and role != role_filter:
                continue
            ip = peer_top_ip(peer)
            if query and query not in f"{addr} {ip} {ver} {role}".lower():
                continue
            peers.append(peer)

        peers.sort(
            key=lambda p: (
                str(p.get("role", "")) != "PLANET",
                p.get("latency") if isinstance(p.get("latency"), (int, float)) and p.get("latency") >= 0 else 99999,
            )
        )
        selected_addr = self._selected_peer_address()

        self.peers_table.setRowCount(len(peers))
        for row, peer in enumerate(peers):
            addr = str(peer.get("address") or "")
            role = str(peer.get("role") or "—")
            ver = str(peer.get("version") or "—")
            if ver == "-1.-1.-1":
                ver = "—"
            lat = peer.get("latency", -1)
            has_lat = isinstance(lat, (int, float)) and lat >= 0

            ip = peer_top_ip(peer)
            a_item = QTableWidgetItem(addr)
            a_item.setFont(mono_font(10))
            a_item.setData(Qt.ItemDataRole.UserRole, peer)

            ip_item = QTableWidgetItem(ip)
            ip_item.setFont(mono_font(10))
            ip_item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            ip_item.setToolTip("Primary peer IP endpoint — double-click the row for all paths")

            r_item = QTableWidgetItem(role)
            r_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            r_item.setForeground(QColor(self.p["accent"] if role != "PLANET" else self.p["success"]))
            rf = r_item.font()
            rf.setBold(True)
            r_item.setFont(rf)

            v_item = QTableWidgetItem(ver)
            v_item.setForeground(QColor(self.p["muted"]))

            lat_text = f"{int(lat)} ms" if has_lat else "—"
            l_item = QTableWidgetItem(lat_text)
            l_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if has_lat:
                color = self.p["success"] if lat < 60 else (self.p["warning"] if lat < 180 else self.p["danger"])
                l_item.setForeground(QColor(color))

            paths_count = len(peer.get("paths") or [])
            p_item = QTableWidgetItem(str(paths_count))
            p_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            p_item.setToolTip("Double-click to inspect paths")

            for col, item in enumerate((a_item, ip_item, r_item, v_item, l_item, p_item)):
                self.peers_table.setItem(row, col, item)
            if addr == selected_addr:
                self.peers_table.selectRow(row)

        count = len(self.snapshot.get("peers") or [])
        shown = len(peers)
        self.peers_subtitle.setText(
            f"{count} peers" + (f"  ·  showing {shown}" if shown != count else "") + "  ·  double-click a peer to inspect paths"
        )

    def _selected_peer_address(self) -> str | None:
        items = self.peers_table.selectedItems() if hasattr(self, "peers_table") else []
        for item in items:
            if item.column() == 0:
                return item.text()
        row = self.peers_table.currentRow() if hasattr(self, "peers_table") else -1
        if row >= 0 and self.peers_table.item(row, 0):
            return self.peers_table.item(row, 0).text()
        return None

    def _selected_peer(self) -> dict | None:
        addr = self._selected_peer_address()
        if not addr:
            return None
        for peer in self.snapshot.get("peers") or []:
            if str(peer.get("address")) == addr:
                return peer
        return None

    def open_selected_peer_paths(self) -> None:
        peer = self._selected_peer()
        if peer:
            PeerPathsDialog(peer, self.p, self).exec()

    # ------------------------------------------------------------------ actions

    def _ping_address(self, ip: str) -> None:
        clean = ip.split("/", 1)[0]
        self.toast.show_message(f"Pinging {clean} from this machine…", self.p["accent"])
        run_async(
            lambda: ping_address(ip),
            on_result=lambda res: PingResultDialog(res, self.p, self).exec(),
            on_error=lambda exc: self.toast.show_message(str(exc) or "Ping failed to run.", self.p["danger"]),
        )

    def _copy_text(self, text: str) -> None:
        QApplication.clipboard().setText(text)
        label = "Network ID" if len(text) == 16 else "Address"
        self.toast.show_message(f"{label} copied to clipboard: {text}", self.p["success"])

    def open_join_dialog(self) -> None:
        joined_ids = {str(n.get("id") or n.get("nwid")) for n in self.snapshot.get("networks") or []}
        dlg = JoinDialog(self.p, self.history.sorted_items(), joined_ids, self)
        dlg.on_remove_history = self.history.remove
        if dlg.exec() == JoinDialog.DialogCode.Accepted:
            nwid = dlg.network_id()
            use_default = dlg.use_default_route()
            self.join_btn.setEnabled(False)
            self.join_btn.setText("Joining…")

            def do_join():
                out = self.backend.join(nwid)
                if use_default:
                    self.backend.set_flag(nwid, "allowDefault", True)
                return out

            def ok(_res):
                self.history.record_join(nwid)
                self._select_after_refresh = nwid
                self.toast.show_message(f"Joined network {nwid}", self.p["success"])
                self.refresh()

            def done():
                self.join_btn.setEnabled(True)
                self.join_btn.setText("Join Network")

            run_async(do_join, on_result=ok, on_error=self._action_error, on_finished=done)

    def confirm_leave(self, nwid: str) -> None:
        net = self._find_network(nwid) or {}
        name = net.get("name") or "Unnamed network"
        box = QMessageBox(self)
        box.setWindowTitle("Leave network")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(f"Leave “{name}”?")
        box.setInformativeText(
            f"Network ID: {nwid}\nYour device will disconnect from this ZeroTier network."
        )
        leave_btn = box.addButton("Leave Network", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not leave_btn:
            return

        run_async(
            lambda: self.backend.leave(nwid),
            on_result=lambda _r: self._after_leave(nwid),
            on_error=self._action_error,
        )

    def _after_leave(self, nwid: str) -> None:
        self.toast.show_message(f"Left network {nwid}", self.p["success"])
        if self.selected_nwid == nwid:
            self.selected_nwid = None
        self.refresh()

    def _set_flag(self, nwid: str, flag: str, enabled: bool) -> None:
        net = self._find_network(nwid)
        if net is not None:
            net[flag] = enabled

        def on_err(exc: object):
            self._action_error(exc)
            self.refresh()

        run_async(
            lambda: self.backend.set_flag(nwid, flag, enabled),
            on_result=lambda _r: self.toast.show_message("Network setting updated", self.p["success"]),
            on_error=on_err,
        )

    def _toggle_interface(self, iface: str, up: bool) -> None:
        if not iface:
            return
        if hasattr(self, "detail"):
            self.detail.set_busy(True)
        state_label = "UP" if up else "DOWN"

        def ok(_res: object) -> None:
            iface_map = self.snapshot.setdefault("interfaces", {})
            entry = dict(iface_map.get(iface) or {})
            entry["state"] = state_label
            iface_map[iface] = entry
            self._render_cards()
            self._refresh_detail()
            self.toast.show_message(f"Interface {iface} is now {state_label}", self.p["success"])
            self.refresh()

        def err(exc: object) -> None:
            self._action_error(exc)
            self.refresh()

        def done() -> None:
            if hasattr(self, "detail"):
                self.detail.set_busy(False)

        run_async(
            lambda: self.backend.set_interface(iface, up),
            on_result=ok,
            on_error=err,
            on_finished=done,
        )

    def _toggle_service(self) -> None:
        current = str(self.snapshot.get("service", "unknown"))
        action = "stop" if current == "active" else "start"
        if action == "stop":
            box = QMessageBox(self)
            box.setWindowTitle("Stop ZeroTier service")
            box.setIcon(QMessageBox.Icon.Question)
            box.setText("Stop the zerotier-one service?")
            box.setInformativeText("All ZeroTier networks on this device will be disconnected until it is started again.")
            btn = box.addButton("Stop Service", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is not btn:
                return
        self._control_service(action)

    def _control_service(self, action: str) -> None:
        self.service_btn.setEnabled(False)

        def done():
            self.service_btn.setEnabled(True)
            self.refresh()

        run_async(
            lambda: self.backend.control_service(action),
            on_result=lambda _r: self.toast.show_message(f"Service {action} command completed", self.p["success"]),
            on_error=self._action_error,
            on_finished=done,
        )

    def _grant_access(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("Password-free ZeroTier access")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText("Allow this user to access ZeroTier without admin prompts?")
        box.setInformativeText(
            "This adds your account to the 'zerotier-one' group and makes authtoken.secret "
            "readable by that group. You will need to log out and back in afterwards.\n\n"
            "Until you log back in, ZeroTier-UI will continue using admin prompts (pkexec)."
        )
        ok_btn = box.addButton("Grant Access", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not ok_btn:
            return
        run_async(
            lambda: self.backend.grant_user_access(),
            on_result=lambda msg: self.toast.show_message(str(msg), self.p["success"]),
            on_error=self._action_error,
            on_finished=self.refresh,
        )

    def _action_error(self, exc: object) -> None:
        self.toast.show_message(str(exc) or "Operation failed.", self.p["danger"])

    def _toggle_theme(self) -> None:
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.p = palette(self.theme_name)
        self.settings.setValue("theme", self.theme_name)
        self.setWindowIcon(make_icon("logo", self.p["accent"], 64))
        self._apply_theme_stylesheet()
        self.build_ui()
        self._apply_snapshot(self.snapshot)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.move(self.width() - self.toast.width() - 28, self.height() - self.toast.height() - 26)

    def _start_session_and_refresh(self) -> None:
        self.banner.setProperty("banner", "warning")
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        self.banner_icon.setPixmap(icon_pixmap("shield", self.p["accent"], 20))
        self.banner_label.setText("Starting the shared administrator session — approve the password prompt once to enable all actions.")
        self.banner_action.setText("Authorizing…")
        self.banner_action.setEnabled(False)
        self.banner_extra.setVisible(False)
        self.banner.show()

        run_async(
            self.backend.start_privileged_session,
            on_result=lambda _ok: self.refresh(),
            on_error=self._on_session_error,
            on_finished=lambda: self.banner_action.setEnabled(True),
        )

    def _on_session_error(self, exc: object) -> None:
        self.toast.show_message(str(exc) or "Administrator session was not started.", self.p["danger"])
        self.refresh()

    def authorize_session(self) -> None:
        self._start_session_and_refresh()

    def closeEvent(self, event) -> None:
        self.backend.close_session()
        try:
            self.history.save()
        except OSError:
            pass
        super().closeEvent(event)
