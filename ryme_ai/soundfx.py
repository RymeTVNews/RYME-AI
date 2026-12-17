"""Bruitages synchronisés + mélangeur audio, 100% local.

- Effets sonores procéduraux (explosion, eau, vent, feu, orage, verre, cœur,
  tir, mécanique, doux) générés avec NumPy, sans fichier audio externe.
- Détection de mots-clés dans le prompt d'une scène pour décider des bruitages.
- Mélangeur audio : superpose une musique de fond et plusieurs bruitages placés
  à des instants précis (synchronisés au début de chaque scène), avec volumes
  réglables.
"""
from __future__ import annotations

import io
import wave

import numpy as np

SR = 44100

SFX_TYPES = [
    "explosion", "eau", "vent", "feu", "orage", "verre",
    "cœur", "tir", "mécanique", "doux",
]

# mots-clés -> type de bruitage
KEYWORDS: dict[str, list[str]] = {
    "explosion": ["explosion", "exploser", "éruption", "volcan", "bombe", "déflagration", "éclat", "crash"],
    "eau": ["eau", "mer", "océan", "pluie", "pluvieux", "ruisseau", "rivière", "vague", "lap", "flot"],
    "vent": ["vent", "tempête", "ouragan", "souffle", "brise", "tornade", "ventre"],
    "feu": ["feu", "flamme", "incendie", "brûler", "flambée", "brasier"],
    "orage": ["orage", "tonnerre", "éclair", "foudre", "grille"],
    "verre": ["verre", "bris", "casse", "briser", "éclater", "vitre"],
    "cœur": ["cœur", "cœurbattant", "palpitation", "battement"],
    "tir": ["tir", "fusil", "pistolet", "balle", "coup de feu", "mitraillette"],
    "mécanique": ["robot", "machine", "moteur", "mécanique", "usine", "cybernétique", "métal"],
    "doux": [],
}


