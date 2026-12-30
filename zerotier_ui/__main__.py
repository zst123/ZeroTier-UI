from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Modern ZeroTier desktop front-end.")
    parser.add_argument("--demo", action="store_true", help="Run with simulated data (no system changes).")
    parser.add_argument("--light", action="store_true", help="Start with the light theme.")
    parser.add_argument("--dark", action="store_true", help="Start with the dark theme.")
    parser.add_argument("--screenshot", metavar="PATH", help="Save a UI screenshot to PATH and exit.")
    parser.add_argument("--page", choices=["networks", "peers", "central"], default="networks", help="Page for --screenshot.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.screenshot:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PyQt6.QtCore import QSettings, QTimer
    from PyQt6.QtWidgets import QApplication

    from .backend import DemoBackend, ZeroTierBackend
    from .history import HistoryStore
    from .icons import make_icon
    from .main_window import MainWindow
    from .theme import palette

    app = QApplication(sys.argv[:1])
    app.setApplicationName("ZeroTier-UI")
    app.setOrganizationName("zerotier-ui")
    app.setDesktopFileName("zerotier-ui")

    saved_theme = QSettings("zerotier-ui", "zerotier-ui").value("theme", "dark")
    theme_name = "light" if saved_theme == "light" else "dark"
    if args.screenshot and not args.light:
        theme_name = "dark"
    if args.light:
        theme_name = "light"
    if args.dark:
        theme_name = "dark"

    backend = DemoBackend() if (args.demo or args.screenshot) else ZeroTierBackend()
    tmp = None
    if args.screenshot:
        tmp = tempfile.TemporaryDirectory()
        history = HistoryStore(Path(tmp.name) / "history.json", import_legacy=False)
        for nwid, name, date in (
            ("8056c2e21c000001", "homelab_mesh", "2026-12-14 19:22"),
            ("af78bf943682f580", "elegant_smashers", "2026-12-20 10:05"),
            ("9bee8941b5b58e02", "family_vpn", "2026-12-28 21:41"),
        ):
            history.entries[nwid] = {"name": name, "join_date": date}
    else:
        history = HistoryStore(import_legacy=True)

    window = MainWindow(backend, history, theme_name=theme_name, demo=args.demo or bool(args.screenshot))
    p = palette(theme_name)
    window.setWindowIcon(make_icon("logo", p["accent"], 64))

    if args.screenshot:
        if args.page == "peers":
            window._switch_page(1)
        elif args.page == "central":
            window._switch_page(2)
        else:
            window._switch_page(0)

        def grab() -> None:
            out = Path(args.screenshot)
            out.parent.mkdir(parents=True, exist_ok=True)
            window.grab().save(str(out))
            app.quit()

        QTimer.singleShot(500, grab)
        return app.exec()

    window.show()
    code = app.exec()
    del tmp
    return code


if __name__ == "__main__":
    raise SystemExit(main())
