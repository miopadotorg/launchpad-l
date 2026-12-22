Name:           launchpad-l
Version:        1.0.0
Release:        1%{?dist}
Summary:        Lightweight macOS-inspired Liquid Glass application launcher for Wayland

License:        AGPL-3.0-or-later
URL:            https://github.com/miopadotorg/launchpad-l
Source0:        %{url}/archive/refs/tags/v%{version}/%{name}-%{version}.tar.gz

BuildArch:      noarch

Requires:       gtk4
Requires:       python3
Requires:       python3-gobject
Requires:       python3-pillow
Recommends:     gtk4-layer-shell
Recommends:     inter-fonts

%description
launchpad-l is a lightweight, fast, macOS-inspired Liquid Glass application
launcher for Wayland compositors (Hyprland, Sway/SwayFX, MangoWM, Niri, River,
Labwc, Wayfire) as well as GNOME, KDE Plasma, COSMIC, and X11 fallback.

Built with Python 3, GTK4, and optional gtk4-layer-shell, it features a warm
resident Unix-socket daemon for near-instant toggling, fuzzy frecency search,
macOS-style app folders with drag-and-drop reordering, jiggle/edit mode,
horizontal swipe paging, live-reloaded CSS/config, and three card background
modes (solid frosted glass, gradient, and cached blurred image).

%prep
%autosetup -n %{name}-%{version}

%build
# Pure Python script; no build step required.

%install
install -Dpm 0755 launchpad %{buildroot}%{_bindir}/launchpad-l
ln -s launchpad-l %{buildroot}%{_bindir}/launchpad
install -Dpm 0644 config/config.json %{buildroot}%{_datadir}/%{name}/config.json
install -Dpm 0644 config/style.css %{buildroot}%{_datadir}/%{name}/style.css

%check
/usr/bin/python3 -B -c "import ast, pathlib; ast.parse(pathlib.Path('launchpad').read_text(encoding='utf-8'))"

%files
%license LICENSE
%doc README.md
%{_bindir}/launchpad-l
%{_bindir}/launchpad
%{_datadir}/%{name}/

%changelog
* Tue Dec 22 2026 Miopa <281119648+miopadotorg@users.noreply.github.com> - 1.0.0-1
- Initial Fedora RPM package release
- Compact centered Liquid Glass card with optional classic fullscreen mode
- Instant warm socket daemon, app folders, drag-and-drop reorder, jiggle edit mode
- Cross-compositor Wayland support with graceful non-layer-shell fallback