# ------------------------------------------------------------------ utilitaires
def _to_wav(samples: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


def _noise(n: int) -> np.ndarray:
    return np.random.randn(n).astype(np.float32)


def _filter_low(sig: np.ndarray, cutoff_ratio: float = 0.2) -> np.ndarray:
    """Filtre passe-bas très simple (moyenne glissante + differenciation douce)."""
    kernel = int(1 / cutoff_ratio) if cutoff_ratio > 0 else 1
    kernel = max(1, min(kernel, 64))
    if kernel > 1:
        out = np.convolve(sig, np.ones(kernel) / kernel, mode="same")
    else:
        out = sig.copy()
    return out.astype(np.float32)


def _fade(sig: np.ndarray, fade_in: int = 0, fade_out: int = 0) -> np.ndarray:
    n = len(sig)
    if fade_in > 0:
        sig[:fade_in] *= np.linspace(0, 1, min(fade_in, n))
    if fade_out > 0:
        sig[-fade_out:] *= np.linspace(1, 0, min(fade_out, n))
    return sig


# ------------------------------------------------------------------ générateurs
def gen_explosion(dur: float = 1.2) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    boom = np.sin(2 * np.pi * 50 * t) * np.exp(-4 * t) * 0.9
    noise = _filter_low(_noise(n), 0.15) * np.exp(-6 * t) * 0.6
    return _fade(boom + noise, 5)


def gen_eau(dur: float = 1.5) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    env = np.sin(2 * np.pi * 0.7 * t) ** 2  # vague lente
    noise = _filter_low(_noise(n), 0.5)
    # modulation "clapotis"
    mod = 0.5 + 0.5 * np.sin(2 * np.pi * 1.3 * t)
    return _fade(noise * env * mod * 0.5, 40, 60)


def gen_vent(dur: float = 1.5) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = _filter_low(_noise(n), 0.35)
    mod = 0.4 + 0.6 * np.sin(2 * np.pi * 0.5 * t + np.sin(2 * np.pi * 0.2 * t))
    return _fade(noise * mod * 0.5, 30, 50)


def gen_feu(dur: float = 1.5) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    crackle = np.zeros(n)
    # éclats de crépitement aléatoires
    for _ in range(int(dur * 18)):
        pos = np.random.randint(0, n)
        length = np.random.randint(200, 800)
        if pos + length > n:
            length = n - pos
        crackle[pos:pos + length] += _filter_low(_noise(length), 0.6) * np.exp(-pos / n * 3)
    crackle *= 0.35
    low = _filter_low(_noise(n), 0.1) * 0.15
    return _fade(crackle + low, 40, 60)


def gen_orage(dur: float = 1.6) -> np.ndarray:
    n = int(dur * SR)
    rumble = _filter_low(_noise(n), 0.1) * 0.7
    # grondements ponctuels
    for pos in [int(0.2 * SR), int(0.9 * SR)]:
        if pos < n:
            ln = min(int(0.5 * SR), n - pos)
            rumble[pos:pos + ln] += _filter_low(_noise(ln), 0.12) * 0.6
    return _fade(rumble, 30, 80)


def gen_verre(dur: float = 0.8) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = _filter_low(_noise(n), 0.8) * np.exp(-12 * t) * 0.6
    # pings tonals
    sig = noise
    for f in (2000, 3200, 4500):
        sig += np.sin(2 * np.pi * f * t) * np.exp(-14 * t) * 0.15
    return _fade(sig, 5)


def gen_cœur(dur: float = 1.0) -> np.ndarray:
    n = int(dur * SR)
    sig = np.zeros(n)
    beats = [0.0, 0.28, 0.6, 0.88]
    for b in beats:
        pos = int(b * SR)
        ln = min(int(0.18 * SR), n - pos)
        if ln > 0:
            tt = np.arange(ln) / SR
            sig[pos:pos + ln] += np.sin(2 * np.pi * 60 * tt) * np.exp(-20 * tt) * 0.8
    return _fade(sig, 5)


def gen_tir(dur: float = 0.5) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = _filter_low(_noise(n), 0.4) * np.exp(-25 * t) * 0.8
    thump = np.sin(2 * np.pi * 120 * t) * np.exp(-30 * t) * 0.5
    return _fade(noise + thump, 2)


def gen_mécanique(dur: float = 1.2) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    hum = np.sin(2 * np.pi * 80 * t) * 0.25
    clicks = np.zeros(n)
    for pos in range(int(0.1 * SR), n, int(0.25 * SR)):
        ln = min(int(0.03 * SR), n - pos)
        clicks[pos:pos + ln] += _filter_low(_noise(ln), 0.5) * 0.3
    return _fade(hum + clicks, 30, 50)


def gen_doux(dur: float = 1.0) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = (np.sin(2 * np.pi * 220 * t) + 0.5 * np.sin(2 * np.pi * 330 * t)) * 0.3
    return _fade(sig, 60, 80)


_GENERATORS = {
    "explosion": gen_explosion,
    "eau": gen_eau,
    "vent": gen_vent,
    "feu": gen_feu,
    "orage": gen_orage,
    "verre": gen_verre,
    "cœur": gen_cœur,
    "tir": gen_tir,
    "mécanique": gen_mécanique,
    "doux": gen_doux,
}


def generate_sfx(sfx_type: str, dur: float = 1.0) -> bytes:
    """Génère un bruitage (WAV) de type `sfx_type`."""
    gen = _GENERATORS.get(sfx_type, gen_doux)
    return _to_wav(gen(dur))


def detect_sfx(text: str) -> list[str]:
    """Détecte les types de bruitages à jouer pour un texte (début de scène)."""
    text_l = (text or "").lower()
    found = []
    for sfx_type, words in KEYWORDS.items():
        if not words:
            continue
        if any(w in text_l for w in words):
            found.append(sfx_type)
    return found


# ------------------------------------------------------------------ mélangeur
def mix_audio(
    duration: float,
    music_wav: bytes,
    sfx_events: list[tuple[float, bytes]],
    music_volume: float = 0.5,
    sfx_volume: float = 0.9,
    voice_events: list[tuple[float, bytes]] | None = None,
    voice_volume: float = 1.0,
) -> bytes:
    """Mélange musique + bruitages + narration (voix).

    duration     : durée totale de la vidéo (secondes)
    music_wav    : piste musicale (WAV)
    sfx_events   : liste de (temps_sec, wav) pour chaque bruitage
    music_volume / sfx_volume / voice_volume : gains (0..1)
    voice_events : liste de (temps_sec, wav) pour la narration (voix)
    Renvoie un WAV mixé."""
    total = int(duration * SR)
    mix = np.zeros(total, dtype=np.float32)

    # musique
    if music_wav:
        w = _read_wav_mono(music_wav)
        if w is not None and len(w):
            n = min(len(w), total)
            mix[:n] += (w[:n] * music_volume).astype(np.float32)

    # bruitages placés dans le temps
    for time_sec, wav in sfx_events or []:
        pos = int(time_sec * SR)
        if pos >= total:
            continue
        s = _read_wav_mono(wav)
        if s is None or not len(s):
            continue
        n = min(len(s), total - pos)
        if n <= 0:
            continue
        seg = (s[:n] * sfx_volume).astype(np.float32)
        # léger fade in/out pour éviter les coups
        seg = _fade(seg, min(200, n // 4), min(200, n // 4))
        mix[pos:pos + n] += seg

    # narration (voix) — placée au début de chaque scène
    for time_sec, wav in voice_events or []:
        pos = int(time_sec * SR)
        if pos >= total:
            continue
        s = _read_wav_mono(wav)
        if s is None or not len(s):
            continue
        n = min(len(s), total - pos)
        if n <= 0:
            continue
        seg = (s[:n] * voice_volume).astype(np.float32)
        seg = _fade(seg, min(200, n // 4), min(200, n // 4))
        mix[pos:pos + n] += seg

    # normalisation douce
    mx = np.max(np.abs(mix)) + 1e-6
    mix = mix / mx * 0.9
    fade = min(int(0.3 * SR), total // 5)
    mix = _fade(mix, fade, fade)
    return _to_wav(mix)


def _read_wav_mono(wav_bytes: bytes) -> np.ndarray | None:
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            frames = w.readframes(w.getnframes())
            return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    except Exception:
        return None


def status() -> dict:
    return {
        "available": True,
        "sfx_types": SFX_TYPES,
        "keywords_count": len(KEYWORDS),
        "format": "wav/16-bit",
    }
