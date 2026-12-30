from __future__ import annotations

from PyQt6.QtGui import QColor, QFont

DARK = {
    "name": "dark",
    "bg": "#101216",
    "sidebar": "#15171c",
    "surface": "#1a1d24",
    "surface_alt": "#20242d",
    "card": "#171a21",
    "card_hover": "#1f222b",
    "border": "#313742",
    "border_soft": "#242832",
    "text": "#f3f4f6",
    "muted": "#a2a9b8",
    "subtle": "#737b8c",
    "accent": "#f7941e",
    "accent_hover": "#ffab47",
    "accent_soft": "rgba(247, 148, 30, 0.15)",
    "on_accent": "#1c1307",
    "success": "#34d399",
    "success_soft": "rgba(52, 211, 153, 0.14)",
    "warning": "#fbbf24",
    "warning_soft": "rgba(251, 191, 36, 0.14)",
    "danger": "#f87171",
    "danger_soft": "rgba(248, 113, 113, 0.14)",
    "input_bg": "#111318",
}

LIGHT = {
    "name": "light",
    "bg": "#f7f7f9",
    "sidebar": "#ffffff",
    "surface": "#ffffff",
    "surface_alt": "#f4f5f8",
    "card": "#ffffff",
    "card_hover": "#fffaf3",
    "border": "#dfe2e8",
    "border_soft": "#ebecef",
    "text": "#171a21",
    "muted": "#596172",
    "subtle": "#8a92a3",
    "accent": "#e07f0e",
    "accent_hover": "#cc7006",
    "accent_soft": "rgba(240, 138, 20, 0.12)",
    "on_accent": "#1c1307",
    "success": "#0b9b6c",
    "success_soft": "rgba(11, 155, 108, 0.12)",
    "warning": "#c27803",
    "warning_soft": "rgba(217, 119, 6, 0.13)",
    "danger": "#dc2626",
    "danger_soft": "rgba(220, 38, 38, 0.10)",
    "input_bg": "#fafbfc",
}

PALETTES = {"dark": DARK, "light": LIGHT}


def palette(name: str = "dark") -> dict[str, str]:
    return PALETTES.get(name, DARK)


