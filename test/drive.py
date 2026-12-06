#!/usr/bin/env python3
"""Steuert Chromium (DevTools-Protokoll): Shrub-Editor laden, Ton und MIDI einschalten,
per virtuellem MIDI-Port ein Arpeggio spielen und dabei CPU/RAM der Force mitschreiben."""
import argparse, base64, json, os, threading, time, urllib.request

import websocket  # python3-websocket

URL = "https://shrub.audio/editor/"
ORIGIN = "https://shrub.audio"
PORT_NAME = "FBT Test"


def log(*a):
    print("[drive]", *a, flush=True)


class CDP:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=60, suppress_origin=True)
        self.n = 0

    def call(self, method, **params):
        self.n += 1
        my = self.n
        self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == my:
                if "error" in msg:
                    raise RuntimeError("%s: %s" % (method, msg["error"]))
                return msg.get("result", {})

    def js(self, expr, await_promise=False):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=await_promise)
        if "exceptionDetails" in r:
            return "JS-Fehler: %s" % r["exceptionDetails"].get("text")
        return r.get("result", {}).get("value")

    def shot(self, path):
        try:
            data = self.call("Page.captureScreenshot", format="png")["data"]
            open(path, "wb").write(base64.b64decode(data))
            log("Bildschirmfoto", os.path.basename(path))
        except Exception as e:
            log("Bildschirmfoto fehlgeschlagen:", e)


def devtools(path):
    for _ in range(90):
        try:
            return json.load(urllib.request.urlopen("http://127.0.0.1:9222" + path, timeout=2))
        except Exception:
            time.sleep(1)
    raise SystemExit("Chromium antwortet nicht (siehe chromium_log.txt)")


# ---------- Messung ----------
TCK = os.sysconf("SC_CLK_TCK")


def proc_ticks():
    """Summe utime+stime je Gruppe: chromium, MPC, alles."""
    groups = {"chromium": 0, "mpc": 0}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            raw = open("/proc/%s/stat" % pid).read()
        except OSError:
            continue
        comm = raw[raw.find("(") + 1:raw.rfind(")")]
        f = raw[raw.rfind(")") + 2:].split()
        t = int(f[11]) + int(f[12])
        if "chrom" in comm.lower():
            groups["chromium"] += t
        elif comm == "MPC" or comm.startswith("MPC"):
            groups["mpc"] += t
    cpu = open("/proc/stat").readline().split()[1:]
    vals = list(map(int, cpu))
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
    return groups, sum(vals), idle


def mem_avail_mb():
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable"):
            return int(line.split()[1]) // 1024
    return -1


def monitor(stop, out_csv, start):
    ncpu = os.cpu_count() or 1
    g0, tot0, idle0 = proc_ticks()
    t0 = time.time()
    with open(out_csv, "w") as f:
        f.write("zeit_s;force_gesamt_proz;chromium_proz_eines_kerns;mpc_proz_eines_kerns;ram_frei_mb\n")
        while not stop.wait(2.0):
            g1, tot1, idle1 = proc_ticks()
            t1 = time.time()
            dt = t1 - t0
            busy = 100.0 * (1 - (idle1 - idle0) / max(1, tot1 - tot0))
            ch = 100.0 * (g1["chromium"] - g0["chromium"]) / TCK / dt
            mp = 100.0 * (g1["mpc"] - g0["mpc"]) / TCK / dt
            f.write("%.0f;%.0f;%.0f;%.0f;%d\n" % (t1 - start, busy, ch, mp, mem_avail_mb()))
            f.flush()
            g0, tot0, idle0, t0 = g1, tot1, idle1, t1
    log("Messung: %d Kerne" % ncpu)


# ---------- Seite bedienen ----------
JS_ELEMENTS = r"""
(() => {
  const out = [];
  document.querySelectorAll('button,[role=button],label,select,input,a').forEach(e => {
    const t = (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ');
    if (t) out.push(e.tagName + ': ' + t.slice(0, 80));
  });
  return out.join('\n');
})()
"""

