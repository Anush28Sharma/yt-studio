"""Original, royalty-free background pad, synthesized in code (no samples, no licensing).

A slow four-chord loop of soft detuned sines with long envelopes. It sits under the voice
and is ducked by render.py, so it only needs to be calm and seamless.
"""
import wave

import numpy as np

SR = 48000
CHORD_SEC = 8.0
# A minor 7, F major 7, C major 7, G6: calm, unresolved, loops cleanly
CHORDS = [[57, 60, 64, 67], [53, 57, 60, 64], [48, 55, 59, 64], [55, 59, 62, 64]]


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def chord_block(notes, seconds, rng):
    t = np.arange(int(SR * seconds)) / SR
    out = np.zeros((len(t), 2))
    for i, m in enumerate(notes):
        f = midi_hz(m)
        for det, pan in ((-0.12, 0.3), (0.12, 0.7)):
            ph = rng.uniform(0, 2 * np.pi)
            wv = np.sin(2 * np.pi * (f + det) * t + ph) + 0.18 * np.sin(2 * np.pi * 2 * (f + det) * t + ph)
            amp = 0.11 if i else 0.15
            out[:, 0] += wv * amp * (1 - pan)
            out[:, 1] += wv * amp * pan
    bass = np.sin(2 * np.pi * midi_hz(notes[0] - 12) * t) * 0.12
    out += bass[:, None]
    # long attack and release so chords cross-fade
    env = np.minimum(1, t / 2.5) * np.minimum(1, (seconds - t) / 2.5)
    return out * env[:, None]


def make_loop(seed=7):
    rng = np.random.default_rng(seed)
    step = int(SR * CHORD_SEC)
    overlap = int(SR * 2.5)
    total = step * len(CHORDS)
    loop = np.zeros((total + overlap, 2))
    for k, notes in enumerate(CHORDS):
        blk = chord_block(notes, CHORD_SEC + 2.5, rng)
        s = k * step
        loop[s:s + len(blk)] += blk[: len(loop) - s]
    loop[:overlap] += loop[total:total + overlap]  # wrap the tail into the head: seamless
    return loop[:total]


def write_music(path, seconds):
    loop = make_loop()
    n = int(SR * seconds)
    reps = int(np.ceil(n / len(loop)))
    audio = np.tile(loop, (reps, 1))[:n]
    fade = int(SR * 3)
    audio[:fade] *= np.linspace(0, 1, fade)[:, None]
    audio[-fade:] *= np.linspace(1, 0, fade)[:, None]
    audio /= max(1e-9, np.abs(audio).max())
    audio *= 10 ** (-6 / 20)
    pcm = (audio * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
