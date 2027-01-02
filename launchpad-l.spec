Name:           launchpad-l
Version:        2.1.0
Release:        1%{?dist}
Summary:        Full-screen application launcher for Wayland

License:        AGPL-3.0-or-later
URL:            https://github.com/miopadotorg/launchpad-l
Source0:        %{url}/archive/refs/tags/v%{version}/%{name}-%{version}.tar.gz

BuildArch:      noarch

BuildRequires:  python3

Requires:       gtk4 >= 4.8
Requires:       python3
Requires:       python3-gobject
Requires:       python3-pillow
Recommends:     gtk4-layer-shell
Recommends:     inter-fonts

%description
launchpad-l is a full-screen application launcher for Wayland compositors,
modelled on the Launchpad that macOS used to ship: a grid of large icons in
pages over a blurred wallpaper, folders made by dropping one icon onto another,
drag-to-arrange, an edit mode, and type-to-search.

It is written in Python with GTK4 and optional gtk4-layer-shell, and stays
resident behind a Unix socket so that it opens without a start-up delay.

%prep
%autosetup -n %{name}-%{version}

%build
# Pure Python; no build step required.

%install
install -Dpm 0755 launchpad %{buildroot}%{_bindir}/launchpad-l
ln -s launchpad-l %{buildroot}%{_bindir}/launchpad
for file in $(find launchpad_l -type f \( -name '*.py' -o -name '*.css' \)); do
    install -Dpm 0644 "$file" "%{buildroot}%{_datadir}/%{name}/lib/$file"
done
install -Dpm 0644 config/config.json %{buildroot}%{_datadir}/%{name}/config.json

%check
/usr/bin/python3 -B -m unittest

%files
%license LICENSE
%doc README.md
%{_bindir}/launchpad-l
%{_bindir}/launchpad
%{_datadir}/%{name}/

%changelog
* Sat Jan 02 2027 Miopa <281119648+miopadotorg@users.noreply.github.com> - 2.1.0-1
- Undo and redo for the layout, multiple selection, organizing by category
- Search finds app actions, does sums and conversions, forgives typing mistakes
- Show running apps and switch to their windows on Sway, Hyprland and niri
- Mark new apps, notice installs while open, arrange with the keyboard

* Tue Dec 29 2026 Miopa <281119648+miopadotorg@users.noreply.github.com> - 2.0.0-1
- Rewrite as a full-screen, paged grid over the blurred wallpaper
- Folders by drag and drop, live reordering between pages, edit mode
- Version 1 settings, layout and stock stylesheet are migrated with backups

* Tue Dec 22 2026 Miopa <281119648+miopadotorg@users.noreply.github.com> - 1.0.0-1
- Initial Fedora RPM package release
- Compact centered Liquid Glass card with optional classic fullscreen mode
- Instant warm socket daemon, app folders, drag-and-drop reorder, jiggle edit mode
- Cross-compositor Wayland support with graceful non-layer-shell fallback
