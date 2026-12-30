# ZeroTier-UI — Project Context

Context document for contributors and AI coding sessions working on ZeroTier-UI. Keep this file updated when architecture, storage paths, protocols, or conventions change.

## 1. Overview

- **Name:** ZeroTier-UI (package `zerotier_ui`, PyPI/distribution name `zerotier-ui`, CLI command `zerotier-ui`).
- **Goal:** A modern, simple Linux desktop front-end for ZeroTier, inspired by [tralph3/ZeroTier-GUI](https://github.com/tralph3/ZeroTier-GUI), rebuilt in PyQt6 with a ZeroTier-orange dark/light theme instead of Tkinter.
- **Workspace path:** `/home/qqq/Desktop/ZT0GUI` (directory name was not renamed when branding changed).
- **Version:** `1.0.0` (defined in `zerotier_ui/__init__.py` and `pyproject.toml`).
- **License:** MIT (declared in `pyproject.toml`).

## 2. Runtime environment on this machine

- Ubuntu Linux on GNOME/Wayland (`XDG_SESSION_TYPE=wayland`), Python **3.14.4** at `/usr/bin/python3`.
- **PyQt6 6.10** installed via distro package `python3-pyqt6` and fully working.
  - `PySide6` is NOT usable (`libpyside6` base only, no `PySide6.QtWidgets`).
  - `PyQt6.QtSvg` Python module is NOT installed, so do not import it. `QIcon("/path/icon.svg")` does work (Qt icon plugin from system QtSVG libraries), but all runtime icons are drawn with `QPainter` instead to avoid plugin dependency.
- System ZeroTier:
  - `zerotier-one` 1.16.2 installed, systemd service `zerotier-one` active.
  - Binary paths: `zerotier-cli` `/usr/sbin/zerotier-cli`, `ip` `/usr/sbin/ip`, `pkexec` `/usr/bin/pkexec`, `ping` `/usr/bin/ping`.
  - `authtoken.secret` is `0600 zerotier-one:zerotier-one`, so unprivileged `zerotier-cli` fails with exit code 2 unless user is added to `zerotier-one` group.
- Dependencies are **Python stdlib + PyQt6 only** (HTTP for Central uses `urllib.request`, not `requests`). `requirements.txt` lists `PyQt6>=6.5`.

## 3. Entry points and commands

```bash
# Run real GUI (opens one pkexec session at startup)
./run.sh                         # or: python3 -m zerotier_ui

# Safe demo preview (simulated local backend + simulated Central client, no root/key files)
./run.sh --demo                  # optional: --light or --dark

# Headless screenshot (implies DemoBackend + demo mode; defaults to dark theme unless --light)
python3 -m zerotier_ui --screenshot screenshots/central-dark.png --page central

# Install/uninstall user-local .desktop launcher + SVG icon (no root)
./install.sh
./install.sh --uninstall

# Tests (standard library unittest, no pytest required)
python3 -m unittest discover -s tests -v
```

CLI flags (`zerotier_ui/__main__.py`): `--demo`, `--light`, `--dark`, `--screenshot PATH`, `--page networks|peers|central`.

Optional pip install (`pip install .`) exposes console script `zerotier-ui` via `pyproject.toml`.

## 4. Module map (`zerotier_ui/`)

| File | Responsibility / key symbols |
| --- | --- |
| `__main__.py` | Parses CLI flags, sets `QT_QPA_PLATFORM=offscreen` for screenshots before creating `QApplication`, builds `QSettings`, `HistoryStore`, `DemoBackend` or `ZeroTierBackend`, constructs `MainWindow`, runs timer-driven screenshot grab. Screenshot mode forces `demo=True`. |
| `backend.py` | `ZeroTierBackend`, `PrivilegedSession`, `BackendError(kind=...)`, `DemoBackend`, `validate_network_id`, `ping_address`, `peer_top_ip`, `strip_port`. Interface state uses admin `UP` flag. |
| `privileged_helper.py` | Root helper script run once per session by `pkexec`. Stdin/stdout newline-delimited JSON protocol, command allowlist, `subprocess.run(..., capture_output=True)` so child output never pollutes protocol stdout. |
| `history.py` | `HistoryStore` (`~/.local/share/zerotier-ui/history.json`), atomic `.tmp` replace, `record_join`, `update_names`, `remove`, `sorted_items`. Imports legacy `~/.local/share/zerotier-gui/network_history.json` on first run when own file missing. |
| `central.py` | `CentralClient` (`GET /network`, `GET /network/{nwid}/member`, `POST /network/{nwid}/member/{memberId}`), `CentralError(kind=...)`, `CentralKeyStore` (0600 file), `DemoCentralClient`, `member_is_online`, `member_ip_list`, `format_last_seen`. |
| `central_page.py` | `CentralPage` widget: API token card (Save && Connect, Show/Hide, Clear, link to account page), Central networks list (two-line custom item widgets), devices table (`Device`, `Node ID`, `IP Assignments` with Ping button, bold `Status`, `Last Seen`, `Authorized` Switch), filter, context-menu copy, async authorize toggles and ping runner. |
| `main_window.py` | `MainWindow` (sidebar with Manage nav: Networks, Peers, Central; service status card; theme/Central/About buttons; `QStackedWidget` of 3 pages; toast notifications; refresh queue; F5 and Ctrl+N shortcuts; startup privileged session orchestration; closeEvent cleanup). |
| `detail.py` | `NetworkDetailPanel` (right-side inspector on Networks page): status badge, copy ID, both `Interface Up` and `Interface Down` buttons (highlight current state via `active` property), Leave Network, assigned-IP chips with Ping + Copy buttons, 4 preference Switches (`allowManaged`, `allowDefault`, `allowGlobal`, `allowDNS`), read-only details grid. |
| `dialogs.py` | `JoinDialog` (16-hex validator, Paste cleanup, default-route checkbox, history list double-click/remove), `PeerPathsDialog`, `PingResultDialog`, `AboutDialog`. |
| `widgets.py` | `Switch` custom painted toggle (`setChecked` does NOT emit `toggled` — prevents programmatic feedback loops), `StatusBadge` custom painted pill (auto-sizes to text), `NetworkCard` (`networkCard` QSS property + `selected` state, left accent stripe, copy ID button, power toggle icon button, context menu with separate Interface Up/Down). |
| `icons.py` | `make_icon` / `icon_pixmap` draw named 24x24 vector-style icons via `QPainter` (`logo`, `network`, `peers`, `cloud`, `refresh`, `plus`, `search`, `copy`, `close`, `external`, `sun`, `moon`, `power`, `chevron`, `shield`, `info`, `alert`, `leave`, etc.). |
| `theme.py` | `DARK`/`LIGHT` palettes (ZeroTier orange `#f7941e` dark / `#e07f0e` light, `on_accent` dark text `#1c1307` for orange buttons), `build_stylesheet`, `network_status_indicator(status, iface_state, p)`, `format_status`, `mono_font`. |
| `workers.py` | `run_async(fn, on_result, on_error, on_finished)` on `QThreadPool.globalInstance()`. Keeps active `Worker` instances in module-level `_ACTIVE` set until `finished` — never remove that, otherwise signals get garbage-collected mid-run. Errors emitted as the exception object (`pyqtSignal(object)`). |

## 5. Key architecture decisions

### Single privileged session (no repeated pkexec prompts, GUI never root)

- On non-demo startup, `MainWindow._start_session_and_refresh()` calls `backend.start_privileged_session()` in a worker thread.
- `PrivilegedSession.start()` spawns **one** process:
  - if `os.geteuid() == 0`: `[sys.executable, "-u", helper_path]`
  - else: `[pkexec_path, sys.executable, "-u", helper_path]`
  - `start_new_session=True`, text pipes with `bufsize=1`. Handshake via `{"op":"ping"}`.
- Requests: `{"id": N, "argv": [...], "timeout": seconds}` → response `{"id": N, "rc": int, "stdout": str, "stderr": str}`. Stderr of helper child is captured, never forwarded raw to stdout.
- Helper allowlist (`ALLOWED_TOOLS`): `zerotier-cli`, `zerotier-one`, `ip`, `systemctl`, `usermod`, `chgrp`, `chmod`. Paths resolved via `shutil.which` inside the root helper (never trust caller-supplied executable paths or shell strings).
- All backend `_exec()` calls route through `session.run()` whenever `session.is_running()`. Direct `self.runner` is only used for unprivileged fallback when no session is running.
- On session cancel/failure: falls back to unprivileged reads where possible, shows permission banner with **Authorize** (`MainWindow.authorize_session`) to retry starting the shared session, plus optional **Set up password-free access** (adds user to `zerotier-one` group, `chgrp`/`chmod 640` `authtoken.secret`; requires re-login).
- Cleanup: `MainWindow.closeEvent` calls `backend.close_session()`; `PrivilegedSession` also registers `atexit` cleanup and terminates process group after graceful `shutdown` JSON message.

### Interface state semantics (important bug fix)

- Linux ZeroTier tap devices report `operstate: "UNKNOWN"` or `"DOWN"` (`NO-CARRIER`) even when administratively up.
- Therefore `ZeroTierBackend.get_interfaces()` sets `"state"` to `"UP"` iff `"UP" in entry["flags"]` (fallback `operstate` in `UP`/`UNKNOWN` only if flags list is empty), and also stores raw `"operstate"`.
- Combined indicator (`network_status_indicator` in `theme.py`):
  - `OK` + iface `UP` → `("OK", success green)`
  - `OK` + iface not up → `("OK · Down", warning amber)`
  - transitional (`REQUESTING_CONFIGURATION`, `AUTHENTICATING`, `CONNECTING`) → amber formatted label
  - other non-OK statuses (`ACCESS_DENIED`, etc.) → red formatted label
- `_toggle_interface` disables detail buttons while running, applies optimistic state to `snapshot["interfaces"]` on success, shows toast, and calls `refresh()`.

### Refresh coalescing

- `MainWindow.refresh()` never drops a request when `_refreshing` is True. Instead it sets `_refresh_queued = True` (and ORs `force_pkexec` into `_queued_force_pk`); `_finish_refresh()` triggers the queued refresh. Keep this behavior — dropping refreshes previously caused stale interface/network state.
- Auto-refresh timer is intentionally NOT enabled so background refreshes never surprise the user.

### ZeroTier Central tab

- Base URL `https://api.zerotier.com/api/v1`, header `Authorization: token <api_key>` (per official docs `https://docs.zerotier.com/api/central/v1/`).
- Network list fields: `id`, `config.name`, `config.private`, `totalMemberCount`.
- Member fields: `id` (`"<nwid>-<nodeId>"`, used URL-encoded in member update URL; falls back to `nodeId`), `nodeId`, `name`, `description`, `config.authorized`, `config.ipAssignments`, `online` (or derived from `lastSeen`/`lastOnline` within 180s), `lastSeen`/`lastOnline` (ms epoch), `clientVersion`, `physicalAddress`. Hidden members (`hidden=True`) are filtered out.
- Authorize toggle POST body: `{"config": {"authorized": true|false}}` (partial config merge). Reverts switch on error; updates local `_members` and summary counts on success without full table rebuild.
- HTTP error mapping in `CentralClient._request`: 401/403 → kind `"auth"`, 429 → `"rate_limit"`, 404 → `"not_found"`, other HTTP → `"http"`, `URLError`/timeout → `"network"`. Always closes `HTTPError` file handle to avoid `ResourceWarning`.
- Key persistence: `CentralKeyStore` at `~/.config/zerotier-ui/central.json` (`{"api_key": ...}`), directory `0700`, file opened with `os.open(..., 0o600)`. **In `demo` mode `CentralPage` forces `key_store=None` and uses `DemoCentralClient` — demo must never read/write the real key file.**

### Ping from this machine

- `backend.ping_address(ip, count=3, timeout_s=6)` validates with `ipaddress.ip_address` (rejects injection flags/arguments), strips `/CIDR`, runs unprivileged `ping -c <n> -W 2 -w <timeout_s> <ip>` via subprocess with `DEVNULL` stdin (never via root helper).
- Result shown in `PingResultDialog` (Reachable / No reply badge, summary, rtt line, full read-only monospace output). Buttons disable while running on worker thread.

### Visual/theme conventions

- Orange brand accent; dark button label color on orange buttons is `p["on_accent"]` (`#1c1307`). Status semantics stay green (`success`), amber (`warning`), red (`danger`).
- QSS styling uses dynamic properties (repolish with `style().unpolish(w)` / `style().polish(w)` after changing a property):
  - buttons: `primary`, `danger`, `iconBtn`, `small`, `active`, `flat`, `nav`
  - labels: `muted`, `subtle`, `h1`, `h2`, `h3`, `mono`
  - frames: `card`, `networkCard` (+ `selected`), `banner` (`"warning"` or `"danger"`)
- No raster icon files and no `assets/` directory. Launcher icon is vector `zerotier_ui/icon.svg` (declared in `pyproject.toml` package-data), installed by `install.sh` to `~/.local/share/icons/hicolor/scalable/apps/zerotier-ui.svg` with `Icon=zerotier-ui`. Window icon and all in-app icons are drawn via `icons.py`.
- README screenshots live in `screenshots/` (`networks-dark.png`, `networks-light.png`, `peers-dark.png`, `central-dark.png`).

## 6. Data & settings locations

| Data | Path / key |
| --- | --- |
| Join history | `~/.local/share/zerotier-ui/history.json` |
| Legacy history import source | `~/.local/share/zerotier-gui/network_history.json` (read-only import when own file missing) |
| Central API key (real mode only) | `~/.config/zerotier-ui/central.json` (mode `0600`) |
| Theme preference | `QSettings("zerotier-ui", "zerotier-ui")` → `~/.config/zerotier-ui/zerotier-ui.conf`, key `theme` (`"dark"` or `"light"`) |
| Desktop launcher (via `install.sh`) | `~/.local/share/applications/zerotier-ui.desktop` + SVG in `~/.local/share/icons/hicolor/scalable/apps/` |

## 7. Testing conventions and state

- Suite uses stdlib `unittest` and runs offscreen; 28 tests currently passing:
  - `tests/test_backend.py` — network ID validation, single-session reuse, cancel handling, flag whitelist, interface admin `UP` flag over `operstate`, `ping_address` loopback and validation, `peer_top_ip` selection/port stripping, real persistent helper IPC test (runs helper directly unprivileged by patching `os.geteuid` to 0, tests multiple requests on same PID and command allowlist).
  - `tests/test_central.py` — `CentralKeyStore` roundtrip/`0600` mode/clear, token header and endpoints, hidden-member filtering, authorize POST payload, HTTP 401 mapping, online/last-seen helpers.
  - `tests/test_history.py` — persistence, rename updates, remove, sort order, legacy import via patched path.
  - `tests/test_ui_smoke.py` — offscreen `QApplication` with `DemoBackend`: cards/peers/IP columns, theme switch, filters, JoinDialog validation, interface Up/Down state and refresh queue, Central tab demo loading (`Save && Connect` raw button text, bold status column), status indicator combinations.
- **Mandatory isolation rules for tests:**
  - Never touch the user's real ZeroTier service with mutating commands (join/leave/set/stop/ip link). Use `DemoBackend` or injected fake `runner` / `session`.
  - `tests/test_ui_smoke.py` isolates `QSettings` via `QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, temp_dir)` — preserve this, or tests overwrite real theme preferences in `~/.config`.
  - Pass temporary `HistoryStore`/`CentralKeyStore` paths or `None` in demo mode.

## 8. PyQt6 / Qt pitfalls already encountered (do not regress)

1. Signals in PyQt6 are `pyqtSignal`, not `Signal` (`Signal` raises ImportError).
2. Do not `import PyQt6.QtSvg` (module not installed).
3. Never name an instance attribute `self.layout` (shadows `QWidget.layout()` method).
4. Never add the same `QVBoxLayout`/`QHBoxLayout` to a parent twice (causes `QLayout::addChildLayout: layout already has a parent` warnings).
5. When clearing layouts (`_clear_layout`), iterate `layout.takeAt(0)` and call `w.hide()`, `w.setParent(None)`, `w.deleteLater()` on widgets; recurse into child layouts and `setParent(None)`/`deleteLater()` them. Avoid calling `addLayout` with an already-parented layout.
6. Literal ampersand in button text: Qt interprets single `&` as a keyboard mnemonic (renders as missing `&` without visible underline offscreen). Use `"Save && Connect"`.
7. Do not combine `QTableWidgetItem` display text with a `cellWidget` at the same cell — both render and overlap. If a cell widget is present and you need text for context menus/lookups, store the value in `Qt.ItemDataRole.UserRole` data and leave item display text empty.
8. `QComboBox` / `QListWidget` item widgets: set `setItemWidget` together with explicit item `sizeHint` for predictable heights; block signals (`blockSignals(True)`) during programmatic selection updates.
9. `Switch.setChecked()` must remain non-emitting; user clicks emit `toggled` from `mouseReleaseEvent`.

## 9. Verification done and limitations

- Verified visually by rendering offscreen screenshots and inspecting them (dark/light Networks, Peers, Central, Join and Paths dialogs, Interface Up/Down and `OK · Down` states).
- `install.sh` / `--uninstall` tested in an isolated temporary `HOME`/`XDG_DATA_HOME` (also removes legacy PNG icon names for cleanup); `QIcon` confirmed able to load `icon.svg`.
- Read-only real machine checks run: `systemctl show` service state and `ip -j address` interface parsing. The privileged `pkexec` graphical prompt flow itself has not been executed non-interactively by the agent to avoid popping password dialogs or mutating the user's real ZeroTier networks/service.
- Not a git repository by default (`.gitignore` exists for Python build/cache/`.venv`/`.preview` artifacts).
