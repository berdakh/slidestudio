#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/binary-inputs.sh
pkg=$(mktemp -d)
trap 'rm -rf "$pkg"' EXIT
mkdir -p "$pkg"/{DEBIAN,usr/bin,usr/share/{slidestudio,applications}}
cat > "$pkg/DEBIAN/control" <<'EOF'
Package: slidestudio-professional
Version: 1.7.0
Architecture: amd64
Maintainer: SlideStudio project <slidestudio@localhost>
Depends: util-linux, libseccomp2, libc6 (>= 2.35), libstdc++6, libglib2.0-0, libdbus-1-3, libfontconfig1, libx11-xcb1, libxcb-xkb1, libxcb-render-util0, libxcb-image0, libxcb-randr0, libxcb-sync1, libxcb-xfixes0, libwayland-client0, libwayland-egl1, libwayland-cursor0, ffmpeg, libxcb-cursor0, libxkbcommon-x11-0, libxcb-icccm4, libxcb-keysyms1, libxcb-shape0, libxcb-xinerama0, libegl1, libgl1, fonts-dejavu-core, libpulse0
Recommends: libpipewire-0.3-0, xdg-desktop-portal, gstreamer1.0-tools, gstreamer1.0-pipewire, gstreamer1.0-plugins-base, gstreamer1.0-plugins-good, libreoffice-impress, texlive-latex-base, texlive-fonts-recommended, pulseaudio-utils, curl
Section: education
Priority: optional
Description: SlideStudio Professional offline lecture editor
 Installs a launcher and application wheel for Python 3.12.
 Includes CPython and offline Python dependencies in a user-local environment.
EOF
python3.12 -m pip wheel --no-deps . -w "$pkg/usr/share/slidestudio"
base="$pkg/usr/share/slidestudio"
cp README.md STATUS.md "$base/"
if [[ ${SLIDESTUDIO_REVISION:-} =~ ^[0-9a-f]{40}$ ]]; then
    printf "%s\n" "$SLIDESTUDIO_REVISION" > "$base/GIT_COMMIT"
fi
cp "$cache/python.tar.gz" "$base/"
python3.12 -m pip download --only-binary=:all: --no-deps --require-hashes -r scripts/runtime.lock -d "$base/wheels"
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
dpkg-deb -Znone --root-owner-group --build "$pkg" ../SlideStudio-1.7.0-amd64.deb

if [[ ${BUILD_APPIMAGE:-0} == 1 ]]; then
    rm -r "$pkg/DEBIAN"
    ln -s usr/bin/slidestudio-professional "$pkg/AppRun"
    sed 's|Exec=/usr/bin/|Exec=|' "$pkg/usr/share/applications/slidestudio-professional.desktop" > "$pkg/slidestudio.desktop"
    cp src/slidestudio/slidestudio.svg "$pkg/"
    ln -s slidestudio.svg "$pkg/.DirIcon"
    image=../SlideStudio-1.7.0-x86_64.AppImage
    mksquashfs "$pkg" "$image" -offset "$(stat -c%s "$cache/runtime-x86_64")" -noappend -all-root -no-progress -processors 3 -noD
    dd if="$cache/runtime-x86_64" of="$image" bs=1M conv=notrunc status=none
    chmod 755 "$image"
fi
