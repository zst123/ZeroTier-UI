from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import QRegularExpression, Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QRegularExpressionValidator
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from . import __version__
from .icons import icon_pixmap
from .theme import mono_font
from .widgets import StatusBadge


class JoinDialog(QDialog):
    def __init__(self, p: dict[str, str], history_items: list[tuple[str, dict]], joined_ids: set[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Join Network")
        self.setModal(True)
        self.setMinimumWidth(540)
        self._p = p

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(14)

        header = QHBoxLayout()
        ico = QLabel()
        ico.setPixmap(icon_pixmap("network", p["accent"], 26))
        header.addWidget(ico)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Join a network")
        title.setProperty("h2", True)
        sub = QLabel("Enter a 16-character ZeroTier network ID or pick one from your history.")
        sub.setProperty("muted", True)
        title_box.addWidget(title)
        title_box.addWidget(sub)
        header.addLayout(title_box, 1)
        layout.addLayout(header)

        entry_row = QHBoxLayout()
        entry_row.setSpacing(8)
        self.entry = QLineEdit()
        self.entry.setFont(mono_font(12))
        self.entry.setMaxLength(16)
        self.entry.setPlaceholderText("e.g. af78bf943682f580")
        self.entry.setClearButtonEnabled(True)
        validator = QRegularExpressionValidator(QRegularExpression("^[0-9a-fA-F]{0,16}$"), self)
        self.entry.setValidator(validator)
        self.entry.textChanged.connect(self._validate)
        self.entry.returnPressed.connect(self._try_join)
        entry_row.addWidget(self.entry, 1)

        paste_btn = QPushButton("Paste")
        paste_btn.clicked.connect(self._paste)
        entry_row.addWidget(paste_btn)
        layout.addLayout(entry_row)

        self.validation_lbl = QLabel("Network IDs contain 16 hexadecimal characters (0–9, a–f).")
        self.validation_lbl.setStyleSheet(f"color: {p['subtle']}; font-size: 11px; background: transparent;")
        layout.addWidget(self.validation_lbl)

        self.default_check = QCheckBox("Use as default route (allowDefault) after joining")
        self.default_check.setStyleSheet("spacing: 8px;")
        layout.addWidget(self.default_check)

        hist_header = QHBoxLayout()
        hist_title = QLabel("Network history")
        hist_title.setProperty("h3", True)
        hist_header.addWidget(hist_title)
        hist_header.addStretch(1)
        self.remove_btn = QPushButton("Remove selected")
        self.remove_btn.setEnabled(False)
        hist_header.addWidget(self.remove_btn)
        layout.addLayout(hist_header)

        self.hist_list = QListWidget()
        self.hist_list.setMinimumHeight(175)
        self._history_map: dict[str, dict] = {}
        for nwid, info in history_items:
            self._history_map[nwid] = info
            label_name = info.get("name") or "Unnamed network"
            tag = "  ·  currently joined" if nwid in joined_ids else ""
            item = QListWidgetItem(f"{label_name}    [{nwid}]{tag}")
            item.setData(Qt.ItemDataRole.UserRole, nwid)
            item.setToolTip(f"Last joined: {info.get('join_date') or 'unknown'}\nDouble-click to join")
            self.hist_list.addItem(item)
        self.hist_list.itemClicked.connect(lambda item: self.entry.setText(item.data(Qt.ItemDataRole.UserRole)))
        self.hist_list.itemDoubleClicked.connect(lambda item: self._try_join())
        self.hist_list.itemSelectionChanged.connect(self._on_history_select)
        self.remove_btn.clicked.connect(self._remove_selected)
        layout.addWidget(self.hist_list)

        self.hist_meta = QLabel("Select a history entry to fill its ID, or double-click to join immediately.")
        self.hist_meta.setProperty("muted", True)
        self.hist_meta.setStyleSheet("font-size: 11px; background: transparent;")
        layout.addWidget(self.hist_meta)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        self.join_btn = QPushButton("Join Network")
        self.join_btn.setProperty("primary", True)
        self.join_btn.setDefault(True)
        self.join_btn.clicked.connect(self._try_join)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.join_btn)
        layout.addLayout(btn_row)

        self.joined_ids = joined_ids
        self.on_remove_history = None
        self._validate(self.entry.text())

    def _validate(self, text: str) -> None:
        clean = text.strip().lower()
        self.join_btn.setEnabled(len(clean) == 16)

    def _paste(self) -> None:
        from PyQt6.QtWidgets import QApplication

        raw = QApplication.clipboard().text()
        cleaned = "".join(c for c in raw.lower() if c in "0123456789abcdef")[:16]
        self.entry.setText(cleaned)
        self.entry.setFocus()

    def _on_history_select(self) -> None:
        item = self.hist_list.currentItem()
        if not item:
            self.remove_btn.setEnabled(False)
            return
        self.remove_btn.setEnabled(True)
        nwid = item.data(Qt.ItemDataRole.UserRole)
        info = self._history_map.get(nwid, {})
        joined = "Yes" if nwid in self.joined_ids else "No"
        self.hist_meta.setText(f"Last joined: {info.get('join_date') or 'unknown'}   ·   Currently joined: {joined}")

    def _remove_selected(self) -> None:
        item = self.hist_list.currentItem()
        if not item:
            return
        nwid = item.data(Qt.ItemDataRole.UserRole)
        self._history_map.pop(nwid, None)
        self.hist_list.takeItem(self.hist_list.row(item))
        if self.on_remove_history:
            self.on_remove_history(nwid)
        self._on_history_select()

    def _try_join(self) -> None:
        clean = self.entry.text().strip().lower()
        if len(clean) != 16:
            self.validation_lbl.setText("Please enter a valid 16-character network ID.")
            self.validation_lbl.setStyleSheet(f"color: {self._p['danger']}; font-size: 11px; background: transparent;")
            return
        self.accept()

    def network_id(self) -> str:
        return self.entry.text().strip().lower()

    def use_default_route(self) -> bool:
        return self.default_check.isChecked()


def format_timestamp(value) -> str:
    try:
        ms = int(value)
        if ms <= 0:
            return "—"
        return datetime.fromtimestamp(ms / 1000).strftime("%H:%M:%S")
    except (ValueError, TypeError, OSError):
        return "—"


class PeerPathsDialog(QDialog):
    def __init__(self, peer: dict, p: dict[str, str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Peer Paths — {peer.get('address', '')}")
        self.setModal(True)
        self.resize(820, 460)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        top = QHBoxLayout()
        title = QLabel(f"Paths for {peer.get('address', '')}")
        title.setProperty("h2", True)
        top.addWidget(title)
        role = peer.get("role", "")
        top.addWidget(StatusBadge(role, p["accent"] if role != "PLANET" else p["success"]))
        top.addStretch(1)
        lat = peer.get("latency", -1)
        lat_lbl = QLabel(f"Latency: {lat} ms" if isinstance(lat, (int, float)) and lat >= 0 else "Latency: —")
        lat_lbl.setProperty("muted", True)
        top.addWidget(lat_lbl)
        layout.addLayout(top)

        paths = peer.get("paths") or []
        self.table = QTableWidget(len(paths), 7)
        self.table.setHorizontalHeaderLabels(
            ["Active", "Endpoint", "Preferred", "Expired", "Last send", "Last receive", "Trusted path ID"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setDefaultSectionSize(34)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, header.ResizeMode.Stretch)
        for col in range(2, 7):
            header.setSectionResizeMode(col, header.ResizeMode.ResizeToContents)

        for row, path in enumerate(paths):
            active = bool(path.get("active"))
            a_item = QTableWidgetItem("Yes" if active else "No")
            if active:
                a_item.setForeground(QColor(p["success"]))
            values = [
                a_item,
                QTableWidgetItem(str(path.get("address") or "—")),
                QTableWidgetItem("Yes" if path.get("preferred") else "No"),
                QTableWidgetItem("Yes" if path.get("expired") else "No"),
                QTableWidgetItem(format_timestamp(path.get("lastSend"))),
                QTableWidgetItem(format_timestamp(path.get("lastReceive"))),
                QTableWidgetItem(str(path.get("trustedPathId") or "—")),
            ]
            for col, item in enumerate(values):
                self.table.setItem(row, col, item)

        layout.addWidget(self.table)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        close_btn = QPushButton("Close")
        close_btn.setProperty("primary", True)
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)


class PingResultDialog(QDialog):
    def __init__(self, result: dict, p: dict[str, str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Ping {result.get('ip', '')}")
        self.setModal(True)
        self.resize(640, 420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        top = QHBoxLayout()
        title = QLabel(f"Ping {result.get('ip', '')}")
        title.setProperty("h2", True)
        title.setFont(mono_font(14))
        top.addWidget(title)
        ok = bool(result.get("ok"))
        top.addWidget(StatusBadge("Reachable" if ok else "No reply", p["success"] if ok else p["danger"]))
        top.addStretch(1)
        layout.addLayout(top)

        summary = QLabel(result.get("summary") or "No reply received.")
        summary.setWordWrap(True)
        layout.addWidget(summary)
        rtt = result.get("rtt") or ""
        if rtt:
            rtt_lbl = QLabel(rtt)
            rtt_lbl.setFont(mono_font(9))
            rtt_lbl.setStyleSheet(f"color: {p['muted']}; background: transparent;")
            rtt_lbl.setWordWrap(True)
            layout.addWidget(rtt_lbl)

        out = QPlainTextEdit()
        out.setReadOnly(True)
        out.setFont(mono_font(9))
        out.setPlainText(result.get("output") or "")
        layout.addWidget(out, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        close_btn = QPushButton("Close")
        close_btn.setProperty("primary", True)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)


class AboutDialog(QDialog):
    def __init__(self, p: dict[str, str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("About ZeroTier-UI")
        self.setModal(True)
        self.setFixedWidth(440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 24)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        ico = QLabel()
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico.setPixmap(icon_pixmap("logo", p["accent"], 56))
        layout.addWidget(ico)

        title = QLabel("ZeroTier-UI")
        title.setProperty("h1", True)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        ver = QLabel(f"Version {__version__}  ·  Modern front-end for ZeroTier")
        ver.setProperty("muted", True)
        ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(ver)

        desc = QLabel(
            "Manage ZeroTier networks, routes and peers on Linux.\n"
            "Built with PyQt6. Inspired by tralph3's ZeroTier-GUI."
        )
        desc.setProperty("muted", True)
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setWordWrap(True)
        layout.addWidget(desc)
        layout.addSpacing(8)

        central = QPushButton("Open ZeroTier Central")
        central.setProperty("primary", True)
        central.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://my.zerotier.com")))
        layout.addWidget(central)

        ref = QPushButton("View original project on GitHub")
        ref.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://github.com/tralph3/ZeroTier-GUI")))
        layout.addWidget(ref)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)
