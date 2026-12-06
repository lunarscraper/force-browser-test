#!/bin/sh
# Machbarkeitstest: Shrub-Editor in Chromium ohne Fenster auf der Akai Force.
# Aufruf per SSH als root:   sh /media/Volume/fbt/force_test.sh [Sekunden]
# Ergebnisse landen im Ordner "ergebnis" neben diesem Skript.
SECS=${1:-60}
DIR=$(cd "$(dirname "$0")" && pwd)
IMG=$DIR/rootfs.img
MNT=/tmp/fbt-root
RES=$DIR/ergebnis

say() { echo "== $*"; }
fail() { echo "!! $*"; cleanup; exit 1; }

cleanup() {
  # alle Prozesse im Test-System beenden, dann aushaengen
  for p in /proc/[0-9]*; do
    [ "$(readlink "$p/root" 2>/dev/null)" = "$MNT" ] && kill -9 "${p#/proc/}" 2>/dev/null
  done
  sleep 1
  for m in dev/pts dev sys proc tmp; do umount "$MNT/$m" 2>/dev/null || umount -l "$MNT/$m" 2>/dev/null; done
  umount "$MNT" 2>/dev/null || umount -l "$MNT" 2>/dev/null
}

[ "$(id -u)" = 0 ] || { echo "Bitte als root ausfuehren."; exit 1; }

if [ ! -f "$IMG" ]; then
  [ -f "$IMG.gz" ] || { echo "rootfs.img.gz fehlt in $DIR"; exit 1; }
  say "Entpacke rootfs.img.gz (dauert ein paar Minuten) ..."
  gunzip -c "$IMG.gz" > "$IMG.part" && mv "$IMG.part" "$IMG" || { rm -f "$IMG.part"; echo "Entpacken fehlgeschlagen"; exit 1; }
fi

say "System-Check"
uname -a
grep -m1 -i "model name\|Processor" /proc/cpuinfo
grep -E "MemTotal|MemAvailable" /proc/meminfo
[ -e /dev/snd/seq ] && echo "ALSA-Sequencer: ja" || echo "ALSA-Sequencer: NEIN (MIDI-Teil wird nicht gehen)"
ping -c1 -W3 shrub.audio >/dev/null 2>&1 && echo "Internet: ja" || echo "Internet: Ping ging nicht (kann trotzdem klappen)"

cleanup
mkdir -p "$MNT"
mount -t ext4 -o loop "$IMG" "$MNT" 2>/dev/null || mount -o loop "$IMG" "$MNT" || fail "Image laesst sich nicht einhaengen (Loop/ext4)"
mount -t proc proc "$MNT/proc" || fail "proc"
mount --bind /sys "$MNT/sys" || fail "sys"
mount --bind /dev "$MNT/dev" || fail "dev"
mount --bind /dev/pts "$MNT/dev/pts" 2>/dev/null
mount -t tmpfs -o size=256m tmpfs "$MNT/tmp" || fail "tmp"
if grep -q nameserver /etc/resolv.conf 2>/dev/null; then cat /etc/resolv.conf > "$MNT/etc/resolv.conf"
else echo "nameserver 192.168.178.1" > "$MNT/etc/resolv.conf"; fi

say "Starte Test ($SECS s). Bitte nichts anderes an der Force machen."
chroot "$MNT" /bin/bash /opt/fbt/run_test.sh "$SECS"
rc=$?

rm -rf "$RES"; mkdir -p "$RES"
cp -r "$MNT/root/result/." "$RES/" 2>/dev/null
cleanup
say "Fertig (Code $rc). Ergebnisse: $RES"
say "Bitte den ganzen Ordner per WinSCP holen und mir schicken (gezippt)."
