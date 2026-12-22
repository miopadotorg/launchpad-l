# launchpad-l

A lightweight, fast, macOS 26 Tahoe **Liquid Glass** application launcher for Wayland compositors (**MangoWM**, **SwayFX**, and other wlroots-based compositors), built with **Python 3**, **GTK4**, and **`gtk4-layer-shell`**.

No Electron, no Chromium, no WebKit — just a compact centered floating glass card that renders over your live desktop.

## Features

- **Instant Toggle (`~27–38ms`)** — Runs as a warm resident daemon (`--daemon`) using an event-driven Unix domain socket (`$XDG_RUNTIME_DIR/launchpad.sock`) for near-instant open/close with 0% idle CPU.
- **Native Compositor Zoom** — Maps/unmaps immediately on open/close so MangoWM (`layer_rule=animation_type_open/close:zoom`) animates the glass card, blur, and shadow together like Fuzzel.
- **macOS-Style App Folders** — Group apps into frosted 2×2 mini-icon squircle folders persisted in `~/.config/launchpad/layout.json`. Click or press `Enter` to open an in-card glass folder overlay with inline renaming and one-click ungrouping. Search automatically flattens folders so every app stays findable.
- **Right-Click Context Menu** — Open, **Pin to Top / Unpin**, **New Folder / Move to Folder / Remove from Folder**, **Copy Command**, and **Hide App** (restorable from the top-right menu).
- **Frecency / Usage Ranking** — Tracks launch counts and recency in `~/.local/share/launchpad/usage.json`. Search automatically boosts frequently/recently used apps, and the top-right menu toggles between **Alphabetical** and **Most Used** grid sorting (`"sort_mode"` in `config.json`).
- **Two-Finger Horizontal & Vertical Swipe Paging** — Supports smooth touchpad horizontal/vertical scrolling with debounced cooldown so one swipe flips exactly one page.
- **XDG Desktop Scanner** — Parses `.desktop` files across `/usr/share/applications`, `/usr/local/share/applications`, Flatpak exports, and `~/.local/share/applications` with proper override precedence, `NoDisplay`/`Hidden` filtering, `TryExec` validation, and `Exec=` field-code stripping (`%u`, `%U`, `%f`, `%F`, `%i`, `%c`, `%k`, etc.).
- **High-Res Icon Resolution** — Uses GTK4's active `IconTheme` (works great with MacTahoe / WhiteSur / Papirus) with automatic fallbacks.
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

# Warm daemon on login for ~27–38ms instant toggle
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
| `Type` | Fuzzy + frecency search across apps & folders (auto-focused) |
| `Arrow Keys` | Navigate grid sideways across pages on the same row; bounce at edges |
| `Shift+Left/Right` | Move text selection cursor in search bar |
| `Tab` / `Shift+Tab` / Swipe / Scroll | Switch pages (horizontal or vertical) |
| `Enter` | Launch selected app detached (or open folder) |
| `Right-Click` | Pin, copy command, create/move folder, rename, ungroup, hide app |
| `Esc` | Close menu / folder overlay / Launchpad |
| `Ctrl+B` | Cycle card background presets |
| `Ctrl+Shift+B` | Pick a custom background image |
| `Ctrl+R` | Reload `config.json` & `style.css` |
| `launchpad` | Toggle open / closed |
| `launchpad --daemon` | Start warm daemon hidden in background |
| `launchpad --next-bg` | Cycle preset from CLI |
| `launchpad --reload` | Reload config & CSS live |
| `launchpad --quit` | Stop the daemon cleanly |

## Configuration & State Files

- `~/.config/launchpad/config.json` — Grid layout, icon size, font, `sort_mode` (`"alpha"` or `"frecency"`), corner radius, background presets (live-reloaded).
- `~/.config/launchpad/style.css` — Full Liquid Glass styling & transitions (live-reloaded).
- `~/.config/launchpad/layout.json` — Pinned apps, hidden apps, and folders.
- `~/.local/share/launchpad/usage.json` — Frecency launch counts & timestamps.
- `~/.config/launchpad/backgrounds/` — Custom wallpapers.

## License

Licensed under the **GNU Affero General Public License v3.0 or later** (`AGPL-3.0-or-later`). See [LICENSE](LICENSE) for full terms.
