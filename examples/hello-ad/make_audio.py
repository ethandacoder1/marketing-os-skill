"""Writes audio.wav: eight seconds of drums and bells at 120 beats a minute, made from sine waves and noise, so there is nothing to license.
usage: python make_audio.py [folder]"""
import math
import random
import struct
import sys
import wave
from pathlib import Path

SR, SEC, BEAT = 48000, 8, 0.5
mix = [0.0] * (SR * SEC)
rnd = random.Random(6)


def add(at, length, f):
    s = int(at * SR)
    for i in range(min(int(length * SR), len(mix) - s)):
        mix[s + i] += f(i / SR)


for b in range(int(SEC / BEAT)):
    t = b * BEAT
    add(t, 0.3, lambda x: 0.75 * math.exp(-x * 13) * math.sin(2 * math.pi * (48 * x + 9 * (1 - math.exp(-x * 34)))))  # kick
    add(t + BEAT / 2, 0.06, lambda x: 0.16 * math.exp(-x * 70) * rnd.uniform(-1, 1))  # hat
    if b % 2:
        add(t, 0.16, lambda x: 0.3 * math.exp(-x * 26) * rnd.uniform(-1, 1))  # clap
    root = (110, 110, 146.83, 164.81)[(b // 4) % 4]
    add(t + BEAT / 2, 0.24, lambda x: 0.3 * math.exp(-x * 7) * math.sin(2 * math.pi * root * x))  # bass
    bell = root * 4 * (1, 1.25, 1.5, 2)[b % 4]
    add(t, 0.45, lambda x: 0.15 * math.exp(-x * 8) * (math.sin(2 * math.pi * bell * x) + 0.3 * math.sin(2 * math.pi * bell * 2.01 * x)))
top = max(map(abs, mix))
with wave.open(str(Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "audio.wav"), "wb") as w:
    w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
    w.writeframes(b"".join(struct.pack("<h", int(x / top * 26000 * min(1, (len(mix) - i) / 9000))) for i, x in enumerate(mix)))
