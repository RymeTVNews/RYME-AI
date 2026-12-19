"""Génération de musique de fond procédurale, 100% local.

Génère une piste audio (WAV) synthétique à partir de progressions d'accords,
avec un pad doux, une arpège et une basse. Aucun fichier audio externe : tout
est synthétisé avec NumPy. La durée est ajustée à celle de la vidéo.
"""
from __future__ import annotations

import io
import wave

import numpy as np

SR = 44100

# progression d'accords : (accords supérieurs en degrés, basse en degré)
PROGRESSIONS = {
    "ambient": ([[60, 64, 67], [57, 60, 64], [53, 57, 60], [55, 59, 62]],
                [48, 45, 41, 43], 4.0),
    "uplifting": ([[60, 64, 67], [55, 59, 62], [57, 60, 64], [53, 57, 60]],
                  [48, 43, 45, 41], 3.0),
    "epic": ([[60, 64, 67], [53, 57, 60], [60, 64, 67], [55, 59, 62]],
             [48, 41, 48, 43], 4.0),
    "calme": ([[60, 64, 67], [53, 57, 60], [57, 60, 64], [55, 59, 62]],
              [48, 41, 45, 43], 5.0),
}


def _midi_to_freq(m: int) -> float:
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def _env_adsr(n: int, a: float, d: float, s: float, r: float, sus_len: float) -> np.ndarray:
    """Enveloppe ADSR simple."""
    a_n = int(a * SR)
    d_n = int(d * SR)
    r_n = int(r * SR)
    sus_n = max(1, int(sus_len * SR))
    out = np.ones(n)
    a_n = min(a_n, n)  # note plus courte que l'attaque (clips courts)
    if a_n > 0:
        out[:a_n] = np.linspace(0, 1, a_n)
    d_start = a_n
    d_end = min(n, d_start + d_n)
    if d_end > d_start:
        out[d_start:d_end] = np.linspace(1, s, d_end - d_start)
    r_start = max(0, n - r_n)
    if r_start < n:
        out[r_start:] *= np.linspace(1, 0, n - r_start)
    # maintien du palier de tenue au milieu
    if d_end < r_start:
        out[d_end:r_start] = s
    return out


def _add_note(buf: np.ndarray, start: int, freq: float, dur: float, amp: float,
              waveform: str = "sine") -> None:
    n = int(dur * SR)
    if n <= 0 or start + n > len(buf):
        n = min(n, len(buf) - start)
        if n <= 0:
            return
    t = np.arange(n) / SR
    if waveform == "sine":
        sig = np.sin(2 * np.pi * freq * t)
    elif waveform == "triangle":
        sig = 2 * np.abs(2 * (t * freq - np.floor(t * freq + 0.5))) - 1
    elif waveform == "sawtooth":
        sig = 2 * (t * freq - np.floor(t * freq + 0.5))
    else:
        sig = np.sin(2 * np.pi * freq * t)
    env = np.exp(-3.0 * t / max(dur, 1e-3))  # décroissance de pince
    sig = (sig * env * amp).astype(np.float32)
    buf[start:start + n] += sig


def generate_music(duration_sec: float, mood: str = "ambient") -> bytes:
    """Génère une piste WAV (16-bit) de durée `duration_sec`. Renvoie les bytes WAV."""
    mood = mood if mood in PROGRESSIONS else "ambient"
    chords, basses, chord_dur = PROGRESSIONS[mood]
    duration_sec = max(2.0, float(duration_sec))

    total = int(duration_sec * SR)
    mix = np.zeros(total, dtype=np.float32)

    # --- PAD : accords tenus sur toute la durée d'un accord ---
    t = 0.0
    idx = 0
    while t < duration_sec:
        ch = chords[idx % len(chords)]
        start = int(t * SR)
        dur = chord_dur
        n = min(int(dur * SR), total - start)  # clip à la durée restante
        if n <= 0:
            break
        env = _env_adsr(n, 0.6, 0.4, 0.8, 1.2, dur * 0.6)
        tt = np.arange(n) / SR
        for m in ch:
            f = _midi_to_freq(m)
            note = np.sin(2 * np.pi * f * tt)
            mix[start:start + n] += (note * env * 0.18).astype(np.float32)
        # basse
        bm = basses[idx % len(basses)]
        bf = _midi_to_freq(bm - 12)
        be = _env_adsr(n, 0.3, 0.5, 0.7, 1.0, dur * 0.6)
        mix[start:start + n] += (np.sin(2 * np.pi * bf * tt) * be * 0.22).astype(np.float32)
        t += dur
        idx += 1

    # --- ARPÈGE : notes éparses sur une octave plus haute ---
    step_arp = chord_dur / 4.0
    t = chord_dur * 0.5
    idx = 0
    while t < duration_sec - 0.3:
        ch = chords[idx % len(chords)]
        m = ch[idx % len(ch)] + 12
        _add_note(mix, int(t * SR), _midi_to_freq(m), 1.2, 0.10, "triangle")
        t += step_arp
        idx += 1

    # --- Léger "hi-hat" rythmique (bruit filtré) ---
    beat = chord_dur / 4.0
    t = beat
    while t < duration_sec - 0.2:
        start = int(t * SR)
        n = int(0.05 * SR)
        if start + n < total:
            noise = np.random.randn(n).astype(np.float32)
            # filtrage passe-haut simplifié (différentiel)
            noise = np.diff(noise, prepend=0)
            mix[start:start + n] += (noise * 0.03).astype(np.float32)
        t += beat

    # --- normalisation + fade in/out ---
    mix = mix / (np.max(np.abs(mix)) + 1e-6) * 0.85
    fade = min(int(0.4 * SR), total // 4)
    if fade > 0:
        mix[:fade] *= np.linspace(0, 1, fade)
        mix[-fade:] *= np.linspace(1, 0, fade)

    pcm = (mix * 32767).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def status() -> dict:
    return {"available": True, "moods": list(PROGRESSIONS.keys()), "format": "wav/16-bit"}
