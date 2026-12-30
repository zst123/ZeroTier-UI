# ZeroTier-UI

A modern desktop front-end for ZeroTier on Linux, themed with ZeroTier's signature orange.

Built with Python and PyQt6, inspired by [tralph3/ZeroTier-GUI](https://github.com/tralph3/ZeroTier-GUI). Like the original, it drives the ZeroTier tools installed on your machine (`zerotier-cli`, `ip`, `systemctl`) and uses `pkexec` / Polkit for privileged operations. Unlike the original's Tkinter windows, ZeroTier-UI uses a single responsive window with network cards, an integrated detail inspector, background workers, and dark and light themes.

## Screenshots

![Networks — dark theme](screenshots/networks-dark.png)

![Networks — light theme](screenshots/networks-light.png)

![Peers view](screenshots/peers-dark.png)

![Central view](screenshots/central-dark.png)

## Features

- **Networks dashboard** — card-based overview with color-coded status indicators combining network status and interface link state: green `OK` (OK + interface up), amber `OK · Down` (OK + interface down), amber transitional states, and red errors such as `Access Denied`. Cards also show assigned IPs, interface name and live link state.
- **Integrated network inspector** — select any card to view:
  - Network ID, name, status, interface, link state, type, MAC address, MTU, DHCP and bridge settings
  - Assigned addresses with one-click copy buttons
  - Toggles for **Allow Managed IP**, **Default Route**, **Global IP**, and **Network DNS**
  - Always-visible **Interface Up** and **Interface Down** buttons (the current link state is highlighted) and **Leave Network**
- **Join Network dialog (`Ctrl+N`)** — 16-character hex input validation, clipboard paste cleanup, optional default-route enablement, and a history list of previously joined networks (double-click to rejoin, or remove entries). Can also import history from the original `ZeroTier-GUI` on first run.
- **Peers view** — searchable and role-filterable table (`LEAF`, `PLANET`, `MOON`) showing each peer's primary **IP Address** directly in a column, plus latency quality colors. Double-click a peer or click **View Paths** to inspect all active/preferred paths, endpoints, last send/receive times and trusted path IDs.
- **Central tab (Manage → Central)** — save your [ZeroTier Central](https://my.zerotier.com/account) API token (stored locally in `~/.config/zerotier-ui/central.json` with `0600` owner-only permissions; masked by default with a Show/Hide toggle) and view devices in your Central networks:
  - Lists your Central networks with member counts and selects one to inspect its devices/members
  - Shows device name, Node ID, assigned IPs, **bold online/offline status** and last-seen time, plus right-click copy for Node ID and IP
  - **Ping** button next to each IP (both in Central's IP column and on network assigned-IP chips) sends a 3-packet ICMP ping from this machine and opens a result window with latency and full ping output
  - **Authorize / Deauthorize** switch per device (writes `config.authorized` through the Central API so new private-network devices can be approved right from the app)
  - Works in `--demo` mode with simulated Central networks and devices, without reading or writing any real API key
- **Service control** — live `zerotier-one` systemd state in the sidebar with Start / Stop controls (Stop asks for confirmation).
- **Dark and light ZeroTier-orange themes** — switchable from the bottom-left theme button; your choice is remembered.
- **Non-blocking UI** — CLI calls run on a Qt thread pool, so Polkit password dialogs never freeze the window. Toasts provide unobtrusive feedback.
- **Safe demo mode** — preview the entire app with simulated networks, peers and actions without root access or touching your real ZeroTier service.

## Requirements

- Linux with `zerotier-one` installed (`zerotier-cli` available) and systemd.
- Python **3.10+**.
- **PyQt6 6.5+** (Qt Widgets, Gui and Core).
- **Polkit (`pkexec`)** for administrative actions when your user cannot read ZeroTier's auth token.

On Ubuntu/Debian these are typically already available or installable with:

```bash
sudo apt install zerotier-one python3-pyqt6 policykit-1
```

If your distro does not package PyQt6 (or you prefer a virtual environment):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Running

From the project directory:

```bash
# Manage your real ZeroTier service
./run.sh

# Preview safely with simulated data (no root, no system changes)
./run.sh --demo
```

Other options:

```bash
python3 -m zerotier_ui --light
python3 -m zerotier_ui --dark
```

You can also install it into Python's environment to get a `zerotier-ui` command:

```bash
pip install .
zerotier-ui
```

### Application menu launcher (optional, no root required)

To add **ZeroTier-UI** to your GNOME/KDE application menu with its icon:

```bash
./install.sh
```

This writes a `.desktop` file and icons under `~/.local/share/`. To remove them:

```bash
./install.sh --uninstall
```

### Command-line flags

| Flag | Description |
| --- | --- |
| `--demo` | Run with an in-memory simulated backend; safe for testing the UI. |
| `--light` / `--dark` | Force a theme at startup. |
| `--page networks\|peers\|central` | Page to show for `--screenshot` (default: `networks`). |
| `--screenshot PATH` | Render a demo-mode screenshot to `PATH` (headless offscreen) and exit. |

## How permissions work

`zerotier-cli` needs read access to `/var/lib/zerotier-one/authtoken.secret`, and interface or service control needs root privileges. ZeroTier-UI handles this with **one shared elevated session** rather than running the GUI as root or spawning `pkexec` per command:

1. **One prompt at startup:** on launch, ZeroTier-UI starts a single background helper process (`zerotier_ui/privileged_helper.py`) via `pkexec`, so you authorize once (unless you are already root, in which case it starts directly).
2. **All actions reuse that helper:** `zerotier-cli` (networks, peers, join/leave/settings), `ip link` (interface up/down), and `systemctl` (service start/stop) are sent to that one helper process over a JSON pipe and executed as root.
3. **If authorization is declined or fails:** the app falls back to unprivileged reads where possible and shows an **Authorize** button on the error banner to start the shared session again. Closing ZeroTier-UI shuts the helper down.
4. **Optional password-free setup (for future sessions):** **Set up password-free access** on the permission banner adds your account to the `zerotier-one` group and sets group-read permission on `authtoken.secret`. Log out and back in afterwards to apply group membership.

The GUI itself always runs as your normal user, so Wayland/X11 display access and personal settings stay in your user account.

## Shortcuts and tips

- **F5** — refresh networks, node status and peers (refresh is manual by design so a Polkit prompt never pops up unexpectedly in the background).
- **Ctrl+N** — open the Join Network dialog.
- **Right-click a network card** — bring its interface up/down, copy its ID, or leave the network.
- **Click a network ID or IP chip** — use the small copy icon next to it to copy to the clipboard.
- The external-link icon at the bottom-left opens [ZeroTier Central](https://my.zerotier.com) in your browser.

## Project layout

```
zerotier_ui/
  __main__.py      CLI entry point and app bootstrap
  backend.py       ZeroTierBackend, PrivilegedSession client and DemoBackend
  privileged_helper.py  Persistent root helper (JSON pipe protocol, command allowlist)
  history.py       Persistent join history (imports legacy ZeroTier-GUI history)
  main_window.py   Main window, sidebar, networks and peers pages, service banner
  detail.py        Network detail inspector panel with settings toggles
  central.py       ZeroTier Central REST client, 0600 key store and DemoCentralClient
  central_page.py  Central tab: API key input, network list and devices table
  dialogs.py       Join Network (with history), Peer Paths and About dialogs
  widgets.py       Custom toggle switch, status badges and network cards
  icons.py         All UI and window icons drawn directly with QPainter
  icon.svg         Vector launcher icon (used by install.sh)
  theme.py         ZeroTier-orange dark/light palettes and Qt stylesheet
  workers.py       QThreadPool worker helpers
screenshots/       README screenshots
tests/             Unit tests and offscreen UI smoke tests
run.sh             Run directly from the checkout
install.sh         Per-user desktop launcher installer/uninstaller
```

## Running tests

Tests use the Python standard library `unittest` and run offscreen without touching your real ZeroTier service:

```bash
python3 -m unittest discover -s tests -v
```

## Data files

- Join history: `~/.local/share/zerotier-ui/history.json`
- Theme preference: Qt settings (`~/.config/zerotier-ui/zerotier-ui.conf`)
- Central API token (only when saved in the Central tab): `~/.config/zerotier-ui/central.json` (mode `0600`)
