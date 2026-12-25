"""Fast-ad soundtrack: one expressive narration take, tightened and processed, plus ducked music and placed effects.
usage: python -I soundtrack.py <campaign-dir>     (needs numpy and faster-whisper, for this step only)

Reads scene.json `audio`: {take, tempo, gap, hold: {word_index: seconds}, tail, music: {file, start, gain_db, lift_at},
cues: [{at: seconds | "w:<index>", file, gain_db, align: peak|start, offset}]}. Files live in the campaign folder.
Writes audio.wav (48 kHz stereo) and data.js (spec + measured word times). The speech model downloads once, on first use. No cost."""
import json
import os
import subprocess
import sys

import numpy as np

SR = 48000
d = sys.argv[1]
spec = json.load(open(os.path.join(d, "scene.json"), encoding="utf-8"))
A = spec["audio"]
db = lambda x: 10 ** (x / 20)


def load(name, ch=1, af=None):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(d, name), *(["-af", af] if af else []), "-f", "f32le", "-ac", str(ch),
                        "-ar", str(SR), "-"], capture_output=True, check=True)
    x = np.frombuffer(r.stdout, np.float32).astype(np.float64)
    return x if ch == 1 else x.reshape(-1, ch)


# ---------- narration ----------
raw = load(A["take"])
from faster_whisper import WhisperModel  # noqa: E402  (word times on the take itself)
wj = os.path.join(d, A["take"] + ".words.json")
if not os.path.exists(wj):
    m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
    a16 = np.interp(np.arange(0, len(raw), SR / 16000), np.arange(len(raw)), raw).astype(np.float32)
    json.dump([[w.word.strip(), w.start, w.end, w.probability] for s in m.transcribe(a16, language="en", word_timestamps=True)[0] for w in s.words], open(wj, "w"))
words = json.load(open(wj))

# Tighten by measured silence only, so no consonant is clipped. Each silence keeps `gap` seconds unless a hold is asked for.
hop = int(0.005 * SR)
env = np.sqrt(np.convolve(raw ** 2, np.ones(hop * 2) / (hop * 2), "same"))[::hop]
quiet = env < env.max() * db(-38)
gap = A.get("gap", 0.05)
holds = {int(k): v for k, v in A.get("hold", {}).items()}
segs, keep_from, i = [], 0, 0
cuts = []  # (start_sample, end_sample, kept_seconds)
while i < len(quiet):
    if quiet[i]:
        j = i
        while j < len(quiet) and quiet[j]:
            j += 1
        a, b = i * hop, min(j * hop, len(raw))
        if (b - a) / SR > gap + 0.03:
            mid = (a + b) / 2 / SR
            nxt = next((k for k, w in enumerate(words) if w[1] > mid - 0.12), None)
            cuts.append((a, b, 0.0 if a == 0 or b >= len(raw) - hop else holds.get(nxt, gap)))
        i = j
    else:
        i += 1
out, pos, mapping = [], 0, []  # mapping: (source sample, output sample)
t_out = 0
for a, b, keep in cuts:
    pad = int(min(keep, gap) / 2 * SR)
    end = min(a + pad, b)
    mapping.append((pos, t_out))
    out.append(raw[pos:end])
    t_out += end - pos
    extra = int(max(0, keep - 2 * pad / SR) * SR)
    out.append(np.zeros(extra))
    t_out += extra
    pos = max(end, b - pad)
mapping.append((pos, t_out))
out.append(raw[pos:])
tight = np.concatenate(out)
tempo = A.get("tempo", 1.0)


def where(t):
    s = t * SR
    src, dst = next((m for m in reversed(mapping) if m[0] <= s), mapping[0])
    nxt = next((m for m in mapping if m[0] > s), None)
    o = dst + (s - src)
    return (min(o, nxt[1]) if nxt else o) / SR / tempo


# Clean low end, gentle compression, a little presence and air, de-essed: close-mic sound without changing the performance.
chain = (f"atempo={tempo:.4f},highpass=f=85,equalizer=f=240:t=q:w=1.1:g=-2,acompressor=threshold=-20dB:ratio=3:attack=6:release=90:makeup=4dB,"
         "equalizer=f=3600:t=q:w=1.0:g=2.5,deesser=i=0.35,treble=g=2:f=9000,alimiter=limit=0.9")
p = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", chain, "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"],
                   input=tight.astype(np.float32).tobytes(), capture_output=True, check=True)