def mono_font(point_size: int = 10) -> QFont:
    font = QFont("DejaVu Sans Mono", point_size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def build_stylesheet(p: dict[str, str]) -> str:
    return f"""
* {{
    font-family: "Lato", "Noto Sans", "DejaVu Sans", sans-serif;
    font-size: 13px;
    color: {p['text']};
}}
QWidget#root {{ background: {p['bg']}; }}
QFrame#sidebar {{
    background: {p['sidebar']};
    border-right: 1px solid {p['border_soft']};
}}
QFrame#topBar, QFrame#pageHeader {{ background: transparent; }}
QLabel {{ background: transparent; }}
QLabel[muted="true"] {{ color: {p['muted']}; }}
QLabel[subtle="true"] {{ color: {p['subtle']}; }}
QLabel[h1="true"] {{ font-size: 24px; font-weight: 700; }}
QLabel[h2="true"] {{ font-size: 17px; font-weight: 700; }}
QLabel[h3="true"] {{ font-size: 14px; font-weight: 700; }}
QLabel[mono="true"] {{
    font-family: "DejaVu Sans Mono", monospace;
    font-size: 12px;
}}
QLabel#brandTitle {{ font-size: 17px; font-weight: 800; letter-spacing: 0.2px; }}
QLabel#brandSub {{ font-size: 11px; color: {p['subtle']}; }}

QPushButton {{
    background: {p['surface_alt']};
    border: 1px solid {p['border']};
    border-radius: 9px;
    padding: 8px 14px;
    font-weight: 600;
}}
QPushButton:hover {{ background: {p['card_hover']}; border-color: {p['subtle']}; }}
QPushButton:pressed {{ background: {p['border_soft']}; }}
QPushButton:disabled {{ color: {p['subtle']}; background: {p['surface_alt']}; border-color: {p['border_soft']}; }}
QPushButton:focus {{ outline: none; }}

QPushButton[primary="true"] {{
    background: {p['accent']};
    color: {p['on_accent']};
    border: none;
    padding: 9px 18px;
}}
QPushButton[primary="true"]:hover {{ background: {p['accent_hover']}; color: {p['on_accent']}; }}
QPushButton[primary="true"]:pressed {{ background: {p['accent_hover']}; }}
QPushButton[primary="true"]:disabled {{ background: {p['border']}; color: {p['subtle']}; }}

QPushButton[active="true"] {{
    background: {p['accent_soft']};
    color: {p['accent']};
    border: 1px solid {p['accent']};
}}

QPushButton[danger="true"] {{
    background: transparent;
    color: {p['danger']};
    border: 1px solid {p['border']};
}}
QPushButton[danger="true"]:hover {{ background: {p['danger_soft']}; border-color: {p['danger']}; }}

QPushButton[iconBtn="true"] {{
    background: {p['surface']};
    border: 1px solid {p['border_soft']};
    border-radius: 9px;
    padding: 0px;
    min-width: 36px;
    max-width: 36px;
    min-height: 36px;
    max-height: 36px;
}}
QPushButton[iconBtn="true"]:hover {{ background: {p['surface_alt']}; border-color: {p['border']}; }}

QPushButton[small="true"] {{
    padding: 3px 10px;
    font-size: 11px;
    border-radius: 7px;
}}

QPushButton[flat="true"] {{
    background: transparent;
    border: none;
    padding: 4px;
}}
QPushButton[flat="true"]:hover {{ background: {p['accent_soft']}; }}

QPushButton[nav="true"] {{
    background: transparent;
    border: none;
    border-radius: 10px;
    text-align: left;
    padding: 11px 14px;
    color: {p['muted']};
    font-weight: 600;
}}
QPushButton[nav="true"]:hover {{ background: {p['surface_alt']}; color: {p['text']}; }}
QPushButton[nav="true"]:checked {{ background: {p['accent_soft']}; color: {p['accent']}; }}

QFrame[card="true"] {{
    background: {p['card']};
    border: 1px solid {p['border_soft']};
    border-radius: 14px;
}}
QFrame[networkCard="true"] {{
    background: {p['card']};
    border: 1px solid {p['border_soft']};
    border-radius: 12px;
}}
QFrame[networkCard="true"]:hover {{
    background: {p['card_hover']};
    border-color: {p['border']};
}}
QFrame[networkCard="true"][selected="true"] {{
    background: {p['surface']};
    border: 1px solid {p['accent']};
}}

QFrame[banner="warning"] {{
    background: {p['warning_soft']};
    border: 1px solid {p['warning']};
    border-radius: 11px;
}}
QFrame[banner="danger"] {{
    background: {p['danger_soft']};
    border: 1px solid {p['danger']};
    border-radius: 11px;
}}

QLineEdit {{
    background: {p['input_bg']};
    border: 1px solid {p['border']};
    border-radius: 9px;
    padding: 9px 12px;
    color: {p['text']};
    selection-background-color: {p['accent']};
}}
QLineEdit:focus {{ border-color: {p['accent']}; }}

QComboBox {{
    background: {p['input_bg']};
    border: 1px solid {p['border']};
    border-radius: 9px;
    padding: 8px 12px;
    min-width: 120px;
}}
QComboBox:hover {{ border-color: {p['subtle']}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox QAbstractItemView {{
    background: {p['surface']};
    color: {p['text']};
    border: 1px solid {p['border']};
    selection-background-color: {p['accent_soft']};
    selection-color: {p['text']};
    outline: none;
}}

QTableWidget {{
    background: {p['card']};
    alternate-background-color: {p['surface_alt']};
    border: 1px solid {p['border_soft']};
    border-radius: 12px;
    gridline-color: transparent;
    outline: none;
}}
QTableWidget::item {{
    border-bottom: 1px solid {p['border_soft']};
    padding: 6px 4px;
}}
QTableWidget::item:selected {{
    background: {p['accent_soft']};
    color: {p['text']};
}}
QHeaderView::section {{
    background: {p['surface']};
    color: {p['muted']};
    border: none;
    border-bottom: 1px solid {p['border']};
    padding: 10px 12px;
    font-weight: 700;
    font-size: 12px;
}}

QListWidget {{
    background: {p['input_bg']};
    border: 1px solid {p['border']};
    border-radius: 10px;
    padding: 4px;
    outline: none;
}}
QListWidget::item {{
    padding: 9px 10px;
    border-radius: 7px;
}}
QListWidget::item:selected {{
    background: {p['accent_soft']};
    color: {p['accent']};
}}
QListWidget::item:hover {{ background: {p['surface_alt']}; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 2px 4px 2px;
}}
QScrollBar::handle:vertical {{
    background: {p['border']};
    border-radius: 4px;
    min-height: 32px;
}}
QScrollBar::handle:vertical:hover {{ background: {p['subtle']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
}}
QScrollBar::handle:horizontal {{ background: {p['border']}; border-radius: 4px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; }}

QSplitter::handle {{ background: transparent; width: 12px; }}

QMenu {{
    background: {p['surface']};
    border: 1px solid {p['border']};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{ padding: 8px 18px; border-radius: 6px; color: {p['text']}; }}
QMenu::item:selected {{ background: {p['accent_soft']}; color: {p['accent']}; }}

QDialog {{ background: {p['bg']}; }}
QToolTip {{
    background: {p['surface']};
    color: {p['text']};
    border: 1px solid {p['border']};
    padding: 6px 8px;
}}
"""


def status_color(status: str, p: dict[str, str]) -> str:
    s = (status or "").upper()
    if s in ("OK", "ACTIVE", "UP", "ONLINE"):
        return p["success"]
    if s in ("REQUESTING_CONFIGURATION", "AUTHENTICATING", "CONNECTING", "ACTIVATING"):
        return p["warning"]
    return p["danger"]


def network_status_indicator(status: str, iface_state: str, p: dict[str, str]) -> tuple[str, str]:
    s = (status or "UNKNOWN").upper()
    up = str(iface_state or "").upper() == "UP"
    if s == "OK":
        if up:
            return "OK", p["success"]
        return "OK · Down", p["warning"]
    if s in ("REQUESTING_CONFIGURATION", "AUTHENTICATING", "CONNECTING"):
        return format_status(status), p["warning"]
    return format_status(status), p["danger"]


def format_status(status: str) -> str:
    return (status or "UNKNOWN").replace("_", " ").title().replace("Ok", "OK")


def with_alpha(hex_color: str, alpha: float) -> QColor:
    c = QColor(hex_color)
    c.setAlphaF(alpha)
    return c
