# force-browser-test

Machbarkeitstest: laeuft der Shrub-Editor (shrub.audio/editor) in Chromium ohne Fenster auf der Akai Force (armv7)?

- `build_rootfs.sh` baut per GitHub Actions ein Debian-bookworm-armhf-System mit Chromium als ext4-Image.
- `force_test.sh` haengt es auf der Force ein (Loop + chroot), startet den Test, raeumt danach auf.
- `test/` laeuft im Debian-System: PulseAudio-Null-Sink + Aufnahme, Chromium headless, Steuerung ueber das
  DevTools-Protokoll, virtueller MIDI-Port, Messung von CPU/RAM, Auswertung.

Bauen: Actions -> rootfs -> Run workflow. Artefakt `force-browser-test` herunterladen. Weiter siehe ANLEITUNG.txt.
