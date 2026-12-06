#!/usr/bin/env python3
"""Wertet die Aufnahme und die Messwerte aus und schreibt ein kurzes Urteil."""
import math, struct, sys, wave


def wav_report(path):
    try:
        w = wave.open(path, "rb")
    except Exception as e:
        print("Aufnahme: nicht lesbar (%s)" % e)
        return None
    rate, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
    data = w.readframes(n)
    w.close()
    samples = struct.unpack("<%dh" % (len(data) // 2), data[: len(data) // 2 * 2])
    dur = n / float(rate)
    print("Aufnahme: %.1f s, %d Hz, %d Kanaele" % (dur, rate, ch))
    if not samples:
        print("Aufnahme: leer")
        return {"dur": dur, "ton": 0}
    peak = max(abs(s) for s in samples)
    print("Spitzenpegel: %.1f dBFS" % (20 * math.log10(max(peak, 1) / 32768.0)))
    win = int(rate * 0.1) * ch
    levels = []
    for i in range(0, len(samples) - win, win):
        blk = samples[i:i + win]
        rms = math.sqrt(sum(s * s for s in blk) / len(blk))
        levels.append(20 * math.log10(max(rms, 1) / 32768.0))
    loud = [i for i, l in enumerate(levels) if l > -50]
    print("Fenster mit Ton (100 ms, ueber -50 dBFS): %d von %d" % (len(loud), len(levels)))
    gaps = 0
    if loud:
        first, last = loud[0], loud[-1]
        run = 0
        for l in levels[first:last + 1]:
            if l < -60:
                run += 1
            else:
                if run >= 3:
                    gaps += 1
                run = 0
        print("Luecken >= 300 ms mitten im Spiel: %d" % gaps)
    return {"dur": dur, "ton": len(loud), "gaps": gaps}


def stats_report(path):
    rows = []
    try:
        for line in open(path).read().splitlines()[1:]:
            rows.append([float(x) for x in line.split(";")])
    except Exception as e:
        print("Messwerte: nicht lesbar (%s)" % e)
        return None
    if not rows:
        print("Messwerte: keine")
        return None
    col = lambda k: [r[k] for r in rows]
    print("Force gesamt: Mittel %.0f %%, Spitze %.0f %%" % (sum(col(1)) / len(rows), max(col(1))))
    print("Chromium (100 %% = ein Kern): Mittel %.0f %%, Spitze %.0f %%" % (sum(col(2)) / len(rows), max(col(2))))
    print("MPC-Software (100 %% = ein Kern): Mittel %.0f %%, Spitze %.0f %%" % (sum(col(3)) / len(rows), max(col(3))))
    print("RAM frei: min %d MB" % min(col(4)))
    return {"busy_max": max(col(1)), "ram_min": min(col(4))}


def main():
    a = wav_report(sys.argv[1])
    s = stats_report(sys.argv[2]) if len(sys.argv) > 2 else None
    print()
    if not a or not a.get("ton"):
        print("URTEIL: Kein Ton aufgenommen. Bildschirmfotos und log.txt anschauen (Ton/MIDI im Editor aus?).")
    elif a.get("gaps", 0) > 2:
        print("URTEIL: Ton kommt, aber mit Aussetzern. Grenzwertig - Aufnahme anhoeren.")
    elif s and (s["busy_max"] > 85 or s["ram_min"] < 150):
        print("URTEIL: Ton sauber, aber die Force ist am Limit (CPU oder RAM).")
    else:
        print("URTEIL: Ton sauber, Reserven vorhanden. Die Bruecke als Plugin lohnt sich.")


if __name__ == "__main__":
    main()
