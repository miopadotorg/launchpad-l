# launchpad-l

A lightweight, fast, macOS 26 Tahoe **Liquid Glass** application launcher for **Wayland** compositors and desktop environments (**MangoWM**, **Hyprland**, **Sway / SwayFX**, **Niri**, **River**, **Labwc**, **Wayfire**, **KDE Plasma**, **GNOME**, **COSMIC**, plus X11 fallback), built with **Python 3**, **GTK4**, and optional **`gtk4-layer-shell`**.

No Electron, no Chromium, no WebKit — just a compact centered floating glass card that renders over your live desktop.

## Features

- **Cross-Compositor Wayland Support** — Uses `gtk4-layer-shell` (`OVERLAY` + `EXCLUSIVE` keyboard mode, namespace `launchpad`) on wlroots/layer-shell compositors (**Hyprland**, **Sway / SwayFX**, **MangoWM**, **Niri**, **River**, **Labwc**, **Wayfire**), and automatically falls back to a clean undecorated centered GTK4 window on **GNOME Wayland**, **KDE Plasma**, **COSMIC**, or **X11** — even if `gtk4-layer-shell` isn't installed.
- **Instant Toggle (`~27–38ms`)** — Runs as a warm resident daemon (`--daemon`) using an event-driven Unix domain socket (`$XDG_RUNTIME_DIR/launchpad.sock`) for near-instant open/close with 0% idle CPU.
- **Native Compositor Animations** — Maps/unmaps immediately on open/close so compositor rules (MangoWM `zoom`, Hyprland `popin`, SwayFX blur, etc.) animate the glass card, blur, and shadow smoothly as one surface.
- **macOS-Style App Folders** — Group apps via right-click or **drag-and-drop** (drop onto a folder to add, or `Shift+drop` an app onto another app to create a folder). Click or press `Enter` to open an in-card glass folder overlay with full arrow/`Enter`/`Esc` keyboard navigation, inline title editing, and one-click **Ungroup**. Search automatically flattens folders so every app stays findable.
- **Drag-and-Drop Reorder & Jiggle / Edit Mode (`Ctrl+E`)** — Drag any app or folder tile onto another tile to reorder persistently in `~/.config/launchpad/layout.json` (`"order"`). Press `Ctrl+E` (or click **Edit Layout** in the top-right menu) for macOS-style GPU jiggle wobble with circular **`×`** hide badges.
- **Compact Card or Classic Fullscreen Mode** — Floats as a Fuzzel-style rounded glass card by default, or switch to **Fullscreen Mode** from the top-right menu (`"fullscreen": true` in `config.json`) for classic macOS fullscreen Launchpad.
- **Right-Click Context Menu** — **Open**, **Pin to Top / Unpin**, **New Folder / Move to Folder / Remove from Folder**, **Copy Command**, and **Hide App** (restorable from the top-right menu).
- **Frecency / Usage Ranking** — Tracks launch counts and recency in `~/.local/share/launchpad/usage.json`. Search automatically boosts frequently/recently used apps, and the top-right menu toggles between **Alphabetical** and **Most Used** grid sorting (`"sort_mode"` in `config.json`).
- **Two-Finger Horizontal & Vertical Swipe Paging** — Smooth touchpad horizontal/vertical scrolling with debounced cooldown so one swipe flips exactly one page.
- **XDG Desktop Scanner** — Parses `.desktop` files across `/usr/share/applications`, `/usr/local/share/applications`, Flatpak exports, and `~/.local/share/applications` with proper override precedence, `NoDisplay`/`Hidden` filtering, `TryExec` validation, and `Exec=` field-code stripping.
- **High-Res Icon Resolution** — Uses GTK4's active `IconTheme` (MacTahoe / WhiteSur / Papirus / Adwaita / Breeze) with automatic fallbacks.
- **3 Card Background Modes** — `solid` (translucent frosted glass), `gradient` (CSS linear/radial gradient), or `image` (async Pillow Gaussian blur cached in `~/.cache/launchpad/` — ideal on compositors without blur like vanilla Sway or GNOME). Switch presets with `Ctrl+B`, pick an image with `Ctrl+Shift+B`, or use the top-right switcher popover.
- **Live Reload** — Watches `~/.config/launchpad/config.json` and `style.css` for instant updates without restarting.

## Dependencies

### Fedora Linux
```bash
sudo dnf install -y gtk4 python3-gobject gtk4-layer-shell python3-pillow
# Optional font:
sudo dnf install -y inter-fonts
```

### Arch Linux
```bash
sudo pacman -S gtk4 python-gobject gtk4-layer-shell python-pillow
# Optional font:
sudo pacman -S inter-font
```

