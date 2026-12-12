#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
pkg=$(mktemp -d)
trap 'rm -rf "$pkg"' EXIT
mkdir -p "$pkg"/{DEBIAN,usr/bin,usr/share/{slidestudio,applications}}
cat > "$pkg/DEBIAN/control" <<'EOF'
Package: slidestudio-professional
Version: 1.5.0
Architecture: amd64
Maintainer: SlideStudio project <slidestudio@localhost>
Depends: util-linux, libseccomp2, python3.12, python3.12-venv, ffmpeg, libxcb-cursor0, libxkbcommon-x11-0, libxcb-icccm4, libxcb-keysyms1, libxcb-shape0, libxcb-xinerama0, libegl1, libgl1, fonts-dejavu-core, libpulse0
Recommends: xdg-desktop-portal, gstreamer1.0-tools, gstreamer1.0-pipewire, gstreamer1.0-plugins-base, gstreamer1.0-plugins-good, libreoffice-impress, texlive-latex-base, texlive-fonts-recommended, pulseaudio-utils, curl
Section: education
Priority: optional
Description: SlideStudio Professional offline lecture editor
 Installs a launcher and application wheel for Python 3.12.
 First launch installs Python dependencies in a user-local environment.
EOF
python3.12 -m pip wheel --no-deps . -w "$pkg/usr/share/slidestudio"
cp -r beamer-example README.md STATUS.md "$pkg/usr/share/slidestudio/"
mkdir -p "$pkg/usr/share/slidestudio/docs"
cp docs/performance.png docs/production.png docs/drafting.png "$pkg/usr/share/slidestudio/docs/"
mkdir -p "$pkg/usr/share/slidestudio/signal-example"
cp -r signal-example/{assets,manifest.json,lecture.srt,chapters.txt} "$pkg/usr/share/slidestudio/signal-example/"
chmod -R a+rX "$pkg/usr/share/slidestudio"
install -m 644 scripts/runtime.lock "$pkg/usr/share/slidestudio/"
install -Dm644 src/slidestudio/slidestudio.svg "$pkg/usr/share/icons/hicolor/scalable/apps/slidestudio.svg"
install -m755 scripts/launcher.sh "$pkg/usr/bin/slidestudio-professional"
chmod 755 "$pkg/usr/bin/slidestudio-professional"
cat > "$pkg/usr/share/applications/slidestudio-professional.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=SlideStudio Professional
Exec=/usr/bin/slidestudio-professional
Icon=slidestudio
Categories=Education;AudioVideo;
Terminal=true
EOF
dpkg-deb --root-owner-group --build "$pkg" ../SlideStudio-1.5-amd64.deb
