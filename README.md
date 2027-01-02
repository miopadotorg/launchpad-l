# launchpad-l

A full-screen application launcher for **Wayland**, modelled on the Launchpad
that macOS shipped up to version 15: large icons in pages over your blurred
wallpaper, folders, drag-to-arrange and type-to-search. It then fixes what
Launchpad never did: undo, moving several icons at once, tidying up by itself,
and a search that does more than find names.

Written in Python with GTK4 and optional `gtk4-layer-shell`. No Electron, no
web view. It is an independent project and ships no Apple artwork.

## Features

- **Paged 7×5 grid** with page dots. Swipe with two fingers, drag sideways with
  the mouse, scroll, or press `Ctrl+←/→`.
- **Folders.** Drop one app onto another to make a folder, named after the
  apps' category. It opens with a zoom, has an editable title and its own pages,
  and you drag an app out of it to remove it.
- **Arrange by hand.** Drag icons and the others move out of the way. Hold a
  dragged icon at the screen edge to reach the next page, or past the last one
  to make a new page. The layout is kept page by page.
- **Edit mode.** Long-press an icon, hold `Alt`, or press `Ctrl+E`: icons
  wiggle and show a `×` badge that hides them.
- **Undo.** `Ctrl+Z` takes back any change to the layout, up to 50 steps.
- **Move several at once.** `Ctrl`+click icons (or click them in edit mode), then
  drag them together onto a page or into a folder.
- **Organize into Folders** files your apps by category in one click and leaves
  the ones you use most in front.
- **Search as you type** across every app, inside folders too. It ignores
  accents, forgives typing mistakes and ranks what you open often higher. It also
  finds what apps can do ("private" → *New Private Window*), does sums
  (`15% of 80`) and converts units (`10 km in mi`).
- **Knows what is open.** A dot marks apps with a window, and opening one
  switches to it. Works on Sway; Hyprland and niri are supported but not yet
  tested in a real session.
- **New apps are marked** with a blue dot until you open them, for two weeks at
  most.
- **Works without a mouse**, arranging included. `F1` lists the shortcuts.
- **Your wallpaper, blurred.** Found automatically for swww/awww, swaybg,
  hyprpaper, waypaper, Sway, KDE Plasma, COSMIC and GNOME-style desktops, or
  use a colour, a gradient or your own picture.
- **Opens at once.** A small background process waits on a Unix socket.
- **Live.** Installed and removed apps, `config.json` and `style.css` are picked
  up at once.

## Compared with macOS Launchpad

| Behaviour | launchpad-l |
|---|---|
| Full screen over a blurred wallpaper, search field on top | Same |
| Manual arrangement in pages, new apps added at the end | Same |
| Folders by dropping icon onto icon, named by category | Same |
| Edit mode with wiggling icons and `×` | Same, but `×` hides the app; it never uninstalls it |
| Reopens on the page you left | Same, while the background process runs |
| Trackpad pinch to open | Not built in: bind a gesture to `launchpad` in your compositor |
| "New app" dots on icons | Same |
| Download progress on icons | Not available |

What launchpad-l adds:

| | macOS Launchpad | launchpad-l |
|---|---|---|
| Undo a layout change | No | `Ctrl+Z`, `Ctrl+Shift+Z` |
| Move several icons together | No | Yes |
| Sort apps into folders for you | No | Yes, and you can undo it |
| Arrange with the keyboard | No | `Ctrl+Shift`+arrows |
| Search for app actions, sums, units | No (that is Spotlight) | Yes |
| Typing mistakes in the search | No | Forgiven |
| Choose between an app's open windows | No | In its right-click menu |
| Hide an app without uninstalling it | No | Yes, restore one or all |
| Grid size, themes, card mode, sort by most used | Not in its settings | Yes |

## Dependencies

GTK 4.8 or newer. The **Choose Image…** dialog needs GTK 4.10.

### Fedora

```bash
sudo dnf install -y gtk4 python3-gobject gtk4-layer-shell python3-pillow
```

```bash
sudo dnf install -y inter-fonts   # optional font
```

