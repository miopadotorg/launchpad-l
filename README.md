# launchpad-l

A lightweight, fast, macOS 26 Tahoe **Liquid Glass** application launcher for Wayland compositors (**MangoWM**, **SwayFX**, and other wlroots-based compositors), built with **Python 3**, **GTK4**, and **`gtk4-layer-shell`**.

No Electron, no Chromium, no WebKit — just a compact centered floating glass card that renders over your live desktop.

## Features

- **Instant Toggle (`~27–30ms`)** — Runs as an optional warm resident daemon (`--daemon`) using an event-driven Unix domain socket (`$XDG_RUNTIME_DIR/launchpad.sock`) for near-instant open/close with 0% idle CPU.
- **Native Compositor Zoom** — Maps/unmaps immediately on open/close so MangoWM (`layer_rule=animation_type_open/close:zoom`) animates the glass card, blur, and shadow together like Fuzzel.
- **XDG Desktop Scanner** — Parses `.desktop` files across `/usr/share/applications`, `/usr/local/share/applications`, Flatpak exports, and `~/.local/share/applications` with proper override precedence, `NoDisplay`/`Hidden` filtering, `TryExec` validation, and `Exec=` field-code stripping (`%u`, `%U`, `%f`, `%F`, `%i`, `%c`, `%k`, etc.).
- **High-Res Icon Resolution** — Uses GTK4's active `IconTheme` (works great with MacTahoe / WhiteSur / Papirus) with automatic fallbacks.
- **Instant Fuzzy Search & Keyboard Control** — Real-time scoring across `Name`, `GenericName`, `Comment`, and `Keywords`. Arrow navigation with row-aware rubber-band edge bounce-back, `Tab`/`Shift+Tab` or mouse wheel paging, `Enter` to launch detached, and `Esc` to dismiss.
- **3 Card Background Modes** — `solid` (translucent frosted glass), `gradient` (CSS linear/radial gradient), or `image` (async Pillow Gaussian blur cached in `~/.cache/launchpad/`). Switch presets with `Ctrl+B`, pick an image with `Ctrl+Shift+B`, or use the top-right switcher popover.
- **Live Reload** — Watches `~/.config/launchpad/config.json` and `style.css` for instant updates without restarting.

## Dependencies (Fedora Linux)

```bash
sudo dnf install -y gtk4 python3-gobject gtk4-layer-shell python3-pillow
```

Optional fonts:

```bash
sudo dnf install -y inter-fonts
```

> **Note:** `launchpad` uses `#!/usr/bin/python3` intentionally so it always resolves Fedora's system PyGObject / `gtk4-layer-shell` bindings even if pyenv, uv, conda, or Homebrew Python appears earlier in `PATH`. It also preloads `libgtk4-layer-shell.so.0` via `ctypes.CDLL(..., mode=ctypes.RTLD_GLOBAL)` before importing `gi.repository.Gtk`.

## Installation

```bash
git clone https://github.com/miopadotorg/launchpad-l.git
cd launchpad-l
./install.sh
```

Or copy manually:

```bash
install -Dm755 launchpad ~/.local/bin/launchpad
mkdir -p ~/.config/launchpad/backgrounds
cp -n config/config.json config/style.css ~/.config/launchpad/
```

Ensure `~/.local/bin` is on your compositor's `PATH`.

## Compositor Configuration

### MangoWM (`~/.config/mango/config.conf`)

```conf
# Keybinds (keep Fuzzel on Ctrl+Space if desired)
bind=Alt,space,spawn,launchpad
bind=Ctrl,space,spawn,fuzzel

# Native compositor zoom open/close animation (matches Fuzzel)
layer_rule=animation_type_open:zoom,layer_name:launchpad
layer_rule=animation_type_close:zoom,layer_name:launchpad

# Warm daemon on login for ~27ms instant toggle
exec_once = sh -lc 'pgrep -x launchpad >/dev/null || launchpad --daemon'
```

Reload MangoWM with `mmsg dispatch reload_config` (or `SUPER+r`).

### SwayFX (`~/.config/sway/config`)

```swayconfig
set $menu launchpad
bindsym $mod+d exec $menu
# Optional:
# bindsym Mod1+space exec launchpad

layer_effects "launchpad" {
    blur enable;
    blur_xray disable;
}

exec_once sh -lc 'pgrep -x launchpad >/dev/null || launchpad --daemon'
```

### Waybar (`~/.config/waybar/config.jsonc`)

```jsonc
"custom/spotlight": {
  "format": " ",
  "tooltip": true,
  "tooltip-format": "Launchpad (Alt+Space)",
  "on-click": "launchpad"
}
```

## Shortcuts & CLI

| Shortcut / Flag | Action |
|---|---|
| `Type` | Fuzzy search apps (auto-focused on open) |
| `Arrow Keys` | Move selection (`Up`/`Down` bounce at edges) |
| `Shift+Left/Right` | Move text selection cursor in search bar |
| `Tab` / `Shift+Tab` / Scroll | Switch pages |
| `Enter` | Launch selected app detached and close |
| `Esc` | Dismiss |
| `Ctrl+B` | Cycle card background presets |
| `Ctrl+Shift+B` | Pick a custom background image |
| `Ctrl+R` | Reload `config.json` & `style.css` |
| `launchpad` | Toggle open / closed |
| `launchpad --daemon` | Start warm daemon hidden in background |
| `launchpad --next-bg` | Cycle preset from CLI |
| `launchpad --reload` | Reload config & CSS live |
| `launchpad --quit` | Stop the daemon cleanly |

## Configuration

Edit `~/.config/launchpad/config.json` and `~/.config/launchpad/style.css` (both live-reload automatically). Place custom wallpapers in `~/.config/launchpad/backgrounds/`.

## License

Licensed under the **GNU Affero General Public License v3.0 or later** (`AGPL-3.0-or-later`). See [LICENSE](LICENSE) for full terms.
