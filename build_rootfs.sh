#!/bin/bash
# Baut ein Debian-armhf-System mit Chromium als ext4-Image (rootfs.img.gz) fuer den Machbarkeitstest auf der Force.
set -euo pipefail
SUITE=${SUITE:-bookworm}
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$HERE/work/root
OUT=$HERE/out
rm -rf "$HERE/work" "$OUT"; mkdir -p "$HERE/work" "$OUT"
PKGS=chromium,pulseaudio,pulseaudio-utils,python3,python3-websocket,python3-rtmidi,alsa-utils,procps,ca-certificates,fonts-dejavu-core
KEYRING=/usr/share/keyrings/debian-archive-keyring.gpg
[ -f "$KEYRING" ] || { echo "debian-archive-keyring fehlt"; exit 1; }
mmdebstrap --arch=armhf --variant=apt --include="$PKGS" --keyring="$KEYRING" \
  --customize-hook='rm -rf "$1"/var/cache/apt/archives/*.deb "$1"/var/lib/apt/lists/*' \
  "$SUITE" "$ROOT" \
  "deb http://deb.debian.org/debian $SUITE main" \
  "deb http://deb.debian.org/debian $SUITE-updates main" \
  "deb http://deb.debian.org/debian-security $SUITE-security main"
install -d "$ROOT/opt/fbt"
install -m 755 "$HERE"/test/* "$ROOT/opt/fbt/"
chroot "$ROOT" dpkg-query -W chromium python3-rtmidi python3-websocket pulseaudio | tee "$OUT/versionen.txt"
SIZE_MB=$(( $(du -sm "$ROOT" | cut -f1) + 800 ))
# Features weglassen, die aeltere Kernel nicht kennen
mkfs.ext4 -q -L fbtroot -O ^metadata_csum,^metadata_csum_seed,^orphan_file,^64bit -d "$ROOT" "$OUT/rootfs.img" "${SIZE_MB}M"
pigz -6 "$OUT/rootfs.img"
install -m 755 "$HERE/force_test.sh" "$OUT/"
install -m 644 "$HERE/ANLEITUNG.txt" "$OUT/"
ls -la "$OUT"