### Arch Linux

```bash
sudo pacman -S gtk4 python-gobject gtk4-layer-shell python-pillow
```

```bash
sudo pacman -S inter-font   # optional font
```

### Debian / Ubuntu

```bash
sudo apt install -y libgtk-4-1 python3-gi gir1.2-gtk-4.0 gir1.2-gtk4layershell-1.0 python3-pil
```

```bash
sudo apt install -y fonts-inter   # optional font
```

### openSUSE Tumbleweed

```bash
sudo zypper install gtk4 typelib-1_0-Gtk-4_0 python3-gobject libgtk4-layer-shell0 typelib-1_0-Gtk4LayerShell-1_0 python3-Pillow
```

`gtk4-layer-shell` is optional. Without it, or on desktops that do not support
it (GNOME), Launchpad opens as an ordinary full-screen window.

`launchpad` starts with `#!/usr/bin/python3` on purpose, so that it finds the
system's GTK bindings even if pyenv, uv, conda or Homebrew put another Python
first in `PATH`.

## Installation

```bash
git clone https://github.com/miopadotorg/launchpad-l.git
cd launchpad-l
./install.sh
```

This puts `launchpad` in `~/.local/bin` and its Python package in
`~/.local/share/launchpad-l/lib`. Make sure `~/.local/bin` is on your
compositor's `PATH`.

To do the same by hand:

```bash
install -Dm755 launchpad ~/.local/bin/launchpad
mkdir -p ~/.local/share/launchpad-l/lib
cp -r launchpad_l ~/.local/share/launchpad-l/lib/
```

### Upgrading from 1.x

Settings and layout are converted on first start, and the originals are kept:

- `config.json` → `config.json.v1.bak`. Values you had changed are kept; the old
  defaults are replaced by the new ones (full screen, 7×5 grid).
- `layout.json` → `layout.json.v1.bak`. Your order and folders become pages,
  with pinned apps first.
- An unmodified `style.css` is renamed to `style.v1.css.bak`. **A customised
  one is left in place, but its `.launchpad-*` selectors no longer match**: move
  your changes to the `.lp-*` classes.

"Pin to Top" is now **Move to First Page**, and `Shift`+drop is no longer needed
to make a folder. Apps whose desktop file excludes your desktop (`OnlyShowIn`,
`NotShowIn`) are no longer listed.

## Compositor configuration

The launcher animates itself. If your compositor also animates layer surfaces,
turn that off for the `launchpad` namespace to avoid a double animation.

### MangoWM (`~/.config/mango/config.conf`)

```conf
bind=Alt,space,spawn,launchpad
exec_once = sh -lc 'launchpad --daemon'
```

### Hyprland (`~/.config/hypr/hyprland.conf`)

```ini
bind = ALT, SPACE, exec, launchpad
exec-once = sh -lc 'launchpad --daemon'
layerrule = noanim, launchpad
```

On Hyprland 0.53 and newer, use the new rule syntax to set `no_anim` for
`match:namespace launchpad`.

### Sway / SwayFX (`~/.config/sway/config`)

```swayconfig
bindsym $mod+d exec launchpad
exec sh -lc 'launchpad --daemon'
```

### Niri (`~/.config/niri/config.kdl`)

```kdl
spawn-at-startup "sh" "-lc" "launchpad --daemon"

binds {
    Alt+Space { spawn "launchpad"; }
}
```

### River (`~/.config/river/init`)

```sh
riverctl spawn "sh -lc 'launchpad --daemon'"
riverctl map normal Alt Space spawn launchpad
```

### Labwc

In `~/.config/labwc/autostart`:

```sh
launchpad --daemon &
```

Inside `<keyboard>` in `~/.config/labwc/rc.xml`:

```xml
<keybind key="A-space">
  <action name="Execute" command="launchpad" />
</keybind>
```

### KDE Plasma and GNOME

Add `launchpad --daemon` to your autostart applications, then create a custom
keyboard shortcut (for example `Alt+Space`) that runs `~/.local/bin/launchpad`.

### Waybar