vo = np.frombuffer(p.stdout, np.float32).astype(np.float64)
timed = [[w[0], round(where(w[1]), 3), round(where(w[2]), 3)] for w in words]
dur = spec["duration_sec"]
if A.get("place"):  # demo pace: each line is lifted out of the take and set at its own `at`, matched to a fixed camera
    moved, new, k = np.zeros(int((dur + 1) * SR)), [], 0
    plain = lambda s: "".join(c for c in s.lower() if c.isalnum())
    for ln in A["lines"]:
        goal, got, j = plain(ln.get("say", ln["text"])), "", k
        while j < len(timed) and len(got) < len(goal):
            got += plain(timed[j][0])
            j += 1
        if got != goal:
            sys.exit(f"take does not match the script near {ln['text']!r}: heard {got!r}")
        # Cut halfway to the neighboring word, so no breath or tail is clipped.
        a = timed[k][1] - (min(0.12, (timed[k][1] - timed[k - 1][2]) / 2) if k else 0.03)
        b = timed[j - 1][2] + (min(0.18, (timed[j][1] - timed[j - 1][2]) / 2) if j < len(timed) else 0.25)
        x = vo[max(0, int(a * SR)):int(b * SR)].copy()
        r = min(240, len(x) // 2)
        x[:r] *= np.linspace(0, 1, r)
        x[-r:] *= np.linspace(1, 0, r)
        off = ln["at"] - timed[k][1]
        s = max(0, int((max(0, a) + off) * SR))
        moved[s:s + len(x)] += x[:len(moved) - s]
        if new and timed[k][1] + off < new[-1][2]:
            sys.exit(f"line at {ln['at']}s starts before the previous one ends")
        new += [[w[0], round(w[1] + off, 3), round(w[2] + off, 3)] for w in timed[k:j]]
        ln["start"], ln["end"] = new[-(j - k)][1], new[-1][2]
        k = j
    vo, timed = moved, new
    spec["lines"] = A["lines"]
if timed[-1][2] + 0.2 > dur:
    sys.exit(f"narration ends at {timed[-1][2]:.2f}s; duration_sec {dur} is too short")
N = int(dur * SR)
voice = np.zeros(N)
voice[:min(N, len(vo))] = vo[:N]
voice *= db(-1.5) / np.abs(voice).max()

# ---------- music: lift lines up with the drop, ducked under speech ----------
mix = np.zeros((N, 2))
mu = A.get("music") or {}
if mu.get("file"):
    x = load(mu["file"], 2)
    at = timed[mu["lift_word"]][1] if "lift_word" in mu else 0
    s0 = max(0, int((mu.get("lift_at", 0) - at + mu.get("start", 0)) * SR))
    x = x[s0:s0 + N]
    x = np.pad(x, ((0, max(0, N - len(x))), (0, 0)))
    x *= db(mu.get("gain_db", -15)) / max(np.sqrt((x ** 2).mean()), 1e-6) * 0.16
    e = np.sqrt(np.convolve(voice ** 2, np.ones(3600) / 3600, "same"))
    k = np.clip(e / 0.06, 0, 1)
    k = np.convolve(k, np.ones(4800) / 4800, "same")
    x *= (1 - (1 - db(-mu.get("duck_db", 6))) * k)[:, None]
    if mu.get("drop_out"):  # a breath of near-silence right before the drop
        a, b = (timed[mu["lift_word"]][1] - mu["drop_out"], timed[mu["lift_word"]][1])
        g = np.ones(N)
        g[int(a * SR):int(b * SR)] = 0.04
        g = np.convolve(g, np.ones(960) / 960, "same")
        x *= g[:, None]
    f = int(0.35 * SR)
    x[-f:] *= np.linspace(1, 0, f)[:, None]
    x[:int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR))[:, None]
    mix += x

# ---------- effects ----------
placed = []
for c in A.get("cues", []):
    t = timed[int(c["at"][2:])][1] if isinstance(c["at"], str) else c["at"]
    t += c.get("offset", 0)
    s = load(c["file"], 2, c.get("af"))
    pk = np.abs(s).max()
    if pk < 1e-5:
        sys.exit(f"{c['file']} is silent")
    s = s / pk * db(c.get("gain_db", -14))
    if "max" in c:
        s = s[:int(c["max"] * SR)]
        r = min(len(s), int(0.06 * SR))
        s[-r:] *= np.linspace(1, 0, r)[:, None]
    i0 = int(t * SR) - (int(np.abs(s).max(1).argmax()) if c.get("align", "peak") == "peak" else 0)
    if i0 < 0:
        s, i0 = s[-i0:], 0
    n = min(len(s), N - i0)
    if n > 0:
        mix[i0:i0 + n] += s[:n]
    placed.append([c["file"], round(t, 2)])
mix += voice[:, None]
mix = np.tanh(mix * 1.05) / np.tanh(1.05)
mix *= db(-1) / np.abs(mix).max()
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", os.path.join(d, "audio.wav")],
               input=mix.astype(np.float32).tobytes(), check=True)
spec["words"] = timed
open(os.path.join(d, "data.js"), "w", encoding="utf-8").write("window.SPEC=" + json.dumps(spec).replace("<", "\\u003c") + ";\n")
n = len(timed)
speech = timed[-1][2]
print(f"{speech:.1f}s narration, {n / speech * 60:.0f} wpm, {len(placed)} effects")
for k, w in enumerate(timed):
    print(f"{k}:{w[0]}@{w[1]:.2f}", end=" ")
print()