JS_SWITCH_ON = r"""
(() => {
  const res = [];
  const want = [/browser\s*sound/i, /midi\s*in/i];
  const els = [...document.querySelectorAll('button,[role=button],label,input[type=checkbox],div,span')];
  for (const re of want) {
    const hit = els.find(e => e.children.length < 4 && re.test(e.innerText || ''));
    if (!hit) { res.push('nicht gefunden: ' + re); continue; }
    const txt = (hit.innerText || '').toLowerCase();
    const box = hit.querySelector && hit.querySelector('input[type=checkbox]');
    if ((box && box.checked) || /\bon\b/.test(txt)) { res.push('schon an: ' + hit.innerText.trim()); continue; }
    (box || hit).click();
    res.push('geklickt: ' + hit.innerText.trim());
  }
  document.querySelectorAll('select').forEach(s => {
    const o = [...s.options].find(o => /FBT/i.test(o.text));
    if (o) { s.value = o.value; s.dispatchEvent(new Event('change', {bubbles: true})); res.push('MIDI-Auswahl: ' + o.text); }
  });
  return res.join('\n');
})()
"""

JS_MIDI = r"""
navigator.requestMIDIAccess ? navigator.requestMIDIAccess({sysex: false})
  .then(a => 'MIDI-Eingaenge: ' + ([...a.inputs.values()].map(i => i.name).join(', ') || 'keine'))
  .catch(e => 'MIDI verweigert: ' + e) : 'kein Web MIDI'
"""

JS_AUDIO = r"""
(() => { try { const C = window.AudioContext || window.webkitAudioContext;
  return 'AudioContext vorhanden: ' + !!C + ', WebAssembly: ' + (typeof WebAssembly); } catch (e) { return String(e); } })()
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=int, default=60)
    ap.add_argument("--out", default="/root/result")
    a = ap.parse_args()
    start = time.time()

    midi = None
    try:
        import rtmidi
        midi = rtmidi.MidiOut(rtmidi.API_LINUX_ALSA)
        midi.open_virtual_port(PORT_NAME)
        log("virtueller MIDI-Port '%s' angelegt" % PORT_NAME)
    except Exception as e:
        log("MIDI-Port ging nicht:", e)

    ver = devtools("/json/version")
    log("Browser:", ver.get("Browser"))
    browser = CDP(ver["webSocketDebuggerUrl"])
    try:
        browser.call("Browser.grantPermissions", origin=ORIGIN, permissions=["midi", "midiSysex"])
        log("MIDI-Erlaubnis erteilt")
    except Exception as e:
        log("MIDI-Erlaubnis:", e)

    page_ws = next(t["webSocketDebuggerUrl"] for t in devtools("/json/list") if t.get("type") == "page")
    page = CDP(page_ws)
    page.call("Page.enable")
    page.call("Runtime.enable")

    stop = threading.Event()
    mon = threading.Thread(target=monitor, args=(stop, os.path.join(a.out, "stats.csv"), start), daemon=True)
    mon.start()

    t_load = time.time()
    page.call("Page.navigate", url=URL)
    for _ in range(60):
        if page.js("document.readyState") == "complete":
            break
        time.sleep(1)
    log("Seite geladen nach %.1f s" % (time.time() - t_load))
    time.sleep(10)
    page.shot(os.path.join(a.out, "01_geladen.png"))
    open(os.path.join(a.out, "elemente.txt"), "w").write(str(page.js(JS_ELEMENTS)))
    log(page.js(JS_AUDIO))
    log(page.js(JS_MIDI, await_promise=True))
    log("Schalter:\n" + str(page.js(JS_SWITCH_ON)))
    time.sleep(3)
    page.shot(os.path.join(a.out, "02_bereit.png"))

    if midi:
        log("spiele %d s Arpeggio (A-Moll, 16tel, 120 BPM)" % a.secs)
        notes = [57, 60, 64, 69, 72, 69, 64, 60]
        t_end = time.time() + a.secs
        i = 0
        shot_done = False
        while time.time() < t_end:
            n = notes[i % len(notes)]
            midi.send_message([0x90, n, 100])
            time.sleep(0.1)
            midi.send_message([0x80, n, 0])
            time.sleep(0.025)
            i += 1
            if not shot_done and time.time() > t_end - a.secs / 2:
                page.shot(os.path.join(a.out, "03_spielt.png"))
                shot_done = True
        midi.send_message([0xB0, 123, 0])
    else:
        log("kein MIDI: warte %d s und messe nur" % a.secs)
        time.sleep(a.secs)
    time.sleep(2)
    stop.set()
    mon.join(3)
    log("fertig nach %.0f s" % (time.time() - start))


if __name__ == "__main__":
    main()