### Debian / Ubuntu
```bash
sudo apt install -y libgtk-4-1 python3-gi gir1.2-gtk-4.0 gir1.2-gtk4layershell-1.0 python3-pil
# Optional font:
sudo apt install -y fonts-inter
```

### openSUSE Tumbleweed
```bash
sudo zypper install gtk4 typelib-1_0-Gtk-4_0 python3-gobject libgtk4-layer-shell0 typelib-1_0-Gtk4LayerShell-1_0 python3-Pillow
```

> **Note:** `gtk4-layer-shell` is **optional** on DEs like GNOME (Mutter) — Launchpad detects it automatically and falls back cleanly without crashing. `launchpad` uses `#!/usr/bin/python3` intentionally so it resolves system PyGObject bindings even if pyenv, uv, conda, or Homebrew Python appears earlier in `PATH`.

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

## Compositor & DE Configuration

### MangoWM (`~/.config/mango/config.conf`)
```conf
bind=Alt,space,spawn,launchpad
layer_rule=animation_type_open:zoom,layer_name:launchpad
layer_rule=animation_type_close:zoom,layer_name:launchpad
exec_once = sh -lc 'pgrep -x launchpad >/dev/null || launchpad --daemon'
```

### Hyprland (`~/.config/hypr/hyprland.conf`)
```ini
bind = ALT, SPACE, exec, launchpad
exec-once = sh -lc 'pgrep -x launchpad >/dev/null || launchpad --daemon'

layerrule = blur, launchpad
layerrule = ignorezero, launchpad
layerrule = ignorealpha 0.25, launchpad
layerrule = animation popin 85%, launchpad
```

*(On Hyprland 0.53+ using the new `layerrule` block/object syntax, apply `blur = on`, `ignore_alpha = 0.25`, and `animation = popin 85%` to `match:namespace launchpad`.)*

### Sway / SwayFX (`~/.config/sway/config`)
```swayconfig
set $menu launchpad
bindsym $mod+d exec $menu
# Optional: bindsym Mod1+space exec launchpad
exec_once sh -lc 'pgrep -x launchpad >/dev/null || launchpad --daemon'

# SwayFX blur (omit on vanilla Sway and use the "Tahoe Wallpaper" image preset instead)
layer_effects "launchpad" {
    blur enable;
    blur_xray disable;
}
```

### Niri (`~/.config/niri/config.kdl`)
```kdl
spawn-at-startup "sh" "-lc" "pgrep -x launchpad >/dev/null || launchpad --daemon"

binds {
    Alt+Space { spawn "launchpad"; }
}

layer-rule {
    match namespace="^launchpad$"
    shadow {
        on
    }
}
```

### River (`~/.config/river/init`)
```sh
riverctl spawn "sh -lc 'pgrep -x launchpad >/dev/null || launchpad --daemon'"
riverctl map normal Alt Space spawn launchpad
```

### Labwc (`~/.config/labwc/rc.xml` & `autostart`)
Add to `~/.config/labwc/autostart`:
```sh
pgrep -x launchpad >/dev/null || launchpad --daemon &
```
Add inside `<keyboard>` in `~/.config/labwc/rc.xml`:
```xml
<keybind key="A-space">
  <action name="Execute" command="launchpad" />
</keybind>
```

### KDE Plasma (Wayland)
1. **System Settings → Autostart → Add Login Script/Application:** `launchpad --daemon`
2. **System Settings → Keyboard → Shortcuts → Add New → Command or Script:**
   - Command: `~/.local/bin/launchpad`
   - Shortcut: `Alt+Space`
3. *(Optional)* Use the **`Tahoe Wallpaper`** preset (`Ctrl+B`) or enable KWin blur for window title `Launchpad`.

### GNOME Shell (Wayland)
Works automatically **without** `gtk4-layer-shell` (runs as a centered undecorated modal card):
1. Add a custom shortcut in **Settings → Keyboard → View and Customize Shortcuts → Custom Shortcuts**:
   - Name: `Launchpad`
   - Command: `/usr/bin/python3 /home/<you>/.local/bin/launchpad` (or `~/.local/bin/launchpad`)
   - Shortcut: `Alt+Space`
2. *(Optional)* Add `launchpad --daemon` to **Startup Applications** for instant toggling, and use the **`Tahoe Wallpaper`** preset (`Ctrl+B`) for built-in frosted blur.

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
| `Enter` | Launch selected app detached (or open folder / launch inside folder) |
| `Drag & Drop` | Reorder tiles; drop onto folder to add; `Shift+Drop` onto app to create folder |
| `Ctrl+E` | Toggle **Jiggle / Edit Mode** (wobble + `×` hide badges) |
| `Right-Click` | Pin, copy command, create/move folder, rename, ungroup, hide app |
| `Esc` | Close menu / folder overlay / exit Edit mode / dismiss Launchpad |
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