```jsonc
"custom/launchpad": {
  "format": "Apps",
  "tooltip-format": "Launchpad",
  "on-click": "launchpad"
}
```

### Translucent backgrounds

The default background is an opaque, pre-blurred picture, so no compositor blur
is needed. The **Obsidian Glass** and **Lavender Mist** presets are translucent;
enable layer blur for the `launchpad` namespace if you want them frosted.

## Controls

| Mouse and touchpad | Action |
|---|---|
| Click | Open the app or folder |
| Click empty space | Close the folder, then Launchpad |
| Drag an icon | Move it; drop onto an icon or folder to group |
| Drag empty space, two-finger swipe, wheel | Change page |
| Long press | Edit mode |
| Right click | Menu for the app, folder, selection or empty space |
| `Ctrl`+click, or click in edit mode | Select several apps |
| Middle click | Open a new window, even if the app is running |

| Key | Action |
|---|---|
| Type | Search |
| Arrows, then `Enter` | Select and open, or switch to its open window |
| `Ctrl+Enter` | Open a new window, even if the app is running |
| `↑` from the top row | Reach the answer and app actions |
| `Ctrl+1` … `Ctrl+9` | Open that app on the page |
| `Shift+←/→` | Select text in the search field |
| `Ctrl+←/→`, `Page Up/Down`, `Tab` / `Shift+Tab` | Change page |
| `Ctrl+E`, or hold `Alt` | Edit mode |
| `Space` | Add the app to the selection (in edit mode) |
| `Ctrl+Shift`+arrows | Move the icon |
| `Delete` | Hide the selected apps (in edit mode) |
| `Ctrl+Z` / `Ctrl+Shift+Z` | Undo / redo a layout change |
| `Esc` | Cancel drag, close folder, clear search, leave edit mode, close |
| `Ctrl+B` | Next background preset |
| `Ctrl+Shift+B` | Choose a background picture |
| `Ctrl+R` | Reload |
| `F1` | List of shortcuts |

| Command | Action |
|---|---|
| `launchpad` | Open or close |
| `launchpad --show` / `--hide` | Open, or close |
| `launchpad --daemon` | Start hidden in the background |
| `launchpad --reload` | Re-read settings, style and applications |
| `launchpad --next-bg` | Next background preset |
| `launchpad --quit` | Stop the background process |

## Settings

`~/.config/launchpad/config.json` is applied as soon as you save it.

| Key | Default | Meaning |
|---|---|---|
| `grid_columns`, `grid_rows` | `7`, `5` | Icons per page (2–12 by 1–10) |
| `icon_size` | `0` | Pixels, 32–256; `0` follows the screen size |
| `fullscreen` | `true` | `false` for a centred card |
| `corner_radius` | `22` | Corner radius of the card |
| `animation_duration_ms` | `260` | `0` turns animations off |
| `background` | wallpaper, blur 36 | `mode` is `wallpaper`, `image`, `solid` or `gradient` |
| `presets` | four | Backgrounds offered in the menu |
| `font_family` | `"Inter"` | |
| `sort_mode` | `"manual"` | `"frecency"` puts the most used first |
| `close_on_focus_loss` | `true` | Close when another window takes focus |
| `show_menu_button` | `true` | The `⋮` button |
| `switch_to_running` | `true` | Opening an app that is running goes to its window; `false` always starts it |

Other files:

- `~/.config/launchpad/style.css` — your CSS overrides.
- `~/.config/launchpad/layout.json` — pages, folders and hidden apps.
- `~/.config/launchpad/backgrounds/` — your pictures; `default.jpg` (or `.png`,
  `.webp`) is used when no wallpaper can be detected.
- `~/.local/share/launchpad/usage.json` — how often each app was opened.

## Development

```bash
python3 -B -m unittest
```

Run it from the repository root; the tests need no display and no GTK.
`launchpad` is a small entry script, the code is in `launchpad_l/`, and the
widgets are in `launchpad_l/ui/`.

## License

GNU Affero General Public License v3.0 or later (`AGPL-3.0-or-later`). See
[LICENSE](LICENSE).
