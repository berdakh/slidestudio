#!/usr/bin/env bash
set -euo pipefail

# Build the standalone GPL tools used by the native desktop installations.
# Keep the exact inputs, configuration and licenses with the distributed artifacts.
packaging_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$packaging_dir/.." && pwd)"
prefix="$root/build/ffmpeg"
sources="$root/build/ffmpeg-source"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$prefix" "$sources"
jobs="${FFMPEG_BUILD_JOBS:-4}"

ffmpeg_release=8.0.1
ffmpeg_archive="ffmpeg-$ffmpeg_release.tar.xz"
ffmpeg_sha=05ee0b03119b45c0bdb4df654b96802e909e0a752f72e4fe3794f487229e5a41
x264_revision=baee400fa9ced6f5481a728138fed6e867b0ff7f
x264_archive="x264-$x264_revision.tar.gz"
curl --fail --silent --show-error --location --retry 3     "https://ffmpeg.org/releases/$ffmpeg_archive" -o "$sources/$ffmpeg_archive"
(
    cd "$sources"
    if command -v sha256sum >/dev/null; then
        printf '%s  %s\n' "$ffmpeg_sha" "$ffmpeg_archive" | sha256sum -c -
    else
        printf '%s  %s\n' "$ffmpeg_sha" "$ffmpeg_archive" | shasum -a 256 -c -
    fi
)
git init -q "$work/x264-git"
git -C "$work/x264-git" fetch --depth 1 https://github.com/mirror/x264.git "$x264_revision"
git -C "$work/x264-git" archive --format=tar.gz --prefix=x264/     --output="$sources/$x264_archive" FETCH_HEAD
tar -xf "$sources/$x264_archive" -C "$work"
tar -xf "$sources/$ffmpeg_archive" -C "$work"

options=(--pkg-config-flags=--static)
if [[ "${MSYSTEM:-}" == UCRT64 ]]; then
    options+=(--extra-ldflags=-static)
fi
(
    cd "$work/x264"
    ./configure --prefix="$prefix" --enable-static --disable-cli --disable-opencl
    make -j "$jobs"
    make install
)
(
    cd "$work/ffmpeg-$ffmpeg_release"
    export PKG_CONFIG_PATH="$prefix/lib/pkgconfig"
    ./configure --prefix="$prefix" --disable-doc --disable-debug --disable-autodetect         --disable-network --disable-ffplay --enable-gpl --enable-libx264         "${options[@]}"
    make -j "$jobs"
    make install
)
cp "$packaging_dir/build_ffmpeg.sh" "$sources/"
cp "$work/x264/COPYING" "$sources/COPYING-x264.txt"
cp "$work/ffmpeg-$ffmpeg_release/COPYING.GPLv2" "$sources/COPYING-FFmpeg-GPLv2.txt"
"$prefix/bin/ffmpeg" -version > "$sources/Build configuration.txt"
