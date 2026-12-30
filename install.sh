#!/usr/bin/env bash
# Installs (or removes) a per-user application launcher and SVG icon for ZeroTier-UI.
set -euo pipefail

APP_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor"
SCALABLE_DIR="$ICON_DIR/scalable/apps"
DESKTOP_FILE="$DESKTOP_DIR/zerotier-ui.desktop"
ICON_FILE="$SCALABLE_DIR/zerotier-ui.svg"

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -f "$DESKTOP_FILE" "$ICON_FILE"
    # Clean up legacy raster icons from earlier versions if present.
    rm -f "$ICON_DIR/256x256/apps/zerotier-ui.png" "$ICON_DIR/64x64/apps/zerotier-ui.png"
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DESKTOP_DIR" || true
    echo "Removed $DESKTOP_FILE and the ZeroTier-UI icon."
    exit 0
fi

mkdir -p "$DESKTOP_DIR" "$SCALABLE_DIR"
cp "$APP_DIR/zerotier_ui/icon.svg" "$ICON_FILE"

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=ZeroTier-UI
GenericName=ZeroTier Network Manager
Comment=Modern desktop front-end for ZeroTier
Exec=$APP_DIR/run.sh
Icon=zerotier-ui
Terminal=false
Categories=Network;System;Utility;
Keywords=zerotier;vpn;network;
StartupNotify=true
StartupWMClass=ZeroTier-UI
EOF
chmod 644 "$DESKTOP_FILE" "$ICON_FILE"
chmod +x "$APP_DIR/run.sh"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DESKTOP_DIR" || true

echo "Installed launcher: $DESKTOP_FILE"
echo "You can now find 'ZeroTier-UI' in your application menu."
echo "To uninstall later, run: $APP_DIR/install.sh --uninstall"
