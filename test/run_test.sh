#!/bin/bash
# Laeuft im Debian-System (chroot): Audio-Senke, Aufnahme, Chromium, Treiber, Auswertung.
SECS=${1:-60}
OUT=/root/result
rm -rf "$OUT"; mkdir -p "$OUT"
exec > >(tee "$OUT/log.txt") 2>&1
export HOME=/root XDG_RUNTIME_DIR=/tmp/xdg PULSE_SERVER=unix:/tmp/xdg/pulse/native
mkdir -p "$XDG_RUNTIME_DIR/pulse"; chmod 700 "$XDG_RUNTIME_DIR"
dpkg-query -W chromium

echo "== Audio-Senke (PulseAudio, Null-Sink 44,1 kHz)"
pulseaudio --daemonize=yes --exit-idle-time=-1 -n \
  -L "module-native-protocol-unix socket=/tmp/xdg/pulse/native auth-anonymous=1" \
  -L "module-null-sink sink_name=rec rate=44100 channels=2" --log-target=file:/tmp/pulse.log
sleep 2
pactl set-default-sink rec || { echo "PulseAudio laeuft nicht"; cat /tmp/pulse.log; exit 2; }
parec -d rec.monitor --format=s16le --rate=44100 --channels=2 --file-format=wav "$OUT/shrub.wav" &
REC=$!

echo "== Chromium ohne Fenster"
nice -n 5 chromium --headless=new --no-sandbox --disable-gpu --disable-dev-shm-usage \
  --no-first-run --user-data-dir=/root/chr --window-size=1280,900 \
  --autoplay-policy=no-user-gesture-required --remote-debugging-port=9222 \
  --remote-allow-origins='*' about:blank > /tmp/chromium.log 2>&1 &
CHR=$!

python3 /opt/fbt/drive.py --secs "$SECS" --out "$OUT"
DRV=$?

kill -INT $REC 2>/dev/null; sleep 1
kill $CHR 2>/dev/null; sleep 2; pkill -9 -f chromium 2>/dev/null
pulseaudio --kill 2>/dev/null
tail -n 40 /tmp/chromium.log > "$OUT/chromium_log.txt"

echo "== Auswertung"
python3 /opt/fbt/analyze.py "$OUT/shrub.wav" "$OUT/stats.csv" | tee "$OUT/ergebnis.txt"
exit $DRV
